import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from telegram import ReplyKeyboardRemove, Update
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

from config.business_loader import BusinessConfig
from config.settings import Settings
from keyboards.booking import (
    confirm_keyboard,
    dates_keyboard,
    doctors_keyboard,
    empty_day_keyboard,
    phone_keyboard,
    services_keyboard,
    times_keyboard,
)
from keyboards.main_menu import BTN_BOOK, build_main_menu, build_reply_menu
from models import analytics
from models import appointments as appt_db
from services import notify as notify_svc
from services import reminders as reminders_svc
from services import sheets as sheets_svc
from services import slots as slots_svc
from services import validators
from texts import ru

logger = logging.getLogger(__name__)

# Состояния ConversationHandler
SERVICE, DOCTOR, DATE, TIME, NAME, PHONE, CONFIRM = range(7)

# Режимы
MODE_BOOK = "book"
MODE_RESCHEDULE = "reschedule"


# --------- доступ к bot_data ---------


def _business(context: ContextTypes.DEFAULT_TYPE) -> BusinessConfig:
    return context.application.bot_data["business"]


def _settings(context: ContextTypes.DEFAULT_TYPE) -> Settings:
    return context.application.bot_data["settings"]


def _tz(context: ContextTypes.DEFAULT_TYPE) -> ZoneInfo:
    return context.application.bot_data["tz"]


# --------- утилита: отправить или отредактировать ---------


async def _send_or_edit(
    update: Update, text: str, reply_markup=None, parse_mode: str = ParseMode.HTML
) -> None:
    if update.callback_query:
        await update.callback_query.edit_message_text(
            text=text, reply_markup=reply_markup, parse_mode=parse_mode
        )
    else:
        await update.effective_message.reply_text(
            text=text, reply_markup=reply_markup, parse_mode=parse_mode
        )


# --------- рендер шагов ---------


async def render_service(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    business = _business(context)
    await _send_or_edit(update, ru.choose_service_text(), services_keyboard(business.services))
    return SERVICE


async def render_doctor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    business = _business(context)
    service_id = context.user_data["service_id"]
    service = business.get_service(service_id)
    doctors = business.doctors_for_service(service_id)
    await _send_or_edit(update, ru.choose_doctor_text(service), doctors_keyboard(doctors))
    return DOCTOR


async def render_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    business = _business(context)
    settings = _settings(context)
    tz = _tz(context)
    today = datetime.now(tz).date()
    days = slots_svc.get_working_days(today, settings.booking_days_ahead, business)
    service = business.get_service(context.user_data["service_id"])
    doctor_name = context.user_data["doctor_name"]
    show_back = context.user_data.get("mode") != MODE_RESCHEDULE
    await _send_or_edit(
        update,
        ru.choose_date_text(service, doctor_name),
        dates_keyboard(days, show_back=show_back),
    )
    return DATE


async def render_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    business = _business(context)
    settings = _settings(context)
    tz = _tz(context)
    chosen_date: date = context.user_data["date"]
    service_id = context.user_data["service_id"]
    doctor_id = context.user_data["doctor_id"]
    today = datetime.now(tz).date()
    now = datetime.now(tz)
    day_slots = await slots_svc.get_day_slots(
        day=chosen_date,
        doctor_id=doctor_id,
        service_id=service_id,
        business=business,
        slot_step_min=settings.slot_step_minutes,
        tz=tz,
        today=today,
        now=now,
    )
    if not day_slots:
        await _send_or_edit(update, ru.no_slots_text(), empty_day_keyboard())
        return TIME

    date_str = ru.fmt_date_button(chosen_date)
    # Показываем все слоты дня: свободные кликабельны, занятые — серыми (🚫).
    await _send_or_edit(update, ru.choose_time_text(date_str), times_keyboard(day_slots))
    return TIME


async def render_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    business = _business(context)
    service = business.get_service(context.user_data["service_id"])
    doctor_name = context.user_data["doctor_name"]
    when: datetime = context.user_data["slot_start"]
    name = context.user_data["name"]
    phone = context.user_data["phone"]
    text = ru.confirm_summary(service, doctor_name, when, name, phone, ru.price_line(service))
    await _send_or_edit(update, text, confirm_keyboard())
    return CONFIRM


# --------- entry points ---------


async def start_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query:
        await update.callback_query.answer()
    context.user_data.clear()
    context.user_data["mode"] = MODE_BOOK
    if update.effective_user:
        await analytics.track_event(analytics.EV_BOOK_START, update.effective_user.id)
    return await render_service(update, context)


async def cmd_book(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await start_booking(update, context)


async def start_reschedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    appt_id = int(query.data.split(":")[2])
    appt = await appt_db.get(appt_id)
    if appt is None or appt.status != "confirmed":
        await query.edit_message_text(ru.already_cancelled_text())
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["mode"] = MODE_RESCHEDULE
    context.user_data["appointment_id"] = appt.id
    context.user_data["service_id"] = appt.service_id
    context.user_data["doctor_id"] = appt.doctor_id
    context.user_data["doctor_name"] = appt.doctor_name or "Любой свободный бокс"
    context.user_data["name"] = appt.client_name
    context.user_data["phone"] = appt.client_phone

    await query.edit_message_text(ru.reschedule_intro(appt), parse_mode=ParseMode.HTML)

    business = _business(context)
    settings = _settings(context)
    tz = _tz(context)
    today = datetime.now(tz).date()
    days = slots_svc.get_working_days(today, settings.booking_days_ahead, business)
    service = business.get_service(appt.service_id)
    await update.effective_message.reply_text(
        ru.choose_date_text(service, context.user_data["doctor_name"]),
        reply_markup=dates_keyboard(days, show_back=False),
        parse_mode=ParseMode.HTML,
    )
    return DATE


# --------- обработчики шагов ---------


async def on_service(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    service_id = query.data.split(":")[2]
    business = _business(context)
    if business.get_service(service_id) is None:
        return SERVICE
    context.user_data["service_id"] = service_id
    return await render_doctor(update, context)


async def on_doctor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    doctor_id_raw = query.data.split(":")[2]
    business = _business(context)
    if doctor_id_raw == "any":
        context.user_data["doctor_id"] = None
        context.user_data["doctor_name"] = "Любой свободный бокс"
    else:
        doctor = business.get_doctor(doctor_id_raw)
        if doctor is None:
            return DOCTOR
        context.user_data["doctor_id"] = doctor.id
        context.user_data["doctor_name"] = (
            f"{doctor.name} ({doctor.specialty})" if doctor.specialty else doctor.name
        )
    return await render_date(update, context)


async def on_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    d_iso = query.data.split(":", 2)[2]
    context.user_data["date"] = date.fromisoformat(d_iso)
    return await render_time(update, context)


async def on_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    hm = query.data.split(":", 2)[2]
    tz = _tz(context)
    business = _business(context)
    chosen_date: date = context.user_data["date"]
    hh, mm = map(int, hm.split(":"))
    start_at = datetime.combine(chosen_date, time(hh, mm), tzinfo=tz)
    service = business.get_service(context.user_data["service_id"])
    end_at = start_at + timedelta(minutes=service.duration_min)
    context.user_data["slot_start"] = start_at
    context.user_data["slot_end"] = end_at

    if context.user_data.get("mode") == MODE_RESCHEDULE:
        return await _finalize_reschedule(update, context)

    await _send_or_edit(update, ru.ask_name_text())
    return NAME


async def on_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()
    if not validators.is_valid_name(text):
        await update.message.reply_text(ru.invalid_name_text())
        return NAME
    context.user_data["name"] = text
    await update.message.reply_text(ru.ask_phone_text(), reply_markup=phone_keyboard())
    return PHONE


async def on_phone_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    phone = validators.normalize_phone(update.message.contact.phone_number)
    if phone is None:
        await update.message.reply_text(ru.invalid_phone_text())
        return PHONE
    context.user_data["phone"] = phone
    await update.message.reply_text("✓", reply_markup=ReplyKeyboardRemove())
    return await render_confirm(update, context)


async def on_phone_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    phone = validators.normalize_phone(update.message.text or "")
    if phone is None:
        await update.message.reply_text(ru.invalid_phone_text())
        return PHONE
    context.user_data["phone"] = phone
    await update.message.reply_text("✓", reply_markup=ReplyKeyboardRemove())
    return await render_confirm(update, context)


async def on_busy(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Нажатие на занятый (серый) слот — просто подсказка, шаг не меняется."""
    await update.callback_query.answer("⛔ Это время уже занято", show_alert=False)
    return TIME


async def on_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    business = _business(context)
    settings = _settings(context)
    tz = _tz(context)

    service = business.get_service(context.user_data["service_id"])
    start_at: datetime = context.user_data["slot_start"]
    end_at: datetime = context.user_data["slot_end"]
    doctor_id = context.user_data["doctor_id"]
    doctor_name = context.user_data["doctor_name"]

    # «Любой свободный» — выбираем конкретного врача в момент подтверждения
    if doctor_id is None:
        today = datetime.now(tz).date()
        free = await slots_svc.find_free_doctor(start_at, end_at, service.id, business, today, tz)
        if free is None:
            await query.edit_message_text(
                "Извините, этот слот только что заняли. Выберите другое время — /start"
            )
            context.user_data.clear()
            return ConversationHandler.END
        doctor_id = free.id
        doctor_name = f"{free.name} ({free.specialty})" if free.specialty else free.name

    user = update.effective_user
    chat_id = update.effective_chat.id
    await appt_db.upsert_user(
        user.id, chat_id, context.user_data["name"], context.user_data["phone"]
    )
    # Атомарно: создаём запись, только если слот всё ещё свободен.
    appt_id = await appt_db.create_if_free(
        tg_user_id=user.id,
        service_id=service.id,
        service_name=service.name,
        doctor_id=doctor_id,
        doctor_name=doctor_name,
        start_at=start_at,
        end_at=end_at,
        client_name=context.user_data["name"],
        client_phone=context.user_data["phone"],
    )
    if appt_id is None:
        await query.edit_message_text(
            "Извините, этот слот только что заняли. Выберите другое время — /start"
        )
        context.user_data.clear()
        return ConversationHandler.END
    appt = await appt_db.get(appt_id)
    assert appt is not None

    await reminders_svc.schedule_for_appointment(context.application, appt, settings, tz)
    # Выгрузку в Sheets, уведомление админу и метрику запускаем «вдогонку», чтобы
    # клиент сразу увидел подтверждение, а не ждал сетевых вызовов (1–2 сек).
    context.application.create_task(sheets_svc.export_appointment(appt, settings, tz))
    context.application.create_task(
        notify_svc.notify_new_booking(context.application, appt, settings)
    )
    context.application.create_task(analytics.track_event(analytics.EV_BOOK_CONFIRMED, user.id))

    if settings.reminder_after_booking:
        reminder_note = ru.reminder_note_after_booking(settings.reminder_offset_seconds)
    else:
        hours_before = max(1, round(settings.reminder_offset_seconds / 3600))
        reminder_note = ru.reminder_note_before_appointment(hours_before)
    await query.edit_message_text(
        ru.confirmation_text(appt, business, reminder_note),
        reply_markup=build_main_menu(),
        parse_mode=ParseMode.HTML,
    )
    # Возвращаем нижнюю reply-клавиатуру, скрытую на шаге ввода телефона.
    await update.effective_message.reply_text(
        ru.main_menu_caption(), reply_markup=build_reply_menu()
    )
    context.user_data.clear()
    return ConversationHandler.END


async def _finalize_reschedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    settings = _settings(context)
    tz = _tz(context)
    appt_id = context.user_data["appointment_id"]
    start_at: datetime = context.user_data["slot_start"]
    end_at: datetime = context.user_data["slot_end"]

    await reminders_svc.cancel_for_appointment(context.application, appt_id)
    await appt_db.update_slot(appt_id, start_at, end_at)
    appt = await appt_db.get(appt_id)
    assert appt is not None
    await reminders_svc.schedule_for_appointment(context.application, appt, settings, tz)
    # Обновляем дату визита в Google-таблице (если выгрузка включена).
    context.application.create_task(sheets_svc.sync_appointment(appt, settings, tz))

    query = update.callback_query
    await query.edit_message_text(
        ru.reschedule_done(appt),
        reply_markup=build_main_menu(),
        parse_mode=ParseMode.HTML,
    )
    await update.effective_message.reply_text(
        ru.main_menu_caption(), reply_markup=build_reply_menu()
    )
    context.user_data.clear()
    return ConversationHandler.END


# --------- кнопки «назад» / «отмена» ---------


async def back_to_service(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    return await render_service(update, context)


async def back_to_doctor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    # В режиме переноса возврата к выбору врача нет — выходим из диалога
    if context.user_data.get("mode") == MODE_RESCHEDULE:
        return await cancel_dialog(update, context)
    return await render_doctor(update, context)


async def back_to_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    return await render_date(update, context)


async def back_to_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    return await render_time(update, context)


async def cancel_dialog(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query:
        await update.callback_query.answer()
        try:
            await update.callback_query.edit_message_text(
                ru.cancel_dialog_text(), reply_markup=build_main_menu()
            )
        except Exception:
            pass
    else:
        await update.effective_message.reply_text(
            ru.cancel_dialog_text(), reply_markup=build_main_menu()
        )
    # Восстанавливаем нижнюю reply-клавиатуру на главном меню.
    await update.effective_message.reply_text(
        ru.main_menu_caption(), reply_markup=build_reply_menu()
    )
    context.user_data.clear()
    return ConversationHandler.END


def build_booking_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_booking, pattern=r"^menu:book$"),
            CallbackQueryHandler(start_reschedule, pattern=r"^(rem|myappt):reschedule:\d+$"),
            CommandHandler("book", cmd_book),
            # Нижняя reply-кнопка «Записаться на приём» запускает тот же мастер.
            MessageHandler(filters.Text([BTN_BOOK]), start_booking),
        ],
        states={
            SERVICE: [
                CallbackQueryHandler(on_service, pattern=r"^book:srv:"),
            ],
            DOCTOR: [
                CallbackQueryHandler(on_doctor, pattern=r"^book:doc:"),
                CallbackQueryHandler(back_to_service, pattern=r"^book:back$"),
            ],
            DATE: [
                CallbackQueryHandler(on_date, pattern=r"^book:date:"),
                CallbackQueryHandler(back_to_doctor, pattern=r"^book:back$"),
            ],
            TIME: [
                CallbackQueryHandler(on_time, pattern=r"^book:time:"),
                CallbackQueryHandler(on_busy, pattern=r"^book:busy$"),
                CallbackQueryHandler(back_to_date, pattern=r"^book:back$"),
            ],
            NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, on_name),
            ],
            PHONE: [
                MessageHandler(filters.CONTACT, on_phone_contact),
                MessageHandler(filters.TEXT & ~filters.COMMAND, on_phone_text),
            ],
            CONFIRM: [
                CallbackQueryHandler(on_confirm, pattern=r"^book:confirm$"),
                CallbackQueryHandler(back_to_time, pattern=r"^book:back$"),
            ],
        },
        fallbacks=[
            CallbackQueryHandler(cancel_dialog, pattern=r"^book:cancel$"),
            CommandHandler("cancel", cancel_dialog),
            CommandHandler("start", cancel_dialog),
        ],
        name="booking",
        persistent=False,
        allow_reentry=True,
    )


def register(application: Application) -> None:
    application.add_handler(build_booking_conversation())
