"""Админ-панель студии (/admin): записи по дням, карточка со сменой статуса,
поиск по телефону, услуги/цены (добавление/удаление/правка), контакты и ссылки,
режим работы, статистика. Доступ — только Telegram ID из ADMIN_IDS."""

import logging
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config.business_loader import (
    apply_info_overrides,
    apply_service_overrides,
    apply_working_hours,
    build_services,
    load_business_config,
)
from models import appointments as appt_db
from models import overrides as ov_db
from models import stats as stats_db
from services import reminders as reminders_svc
from services import sheets as sheets_svc
from texts import ru

logger = logging.getLogger(__name__)

ASK_PHONE = 0
EDIT_VALUE = 1
ADDSVC_NAME = 2
ADDSVC_DUR = 3
ADDSVC_PRICE = 4
HOURS_VALUE = 5

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")  # src карточки = ISO-дата дня


def _is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    settings = context.application.bot_data.get("settings")
    # В демо-режиме админка открыта всем (но редактирование заблокировано —
    # см. _demo_blocked), чтобы продукт мог «пощупать» любой потенциальный клиент.
    if settings and settings.demo_mode:
        return True
    user = update.effective_user
    return bool(settings and user and user.id in settings.admin_ids)


def _is_demo(context: ContextTypes.DEFAULT_TYPE) -> bool:
    settings = context.application.bot_data.get("settings")
    return bool(settings and settings.demo_mode)


async def _demo_blocked(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """В демо-режиме показывает подсказку и блокирует изменение данных.
    Возвращает True, если действие заблокировано."""
    if not _is_demo(context):
        return False
    if update.callback_query:
        await update.callback_query.answer(ru.admin_demo_locked(), show_alert=True)
    return True


def _tz(context: ContextTypes.DEFAULT_TYPE) -> ZoneInfo:
    return context.application.bot_data["tz"]


# --------------------------- меню ---------------------------


def _menu_keyboard(context: ContextTypes.DEFAULT_TYPE) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📅 Записи (по дням)", callback_data="adm:dates")],
        [InlineKeyboardButton("🔎 Поиск по телефону", callback_data="adm:find")],
        [InlineKeyboardButton("⚙️ Услуги и цены", callback_data="adm:services")],
        [InlineKeyboardButton("🏪 Контакты и ссылки", callback_data="adm:settings")],
        [InlineKeyboardButton("🕐 Режим работы", callback_data="adm:hours")],
        [InlineKeyboardButton("📈 Статистика", callback_data="adm:stats")],
    ]
    settings = context.application.bot_data.get("settings")
    if settings and settings.google_sheet_id:
        url = f"https://docs.google.com/spreadsheets/d/{settings.google_sheet_id}"
        rows.append([InlineKeyboardButton("📊 Открыть Google-таблицу", url=url)])
    else:
        rows.append(
            [InlineKeyboardButton("📊 Google-таблица (не настроена)", callback_data="adm:nosheet")]
        )
    return InlineKeyboardMarkup(rows)


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        await update.effective_message.reply_text(ru.admin_denied())
        return
    await update.effective_message.reply_text(
        ru.admin_menu_caption(), reply_markup=_menu_keyboard(context), parse_mode=ParseMode.HTML
    )


async def on_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    await query.edit_message_text(
        ru.admin_menu_caption(), reply_markup=_menu_keyboard(context), parse_mode=ParseMode.HTML
    )


# --------------------------- записи по дням (скроллер) ---------------------------


def _appts_keyboard(appts, src: str) -> InlineKeyboardMarkup:
    """Список записей (для результатов поиска): кнопка на каждую + в меню."""
    rows = [
        [InlineKeyboardButton(ru.admin_appt_button(a), callback_data=f"adm:appt:{a.id}:{src}")]
        for a in appts
    ]
    rows.append([InlineKeyboardButton("⬅️ В меню", callback_data="adm:menu")])
    return InlineKeyboardMarkup(rows)


def _date_keyboard(appts, day: date) -> InlineKeyboardMarkup:
    src = day.isoformat()
    rows = [
        [InlineKeyboardButton(ru.admin_appt_button(a), callback_data=f"adm:appt:{a.id}:{src}")]
        for a in appts
    ]
    prev_iso = (day - timedelta(days=1)).isoformat()
    next_iso = (day + timedelta(days=1)).isoformat()
    rows.append(
        [
            InlineKeyboardButton("◀", callback_data=f"adm:date:{prev_iso}"),
            InlineKeyboardButton("📅 Сегодня", callback_data="adm:dates"),
            InlineKeyboardButton("▶", callback_data=f"adm:date:{next_iso}"),
        ]
    )
    rows.append([InlineKeyboardButton("⬅️ В меню", callback_data="adm:menu")])
    return InlineKeyboardMarkup(rows)


async def _show_date(query, context: ContextTypes.DEFAULT_TYPE, day: date) -> None:
    tz = _tz(context)
    start = datetime.combine(day, time(0, 0), tzinfo=tz)
    end = start + timedelta(days=1)
    appts = await appt_db.get_between(start, end)
    await query.edit_message_text(
        ru.admin_date_header(day, len(appts)),
        reply_markup=_date_keyboard(appts, day),
        parse_mode=ParseMode.HTML,
    )


async def on_dates(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Открыть скроллер записей на сегодня."""
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    await _show_date(query, context, datetime.now(_tz(context)).date())


async def on_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать записи конкретного дня (adm:date:<iso>)."""
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    try:
        day = date.fromisoformat(query.data.split(":", 2)[2])
    except ValueError:
        day = datetime.now(_tz(context)).date()
    await _show_date(query, context, day)


async def on_nosheet(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.callback_query.answer(ru.admin_no_sheet(), show_alert=True)


# --------------------------- карточка записи ---------------------------


def _card_keyboard(appt, src: str) -> InlineKeyboardMarkup:
    rows = []
    if appt.status == "confirmed":
        rows.append(
            [
                InlineKeyboardButton("✅ Выполнена", callback_data=f"adm:done:{appt.id}:{src}"),
                InlineKeyboardButton("❌ Отменить", callback_data=f"adm:cancel:{appt.id}:{src}"),
            ]
        )
    back = f"adm:date:{src}" if _DATE_RE.match(src) else "adm:menu"
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data=back)])
    return InlineKeyboardMarkup(rows)


async def _show_card(query, appt, src: str) -> None:
    await query.edit_message_text(
        ru.admin_appt_card(appt),
        reply_markup=_card_keyboard(appt, src),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def on_appt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    _, _, appt_id, src = query.data.split(":")
    appt = await appt_db.get(int(appt_id))
    if appt is None:
        await query.edit_message_text("Запись не найдена.", reply_markup=_menu_keyboard(context))
        return
    await _show_card(query, appt, src)


async def on_status_change(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return
    if await _demo_blocked(update, context):
        return
    action, appt_id_raw, src = (
        query.data.split(":")[1],
        query.data.split(":")[2],
        query.data.split(":")[3],
    )
    appt_id = int(appt_id_raw)
    appt = await appt_db.get(appt_id)
    if appt is None or appt.status != "confirmed":
        await query.answer("Запись уже неактивна", show_alert=True)
        appt = await appt_db.get(appt_id)
        if appt:
            await _show_card(query, appt, src)
        return

    new_status = "completed" if action == "done" else "cancelled"
    await appt_db.update_status(appt_id, new_status)
    if new_status == "cancelled":
        # Отменяем запланированные напоминания и освобождаем слот (слот свободен,
        # т.к. учитываются только записи со статусом confirmed).
        await reminders_svc.cancel_for_appointment(context.application, appt_id)

    appt = await appt_db.get(appt_id)
    # Синхронизируем статус в Google-таблицу (если выгрузка включена), не блокируя UI.
    settings = context.application.bot_data["settings"]
    context.application.create_task(sheets_svc.sync_appointment(appt, settings, _tz(context)))
    await query.answer(ru.admin_status_changed(appt))
    await _show_card(query, appt, src)


# --------------------------- поиск по телефону ---------------------------


async def find_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return ConversationHandler.END
    await query.edit_message_text(ru.admin_ask_phone())
    return ASK_PHONE


async def find_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not _is_admin(update, context):
        return ConversationHandler.END
    digits = re.sub(r"\D", "", update.message.text or "")
    if len(digits) < 3:
        await update.message.reply_text(ru.admin_ask_phone())
        return ASK_PHONE
    appts = await appt_db.search_by_phone(digits)
    await update.message.reply_text(
        ru.admin_search_header(len(appts)),
        reply_markup=_appts_keyboard(appts, "search") if appts else _menu_keyboard(context),
        parse_mode=ParseMode.HTML,
    )
    return ConversationHandler.END


async def find_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return ConversationHandler.END


def _build_find_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CallbackQueryHandler(find_start, pattern=r"^adm:find$")],
        states={
            ASK_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, find_phone)],
        },
        fallbacks=[
            CommandHandler("admin", find_cancel),
            CommandHandler("cancel", find_cancel),
            CommandHandler("start", find_cancel),
        ],
        name="admin_find",
        persistent=False,
        allow_reentry=True,
    )


# --------------------------- редактирование (услуги + контакты) ---------------------------

# Админское короткое имя поля контактов → атрибут BusinessInfo.
_INFO_ATTR = {
    "phone": "phone",
    "address": "address",
    "route": "route_url",
    "portfolio": "portfolio_url",
    "reviews": "reviews_url",
}
_URL_FIELDS = {"route", "portfolio", "reviews"}


async def _reload_business(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Перечитать YAML + наложить правки услуг и контактов из БД, обновить конфиг."""
    settings = context.application.bot_data["settings"]
    business = load_business_config(settings.business_config_path)
    business = build_services(
        business, await ov_db.get_custom_services(), await ov_db.get_deleted_ids()
    )
    business = apply_service_overrides(business, await ov_db.get_service_overrides())
    business = apply_info_overrides(business, await ov_db.get_info_overrides())
    business = apply_working_hours(business, await ov_db.get_working_hours_overrides())
    context.application.bot_data["business"] = business


def _edit_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("✖️ Отмена", callback_data="adm:editcancel")]]
    )


def _add_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Отмена", callback_data="adm:addcancel")]])


# ---- услуги ----


def _services_keyboard(context: ContextTypes.DEFAULT_TYPE) -> InlineKeyboardMarkup:
    business = context.application.bot_data["business"]
    rows = [
        [InlineKeyboardButton(ru.admin_service_button(s), callback_data=f"adm:svc:{s.id}")]
        for s in business.services
    ]
    rows.append([InlineKeyboardButton("➕ Добавить услугу", callback_data="adm:svcadd")])
    rows.append([InlineKeyboardButton("⬅️ В меню", callback_data="adm:menu")])
    return InlineKeyboardMarkup(rows)


def _svc_card_keyboard(service_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✏️ Цена", callback_data=f"adm:esvc:price:{service_id}"),
                InlineKeyboardButton("✏️ Название", callback_data=f"adm:esvc:name:{service_id}"),
            ],
            [InlineKeyboardButton("✏️ Длительность", callback_data=f"adm:esvc:dur:{service_id}")],
            [InlineKeyboardButton("🗑 Удалить услугу", callback_data=f"adm:svcdel:{service_id}")],
            [InlineKeyboardButton("⬅️ К услугам", callback_data="adm:services")],
        ]
    )


async def on_services(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    await query.edit_message_text(
        ru.admin_services_header(),
        reply_markup=_services_keyboard(context),
        parse_mode=ParseMode.HTML,
    )


async def on_svc(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    service_id = query.data.split(":", 2)[2]
    service = context.application.bot_data["business"].get_service(service_id)
    if service is None:
        await query.edit_message_text(
            "Услуга не найдена.", reply_markup=_services_keyboard(context)
        )
        return
    await query.edit_message_text(
        ru.admin_service_card(service),
        reply_markup=_svc_card_keyboard(service.id),
        parse_mode=ParseMode.HTML,
    )


# ---- контакты и ссылки ----


def _settings_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✏️ Телефон", callback_data="adm:einfo:phone")],
            [InlineKeyboardButton("✏️ Адрес", callback_data="adm:einfo:address")],
            [InlineKeyboardButton("✏️ Ссылка: маршрут", callback_data="adm:einfo:route")],
            [InlineKeyboardButton("✏️ Ссылка: примеры работ", callback_data="adm:einfo:portfolio")],
            [InlineKeyboardButton("✏️ Ссылка: отзывы", callback_data="adm:einfo:reviews")],
            [InlineKeyboardButton("⬅️ В меню", callback_data="adm:menu")],
        ]
    )


async def on_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    business = context.application.bot_data["business"]
    await query.edit_message_text(
        ru.admin_settings_card(business),
        reply_markup=_settings_keyboard(),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


# ---- единый ввод нового значения ----


async def svc_edit_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return ConversationHandler.END
    if await _demo_blocked(update, context):
        return ConversationHandler.END
    await query.answer()
    field = query.data.split(":")[2]
    service_id = query.data.split(":", 3)[3]
    if context.application.bot_data["business"].get_service(service_id) is None:
        return ConversationHandler.END
    context.user_data["edit_kind"] = "svc"
    context.user_data["edit_field"] = field
    context.user_data["edit_service_id"] = service_id
    prompt = {
        "price": ru.admin_ask_price(),
        "name": ru.admin_ask_name(),
        "dur": ru.admin_ask_duration(),
    }[field]
    await query.edit_message_text(prompt, reply_markup=_edit_cancel_kb())
    return EDIT_VALUE


async def info_edit_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return ConversationHandler.END
    if await _demo_blocked(update, context):
        return ConversationHandler.END
    await query.answer()
    field = query.data.split(":")[2]
    context.user_data["edit_kind"] = "info"
    context.user_data["edit_field"] = field
    await query.edit_message_text(
        ru.admin_ask_info(_INFO_ATTR[field]), reply_markup=_edit_cancel_kb()
    )
    return EDIT_VALUE


async def _apply_svc(update, context, field: str, text: str) -> bool:
    """Сохранить правку услуги. True — успех, False — повторить ввод."""
    service_id = context.user_data.get("edit_service_id")
    if field == "price":
        raw = text.replace(" ", "").replace(",", ".").replace("₽", "")
        try:
            price = float(raw)
        except ValueError:
            await update.message.reply_text(ru.admin_invalid_price())
            return False
        if price < 0:
            await update.message.reply_text(ru.admin_invalid_price())
            return False
        await ov_db.set_service_override(service_id, price=price)
    elif field == "dur":
        digits = re.sub(r"\D", "", text)
        if not digits or not 5 <= int(digits) <= 1440:
            await update.message.reply_text(ru.admin_invalid_duration())
            return False
        await ov_db.set_service_override(service_id, duration_min=int(digits))
    else:  # name
        if not 2 <= len(text) <= 80:
            await update.message.reply_text(ru.admin_invalid_name())
            return False
        await ov_db.set_service_override(service_id, name=text)
    return True


async def _apply_info(update, context, field: str, text: str) -> bool:
    """Сохранить правку контактов. True — успех, False — повторить ввод."""
    if field in _URL_FIELDS:
        if text == "-":
            value = ""  # очистить ссылку
        elif re.match(r"^https?://\S+$", text):
            value = text
        else:
            await update.message.reply_text(ru.admin_invalid_url())
            return False
    elif field == "phone":
        if not 3 <= len(text) <= 40:
            await update.message.reply_text(ru.admin_invalid_phone())
            return False
        value = text
    else:  # address
        if not 5 <= len(text) <= 200:
            await update.message.reply_text(ru.admin_invalid_address())
            return False
        value = text
    await ov_db.set_info_override(_INFO_ATTR[field], value)
    return True


async def edit_apply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not _is_admin(update, context):
        return ConversationHandler.END
    kind = context.user_data.get("edit_kind")
    field = context.user_data.get("edit_field")
    text = (update.message.text or "").strip()

    if kind == "svc":
        ok = await _apply_svc(update, context, field, text)
    else:
        ok = await _apply_info(update, context, field, text)
    if not ok:
        return EDIT_VALUE

    await _reload_business(context)
    await update.message.reply_text(ru.admin_service_saved())

    if kind == "svc":
        service = context.application.bot_data["business"].get_service(
            context.user_data.get("edit_service_id")
        )
        await update.message.reply_text(
            ru.admin_service_card(service),
            reply_markup=_svc_card_keyboard(service.id),
            parse_mode=ParseMode.HTML,
        )
    else:
        await update.message.reply_text(
            ru.admin_settings_card(context.application.bot_data["business"]),
            reply_markup=_settings_keyboard(),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    for k in ("edit_kind", "edit_field", "edit_service_id"):
        context.user_data.pop(k, None)
    return ConversationHandler.END


async def edit_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Кнопка «Отмена» во время редактирования — вернуться без изменений."""
    query = update.callback_query
    await query.answer("Отменено")
    kind = context.user_data.get("edit_kind")
    service_id = context.user_data.get("edit_service_id")
    for k in ("edit_kind", "edit_field", "edit_service_id"):
        context.user_data.pop(k, None)
    if kind == "svc" and service_id:
        service = context.application.bot_data["business"].get_service(service_id)
        if service:
            await query.edit_message_text(
                ru.admin_service_card(service),
                reply_markup=_svc_card_keyboard(service.id),
                parse_mode=ParseMode.HTML,
            )
            return ConversationHandler.END
    if kind == "info":
        await query.edit_message_text(
            ru.admin_settings_card(context.application.bot_data["business"]),
            reply_markup=_settings_keyboard(),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return ConversationHandler.END
    await query.edit_message_text(
        ru.admin_menu_caption(), reply_markup=_menu_keyboard(context), parse_mode=ParseMode.HTML
    )
    return ConversationHandler.END


# ---- удаление услуги ----


async def on_svc_del(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return
    if await _demo_blocked(update, context):
        return
    await query.answer()
    service_id = query.data.split(":", 2)[2]
    service = context.application.bot_data["business"].get_service(service_id)
    if service is None:
        await query.edit_message_text(
            "Услуга не найдена.", reply_markup=_services_keyboard(context)
        )
        return
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🗑 Да, удалить", callback_data=f"adm:svcdelyes:{service_id}")],
            [InlineKeyboardButton("⬅️ Отмена", callback_data=f"adm:svc:{service_id}")],
        ]
    )
    await query.edit_message_text(
        ru.admin_svc_delete_confirm(service), reply_markup=kb, parse_mode=ParseMode.HTML
    )


async def on_svc_del_yes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return
    if await _demo_blocked(update, context):
        return
    service_id = query.data.split(":", 2)[2]
    custom_ids = {c["id"] for c in await ov_db.get_custom_services()}
    if service_id in custom_ids:
        await ov_db.delete_custom_service(service_id)
    else:
        await ov_db.mark_service_deleted(service_id)
    await _reload_business(context)
    await query.answer(ru.admin_svc_deleted())
    await query.edit_message_text(
        ru.admin_services_header(),
        reply_markup=_services_keyboard(context),
        parse_mode=ParseMode.HTML,
    )


# ---- добавление услуги (мастер из 3 шагов) ----


async def svcadd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return ConversationHandler.END
    if await _demo_blocked(update, context):
        return ConversationHandler.END
    await query.answer()
    context.user_data["new_svc"] = {}
    await query.edit_message_text(ru.admin_addsvc_name(), reply_markup=_add_cancel_kb())
    return ADDSVC_NAME


async def addsvc_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not _is_admin(update, context):
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    if not 2 <= len(text) <= 80:
        await update.message.reply_text(ru.admin_invalid_name(), reply_markup=_add_cancel_kb())
        return ADDSVC_NAME
    context.user_data.setdefault("new_svc", {})["name"] = text
    await update.message.reply_text(ru.admin_addsvc_dur(), reply_markup=_add_cancel_kb())
    return ADDSVC_DUR


async def addsvc_dur(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not _is_admin(update, context):
        return ConversationHandler.END
    digits = re.sub(r"\D", "", update.message.text or "")
    if not digits or not 5 <= int(digits) <= 1440:
        await update.message.reply_text(ru.admin_invalid_duration(), reply_markup=_add_cancel_kb())
        return ADDSVC_DUR
    context.user_data.setdefault("new_svc", {})["duration_min"] = int(digits)
    await update.message.reply_text(ru.admin_addsvc_price(), reply_markup=_add_cancel_kb())
    return ADDSVC_PRICE


async def addsvc_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not _is_admin(update, context):
        return ConversationHandler.END
    raw = (update.message.text or "").replace(" ", "").replace(",", ".").replace("₽", "")
    try:
        price = float(raw)
    except ValueError:
        await update.message.reply_text(ru.admin_invalid_price(), reply_markup=_add_cancel_kb())
        return ADDSVC_PRICE
    if price < 0:
        await update.message.reply_text(ru.admin_invalid_price(), reply_markup=_add_cancel_kb())
        return ADDSVC_PRICE

    data = context.user_data.get("new_svc", {})
    service_id = f"custom_{int(datetime.now(_tz(context)).timestamp())}"
    await ov_db.add_custom_service(service_id, data["name"], data["duration_min"], price)
    await _reload_business(context)
    service = context.application.bot_data["business"].get_service(service_id)
    context.user_data.pop("new_svc", None)
    await update.message.reply_text(ru.admin_svc_added(service), parse_mode=ParseMode.HTML)
    await update.message.reply_text(
        ru.admin_services_header(),
        reply_markup=_services_keyboard(context),
        parse_mode=ParseMode.HTML,
    )
    return ConversationHandler.END


async def addsvc_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer("Отменено")
    context.user_data.pop("new_svc", None)
    await query.edit_message_text(
        ru.admin_services_header(),
        reply_markup=_services_keyboard(context),
        parse_mode=ParseMode.HTML,
    )
    return ConversationHandler.END


def _build_addsvc_conversation() -> ConversationHandler:
    cancel_btn = CallbackQueryHandler(addsvc_cancel, pattern=r"^adm:addcancel$")
    return ConversationHandler(
        entry_points=[CallbackQueryHandler(svcadd_start, pattern=r"^adm:svcadd$")],
        states={
            ADDSVC_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, addsvc_name), cancel_btn],
            ADDSVC_DUR: [MessageHandler(filters.TEXT & ~filters.COMMAND, addsvc_dur), cancel_btn],
            ADDSVC_PRICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, addsvc_price),
                cancel_btn,
            ],
        },
        fallbacks=[
            CommandHandler("admin", find_cancel),
            CommandHandler("cancel", find_cancel),
            CommandHandler("start", find_cancel),
        ],
        name="admin_addsvc",
        persistent=False,
        allow_reentry=True,
    )


# ---- режим работы ----


def _hours_keyboard(context: ContextTypes.DEFAULT_TYPE) -> InlineKeyboardMarkup:
    business = context.application.bot_data["business"]
    rows = [
        [
            InlineKeyboardButton(
                ru.admin_hours_day_label(wd, business.working_hours.get(wd)),
                callback_data=f"adm:hour:{wd}",
            )
        ]
        for wd in range(7)
    ]
    rows.append([InlineKeyboardButton("⬅️ В меню", callback_data="adm:menu")])
    return InlineKeyboardMarkup(rows)


def _hour_card_keyboard(wd: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✏️ Задать часы", callback_data=f"adm:hourset:{wd}")],
            [InlineKeyboardButton("🚫 Выходной", callback_data=f"adm:hourclose:{wd}")],
            [InlineKeyboardButton("⬅️ К дням", callback_data="adm:hours")],
        ]
    )


def _hours_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("✖️ Отмена", callback_data="adm:hourcancel")]]
    )


def _parse_hours(text: str):
    """'10:00-20:00' (с любыми тире/пробелами; минуты опциональны) → (start, end) или None."""
    t = text.strip().replace("–", "-").replace("—", "-")
    m = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?\s*-\s*(\d{1,2})(?::(\d{2}))?\s*$", t)
    if not m:
        return None
    h1, m1 = int(m.group(1)), int(m.group(2) or 0)
    h2, m2 = int(m.group(3)), int(m.group(4) or 0)
    if not (0 <= h1 <= 23 and 0 <= m1 <= 59 and 0 <= h2 <= 23 and 0 <= m2 <= 59):
        return None
    if (h1, m1) >= (h2, m2):
        return None
    return f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}"


async def on_hours(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    await query.edit_message_text(
        ru.admin_hours_header(), reply_markup=_hours_keyboard(context), parse_mode=ParseMode.HTML
    )


async def on_hour(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    wd = int(query.data.split(":")[2])
    business = context.application.bot_data["business"]
    await query.edit_message_text(
        ru.admin_hour_card(wd, business.working_hours.get(wd)),
        reply_markup=_hour_card_keyboard(wd),
        parse_mode=ParseMode.HTML,
    )


async def on_hour_close(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return
    if await _demo_blocked(update, context):
        return
    wd = int(query.data.split(":")[2])
    await ov_db.set_working_day(wd, None, None)
    await _reload_business(context)
    await query.answer("Выходной установлен")
    await query.edit_message_text(
        ru.admin_hours_header(), reply_markup=_hours_keyboard(context), parse_mode=ParseMode.HTML
    )


async def hourset_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not _is_admin(update, context):
        await query.answer()
        return ConversationHandler.END
    if await _demo_blocked(update, context):
        return ConversationHandler.END
    await query.answer()
    context.user_data["edit_weekday"] = int(query.data.split(":")[2])
    await query.edit_message_text(
        ru.admin_ask_hours(), reply_markup=_hours_cancel_kb(), parse_mode=ParseMode.HTML
    )
    return HOURS_VALUE


async def hourset_apply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not _is_admin(update, context):
        return ConversationHandler.END
    parsed = _parse_hours(update.message.text or "")
    if parsed is None:
        await update.message.reply_text(
            ru.admin_invalid_hours(), reply_markup=_hours_cancel_kb(), parse_mode=ParseMode.HTML
        )
        return HOURS_VALUE
    wd = context.user_data.get("edit_weekday")
    await ov_db.set_working_day(wd, parsed[0], parsed[1])
    await _reload_business(context)
    context.user_data.pop("edit_weekday", None)
    await update.message.reply_text(ru.admin_hours_saved())
    await update.message.reply_text(
        ru.admin_hours_header(), reply_markup=_hours_keyboard(context), parse_mode=ParseMode.HTML
    )
    return ConversationHandler.END


async def hourset_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer("Отменено")
    context.user_data.pop("edit_weekday", None)
    await query.edit_message_text(
        ru.admin_hours_header(), reply_markup=_hours_keyboard(context), parse_mode=ParseMode.HTML
    )
    return ConversationHandler.END


def _build_hours_conversation() -> ConversationHandler:
    cancel_btn = CallbackQueryHandler(hourset_cancel, pattern=r"^adm:hourcancel$")
    return ConversationHandler(
        entry_points=[CallbackQueryHandler(hourset_start, pattern=r"^adm:hourset:\d+$")],
        states={
            HOURS_VALUE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, hourset_apply),
                cancel_btn,
            ]
        },
        fallbacks=[
            CommandHandler("admin", find_cancel),
            CommandHandler("cancel", find_cancel),
            CommandHandler("start", find_cancel),
        ],
        name="admin_hours",
        persistent=False,
        allow_reentry=True,
    )


def _build_edit_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(svc_edit_start, pattern=r"^adm:esvc:(price|name|dur):.+$"),
            CallbackQueryHandler(
                info_edit_start, pattern=r"^adm:einfo:(phone|address|route|portfolio|reviews)$"
            ),
        ],
        states={
            EDIT_VALUE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_apply),
                CallbackQueryHandler(edit_cancel, pattern=r"^adm:editcancel$"),
            ]
        },
        fallbacks=[
            CommandHandler("admin", find_cancel),
            CommandHandler("cancel", find_cancel),
            CommandHandler("start", find_cancel),
        ],
        name="admin_edit",
        persistent=False,
        allow_reentry=True,
    )


async def on_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not _is_admin(update, context):
        return
    data = await stats_db.collect()
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ В меню", callback_data="adm:menu")]])
    await query.edit_message_text(
        ru.admin_stats_text(data), reply_markup=kb, parse_mode=ParseMode.HTML
    )


def register(application: Application) -> None:
    application.add_handler(CommandHandler("admin", cmd_admin))
    application.add_handler(_build_find_conversation())
    application.add_handler(_build_edit_conversation())
    application.add_handler(_build_addsvc_conversation())
    application.add_handler(_build_hours_conversation())
    application.add_handler(CallbackQueryHandler(on_menu, pattern=r"^adm:menu$"))
    application.add_handler(CallbackQueryHandler(on_dates, pattern=r"^adm:dates$"))
    application.add_handler(CallbackQueryHandler(on_date, pattern=r"^adm:date:.+$"))
    application.add_handler(CallbackQueryHandler(on_nosheet, pattern=r"^adm:nosheet$"))
    application.add_handler(CallbackQueryHandler(on_services, pattern=r"^adm:services$"))
    application.add_handler(CallbackQueryHandler(on_svc_del, pattern=r"^adm:svcdel:.+$"))
    application.add_handler(CallbackQueryHandler(on_svc_del_yes, pattern=r"^adm:svcdelyes:.+$"))
    application.add_handler(CallbackQueryHandler(on_svc, pattern=r"^adm:svc:.+$"))
    application.add_handler(CallbackQueryHandler(on_settings, pattern=r"^adm:settings$"))
    application.add_handler(CallbackQueryHandler(on_stats, pattern=r"^adm:stats$"))
    application.add_handler(CallbackQueryHandler(on_hours, pattern=r"^adm:hours$"))
    application.add_handler(CallbackQueryHandler(on_hour, pattern=r"^adm:hour:\d+$"))
    application.add_handler(CallbackQueryHandler(on_hour_close, pattern=r"^adm:hourclose:\d+$"))
    application.add_handler(CallbackQueryHandler(on_appt, pattern=r"^adm:appt:\d+:[\w-]+$"))
    application.add_handler(
        CallbackQueryHandler(on_status_change, pattern=r"^adm:(done|cancel):\d+:[\w-]+$")
    )
