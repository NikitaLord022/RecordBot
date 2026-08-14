from datetime import datetime
from html import escape

from config.business_loader import BusinessConfig, Service
from models.appointments import Appointment

WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
WEEKDAYS_FULL = [
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
]
MONTHS_GEN = [
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
]

# Клиентское название «ресурса записи». Внутри кода это по-прежнему doctor/box,
# но пользователю показываем нейтральное «бокс».
ANY_BOX = "Любой свободный бокс"


def fmt_date(d) -> str:
    return f"{d.day} {MONTHS_GEN[d.month - 1]}"


def fmt_date_button(d) -> str:
    return f"{WEEKDAYS_SHORT[d.weekday()]}, {d.day} {MONTHS_GEN[d.month - 1]}"


def fmt_datetime(dt: datetime) -> str:
    return f"{fmt_date(dt)}, {dt.strftime('%H:%M')}"


def fmt_price(price) -> str:
    try:
        f = float(price)
    except (TypeError, ValueError):
        return str(price)
    if f.is_integer():
        return f"{int(f):,}".replace(",", " ")  # 1 500 (неразрывный пробел)
    return f"{f}"


def fmt_duration(minutes: int) -> str:
    try:
        m = int(minutes)
    except (TypeError, ValueError):
        return f"{minutes} мин"
    if m < 60:
        return f"{m} мин"
    h, mm = divmod(m, 60)
    return f"{h} ч" if mm == 0 else f"{h} ч {mm} мин"


def greeting(business: BusinessConfig) -> str:
    return (
        f"👋 Здравствуйте! Это бот <b>{business.info.name}</b>\n\n"
        f"Здесь можно записаться на услугу, узнать о студии "
        f"и управлять своими записями. Чем могу помочь?"
    )


def main_menu_caption() -> str:
    return "Главное меню. Выберите действие:"


def reply_menu_hint() -> str:
    return "Кнопки меню всегда под рукой 👇"


def info_text(business: BusinessConfig) -> str:
    info = business.info
    lines = [f"<b>{info.name}</b>"]
    lines.append(f'\n📞 Телефон: <a href="tel:{info.phone}"><b>{info.phone}</b></a>')
    lines.append("   👆 нажмите на номер, чтобы позвонить")
    lines.append(f"\n📍 Адрес: {info.address}")
    lines.append("\n<b>Режим работы:</b>\n")
    for i in range(7):
        wd = business.working_hours.get(i)
        if wd is None:
            lines.append(f"• {WEEKDAYS_FULL[i]}: выходной")
        else:
            lines.append(f"• {WEEKDAYS_FULL[i]}: {wd.start}–{wd.end}")
    if info.website:
        lines.append(f"\n🌐 Сайт: {info.website}")
    return "\n".join(lines)


def choose_service_text() -> str:
    return "Шаг 1 из 7\n\nВыберите услугу:"


def choose_doctor_text(service: Service) -> str:
    return f"Шаг 2 из 7\n\nУслуга: <b>{service.name}</b>\n\nВыберите бокс (или «Любой свободный»):"


def choose_date_text(service: Service, doctor_name: str) -> str:
    return (
        f"Шаг 3 из 7\n\nУслуга: <b>{service.name}</b>\n\nБокс: <b>{doctor_name}</b>\n\n"
        f"Выберите дату:"
    )


def choose_time_text(date_str: str) -> str:
    return f"Шаг 4 из 7\n\nДата: <b>{date_str}</b>\n\nВыберите время:"


def no_slots_text() -> str:
    return "На этот день нет свободных слотов. Выберите другую дату."


def ask_name_text() -> str:
    return "Шаг 5 из 7. Как к вам обращаться? Введите имя:"


def ask_phone_text() -> str:
    return (
        "Шаг 6 из 7\n\n"
        "Укажите телефон для связи\n\n"
        "Можно нажать кнопку «📱 Отправить мой контакт» или ввести вручную "
        "(например, +7 999 123-45-67)."
    )


def invalid_phone_text() -> str:
    return "❗️ Не похоже на номер телефона. Попробуйте ещё раз:"


def invalid_name_text() -> str:
    return "❗️ Слишком короткое имя. Введите ещё раз:"


def confirm_summary(
    service: Service,
    doctor_name: str,
    when: datetime,
    name: str,
    phone: str,
    price_line_text: str = "",
) -> str:
    parts = [
        "Шаг 7 из 7\n\nПроверьте данные:\n",
        f"🧰 Услуга: <b>{service.name}</b>",
        f"🔧 Бокс: <b>{doctor_name}</b>",
        f"📆 Когда: <b>{fmt_datetime(when)}</b>",
        f"👤 Имя: <b>{name}</b>",
        f"📱 Телефон: <b>{phone}</b>",
    ]
    if price_line_text:
        parts.append(price_line_text)
    parts.append("\nВсё верно?")
    return "\n".join(parts)


def price_list_text(business: BusinessConfig) -> str:
    lines = ["💰 <b>Наши услуги и цены</b>"]
    for s in business.services:
        if s.price is None or float(s.price) == 0:
            price = "по результату осмотра"
        else:
            price = f"{fmt_price(s.price)} ₽"
        lines.append(
            f"\n🧰 <b>{escape(s.name)}</b>\n      💰 {price}  ·  ⏱ {fmt_duration(s.duration_min)}"
        )
    lines.append("\n👇 Чтобы записаться — кнопка ниже.")
    return "\n".join(lines)


def price_line(service: Service) -> str:
    if service.price is None:
        return ""
    if float(service.price) == 0:
        return "💰 Стоимость: по результату осмотра"
    return f"💰 Стоимость: {fmt_price(service.price)} ₽"


def confirmation_text(appt: Appointment, business: BusinessConfig, reminder_note: str) -> str:
    return (
        f"✅ Вы записаны!\n\n"
        f"🚗 <b>{business.info.name}</b>\n"
        f"🧰 {appt.service_name}\n"
        f"🔧 {appt.doctor_name or ANY_BOX}\n"
        f"📆 {fmt_datetime(appt.start_at)}\n"
        f"📍 {business.info.address}\n\n"
        f"{reminder_note}"
    )


def reminder_note_after_booking(seconds: int) -> str:
    return f"Напоминание о записи придёт через {seconds} сек. (демо-режим)."


def reminder_note_before_appointment(hours: int) -> str:
    return f"Мы напомним о записи примерно за {hours} ч."


def reminder_text(appt: Appointment, business: BusinessConfig) -> str:
    return (
        f"Напоминаем о вашей записи!\n\n"
        f"🧰 {appt.service_name}\n"
        f"🔧 {appt.doctor_name or ANY_BOX}\n"
        f"📆 {fmt_datetime(appt.start_at)}\n"
        f"📍 {business.info.address}\n\n"
        f"Подтвердите визит или выберите другое время:"
    )


def cancelled_text() -> str:
    return "Запись отменена. Будем рады видеть вас снова!"


def confirmed_again_text() -> str:
    return "Спасибо, ждём вас! 👋"


def already_cancelled_text() -> str:
    return "Эта запись уже неактивна."


def my_appts_header() -> str:
    return "Ваши активные записи:"


def my_appts_empty() -> str:
    return "У вас нет активных записей. Записаться можно через главное меню."


def my_appt_line(appt: Appointment) -> str:
    box = appt.doctor_name or ANY_BOX
    return f"<b>{appt.service_name}</b>\n\n  🔧 {box}\n  📆 {fmt_datetime(appt.start_at)}"


def cancel_dialog_text() -> str:
    return "Запись не оформлена. Возвращаюсь в меню."


def error_text() -> str:
    return "🙇 Что-то пошло не так. Попробуйте ещё раз — /start"


def reschedule_intro(appt: Appointment) -> str:
    return (
        f"Переносим запись:\n"
        f"🧰 {appt.service_name} · 🔧 {appt.doctor_name or ANY_BOX}\n"
        f"Текущее время: <b>{fmt_datetime(appt.start_at)}</b>"
    )


def reschedule_done(appt: Appointment) -> str:
    return (
        f"✅ Запись перенесена на <b>{fmt_datetime(appt.start_at)}</b>.\n"
        f"Мы пришлём новое напоминание."
    )


# ============================ Админка ============================

ADMIN_STATUS = {
    "confirmed": "🟢 Подтверждена",
    "completed": "✅ Выполнена",
    "cancelled": "❌ Отменена",
    "rescheduled": "🔄 Перенесена",
}


def admin_denied() -> str:
    return "⛔️ Доступ только для администраторов студии."


def admin_menu_caption() -> str:
    return "🛠 <b>Админ-панель</b>\n\nВыберите раздел:"


def admin_appt_button(appt: Appointment) -> str:
    # Текст inline-кнопки (без HTML).
    return f"{appt.start_at.strftime('%H:%M')} · {appt.service_name} · {appt.client_name}"


def admin_appt_card(appt: Appointment) -> str:
    status = ADMIN_STATUS.get(appt.status, appt.status)
    return (
        f"📋 <b>Запись #{appt.id}</b>\n\n"
        f"🧰 Услуга: <b>{escape(appt.service_name)}</b>\n"
        f"🔧 Бокс: {escape(appt.doctor_name or ANY_BOX)}\n"
        f"📆 Когда: <b>{fmt_datetime(appt.start_at)}</b>\n"
        f"👤 Клиент: {escape(appt.client_name)}\n"
        f'📱 Телефон: <a href="tel:{escape(appt.client_phone)}">{escape(appt.client_phone)}</a>\n'
        f"📌 Статус: {status}"
    )


def admin_ask_phone() -> str:
    return "🔎 Введите телефон или его часть (минимум 3 цифры):"


def admin_search_header(count: int) -> str:
    if count == 0:
        return "Ничего не найдено. Попробуйте другой номер — /admin"
    return f"Найдено записей: {count}"


def admin_status_changed(appt: Appointment) -> str:
    return f"Статус записи #{appt.id} → {ADMIN_STATUS.get(appt.status, appt.status)}"


def _svc_price_str(s: Service) -> str:
    if s.price is None or float(s.price) == 0:
        return "по результату осмотра"
    return f"{fmt_price(s.price)} ₽"


def admin_services_header() -> str:
    return "⚙️ <b>Услуги и цены</b>\n\nВыберите услугу для редактирования:"


def admin_service_button(s: Service) -> str:
    short = "осмотр" if (s.price is None or float(s.price) == 0) else f"{fmt_price(s.price)} ₽"
    return f"{s.name} · {short}"


def admin_service_card(s: Service) -> str:
    return (
        f"⚙️ <b>{escape(s.name)}</b>\n\n"
        f"💰 Цена: <b>{_svc_price_str(s)}</b>\n"
        f"⏱ Длительность: <b>{fmt_duration(s.duration_min)}</b>\n\n"
        f"Что изменить?"
    )


def admin_ask_price() -> str:
    return "Введите новую цену в рублях (число; 0 — «по результату осмотра»):"


def admin_ask_name() -> str:
    return "Введите новое название услуги:"


def admin_invalid_price() -> str:
    return "❗️ Нужно число ≥ 0. Попробуйте ещё раз:"


def admin_invalid_name() -> str:
    return "❗️ Название слишком короткое. Попробуйте ещё раз:"


def admin_service_saved() -> str:
    return "✅ Сохранено."


def admin_ask_duration() -> str:
    return "Введите длительность услуги в минутах (число, 5–1440):"


def admin_invalid_duration() -> str:
    return "❗️ Нужно число минут от 5 до 1440. Попробуйте ещё раз:"


# --- Контакты и ссылки ---


def _info_value(value: str | None) -> str:
    return escape(value) if value else "— не задано"


def admin_settings_card(business: BusinessConfig) -> str:
    i = business.info
    return (
        "🏪 <b>Контакты и ссылки</b>\n\n"
        f"📞 Телефон: {_info_value(i.phone)}\n"
        f"📍 Адрес: {_info_value(i.address)}\n"
        f"🗺 Маршрут: {_info_value(i.route_url)}\n"
        f"🖼 Примеры работ: {_info_value(i.portfolio_url)}\n"
        f"⭐ Отзывы: {_info_value(i.reviews_url)}\n\n"
        "Выберите, что изменить:"
    )


_INFO_PROMPTS = {
    "phone": "Введите телефон студии (как показывать клиентам):",
    "address": "Введите адрес студии:",
    "route_url": "Вставьте ссылку на маршрут (2ГИС/Яндекс/Google).\n"
    "Должна начинаться с http:// или https://. «-» — убрать.",
    "portfolio_url": "Вставьте ссылку на примеры работ (альбом/Instagram).\n"
    "Должна начинаться с http:// или https://. «-» — убрать.",
    "reviews_url": "Вставьте ссылку на отзывы (2ГИС/Яндекс/канал).\n"
    "Должна начинаться с http:// или https://. «-» — убрать.",
}


def admin_ask_info(field: str) -> str:
    return _INFO_PROMPTS.get(field, "Введите новое значение:")


def admin_invalid_url() -> str:
    return "❗️ Ссылка должна начинаться с http:// или https:// (или «-», чтобы убрать). Ещё раз:"


def admin_invalid_phone() -> str:
    return "❗️ Слишком короткий номер. Введите ещё раз:"


def admin_invalid_address() -> str:
    return "❗️ Слишком короткий адрес. Введите ещё раз:"


# --- Записи по дням ---


def admin_date_header(day, count: int) -> str:
    head = f"📅 <b>{WEEKDAYS_FULL[day.weekday()]}, {fmt_date(day)}</b>"
    if count == 0:
        return head + "\n\nЗаписей нет."
    return head + f"\n\nЗаписей: {count}. Нажмите на запись, чтобы открыть."


def admin_no_sheet() -> str:
    return "Выгрузка в Google Sheets не настроена — задайте GOOGLE_SHEET_ID в .env."


# --- Добавление / удаление услуги ---


def admin_addsvc_name() -> str:
    return "➕ Новая услуга.\n\nВведите название:"


def admin_addsvc_dur() -> str:
    return "Введите длительность в минутах (5–1440):"


def admin_addsvc_price() -> str:
    return "Введите цену в рублях (число; 0 — «по результату осмотра»):"


def admin_svc_added(s: Service) -> str:
    return f"✅ Услуга добавлена: <b>{escape(s.name)}</b>"


def admin_svc_delete_confirm(s: Service) -> str:
    return (
        f"🗑 Удалить услугу <b>{escape(s.name)}</b>?\n\nУже оформленные записи на неё не пострадают."
    )


def admin_svc_deleted() -> str:
    return "✅ Услуга удалена."


# --- Режим работы ---


def _hours_str(working_day) -> str:
    if working_day is None:
        return "выходной"
    return f"{working_day.start}–{working_day.end}"


def admin_hours_header() -> str:
    return "🕐 <b>Режим работы</b>\n\nВыберите день, чтобы изменить:"


def admin_hours_day_label(wd: int, working_day) -> str:
    return f"{WEEKDAYS_SHORT[wd]} · {_hours_str(working_day)}"


def admin_hour_card(wd: int, working_day) -> str:
    return (
        f"🕐 <b>{WEEKDAYS_FULL[wd]}</b>\n\nСейчас: <b>{_hours_str(working_day)}</b>\n\nЧто сделать?"
    )


def admin_ask_hours() -> str:
    return "Введите часы работы в формате <b>10:00-20:00</b>:"


def admin_invalid_hours() -> str:
    return "❗️ Формат: 10:00-20:00, начало раньше конца. Попробуйте ещё раз:"


def admin_hours_saved() -> str:
    return "✅ Режим работы обновлён."


# --- Статистика ---


def admin_stats_text(data: dict) -> str:
    bs = data["by_status"]
    return (
        "📈 <b>Статистика бота</b>\n\n"
        "👀 <b>Посетители</b> (открыли бота)\n"
        f"• Всего: <b>{data.get('visitors_total', 0)}</b>\n"
        f"• За 7 дней: {data.get('visitors_7d', 0)}\n"
        f"• За 30 дней: {data.get('visitors_30d', 0)}\n\n"
        "🧲 <b>Воронка</b>\n"
        f"• Начали запись: {data.get('book_started', 0)}\n"
        f"• Записались: {data.get('book_confirmed', 0)}\n"
        f"• Конверсия в запись: <b>{data.get('conversion', 0)}%</b>\n\n"
        "👥 <b>Клиенты</b> (оставили контакт)\n"
        f"• Всего: <b>{data['users_total']}</b>\n"
        f"• За 7 дней: {data['users_7d']}\n"
        f"• За 30 дней: {data['users_30d']}\n\n"
        "📋 <b>Записи</b>\n"
        f"• Всего: <b>{data['appts_total']}</b>\n"
        f"• За 7 дней: {data['appts_7d']}\n"
        f"• Активных: {bs.get('confirmed', 0)}\n"
        f"• Выполнено: {bs.get('completed', 0)}\n"
        f"• Отменено: {bs.get('cancelled', 0)}"
    )


# --- Уведомления админу ---


def admin_new_booking(appt: Appointment) -> str:
    return (
        f"🔔 <b>Новая запись #{appt.id}</b>\n\n"
        f"🧰 Услуга: <b>{escape(appt.service_name)}</b>\n"
        f"🔧 Бокс: {escape(appt.doctor_name or ANY_BOX)}\n"
        f"📆 Когда: <b>{fmt_datetime(appt.start_at)}</b>\n"
        f"👤 Клиент: {escape(appt.client_name)}\n"
        f'📱 Телефон: <a href="tel:{escape(appt.client_phone)}">{escape(appt.client_phone)}</a>\n\n'
        f"Открыть: /admin → 📅 Записи"
    )


def admin_demo_locked() -> str:
    return (
        "🔒 Демо-режим: редактирование отключено.\n"
        "В вашей версии здесь меняются цены, услуги, контакты и часы — прямо из Telegram."
    )


def demo_admin_note() -> str:
    return (
        "🧪 <i>Демо-режим. Так выглядит уведомление, которое в рабочей версии "
        "приходит владельцу студии в Telegram. Сейчас оно показано вам, потому что "
        "бота тестируете вы.</i>\n\n"
    )


def admin_question(user_name: str, username: str | None, user_id: int, question: str) -> str:
    if username:
        contact = f"@{escape(username)}"
    else:
        contact = f'<a href="tg://user?id={user_id}">написать клиенту</a>'
    return (
        f"✉️ <b>Вопрос от клиента</b>\n\n👤 {escape(user_name)} ({contact})\n\n💬 {escape(question)}"
    )


# --- Кнопка «Задать вопрос» (клиент) ---


def ask_question_prompt() -> str:
    return (
        "✍️ Напишите ваш вопрос одним сообщением — мы передадим его студии, "
        "и с вами свяжутся.\n\nЧтобы отменить — /start"
    )


def ask_question_sent() -> str:
    return "✅ Ваш вопрос отправлен! Студия ответит вам в ближайшее время."


def ask_question_empty() -> str:
    return "❗️ Сообщение пустое. Напишите вопрос текстом или /start для отмены."
