from datetime import date, datetime

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from config.business_loader import Doctor, Service
from texts import ru

# Схема callback_data:
#   book:srv:<id>            — выбор услуги
#   book:doc:<id|any>        — выбор врача
#   book:date:<YYYY-MM-DD>   — выбор даты
#   book:time:<HH:MM>        — выбор времени
#   book:back                — назад на шаг
#   book:cancel              — отмена
#   book:confirm             — подтвердить


def services_keyboard(services: tuple[Service, ...]) -> InlineKeyboardMarkup:
    rows = []
    for s in services:
        label = s.name
        if s.price is not None:
            label += f" · {ru.fmt_price(s.price)} ₽"
        rows.append([InlineKeyboardButton(label, callback_data=f"book:srv:{s.id}")])
    rows.append([InlineKeyboardButton("❌ Отмена", callback_data="book:cancel")])
    return InlineKeyboardMarkup(rows)


def doctors_keyboard(doctors: tuple[Doctor, ...]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton("👥 Любой свободный бокс", callback_data="book:doc:any")]]
    for d in doctors:
        label = f"{d.name} · {d.specialty}" if d.specialty else d.name
        rows.append([InlineKeyboardButton(label, callback_data=f"book:doc:{d.id}")])
    rows.append(
        [
            InlineKeyboardButton("← Назад", callback_data="book:back"),
            InlineKeyboardButton("❌ Отмена", callback_data="book:cancel"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def dates_keyboard(dates: list[date], show_back: bool = True) -> InlineKeyboardMarkup:
    rows = []
    row = []
    for d in dates:
        row.append(
            InlineKeyboardButton(ru.fmt_date_button(d), callback_data=f"book:date:{d.isoformat()}")
        )
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    bottom = []
    if show_back:
        bottom.append(InlineKeyboardButton("← Назад", callback_data="book:back"))
    bottom.append(InlineKeyboardButton("❌ Отмена", callback_data="book:cancel"))
    rows.append(bottom)
    return InlineKeyboardMarkup(rows)


def times_keyboard(slots: list[tuple[datetime, bool]]) -> InlineKeyboardMarkup:
    """Сетка времени: свободные слоты кликабельны, занятые показаны серыми
    (🚫 HH:MM) и не нажимаются (book:busy)."""
    rows = []
    row = []
    for t, available in slots:
        hhmm = t.strftime("%H:%M")
        if available:
            btn = InlineKeyboardButton(hhmm, callback_data=f"book:time:{hhmm}")
        else:
            btn = InlineKeyboardButton(f"🚫 {hhmm}", callback_data="book:busy")
        row.append(btn)
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append(
        [
            InlineKeyboardButton("← Назад", callback_data="book:back"),
            InlineKeyboardButton("❌ Отмена", callback_data="book:cancel"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def empty_day_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("← К выбору даты", callback_data="book:back")],
            [InlineKeyboardButton("❌ Отмена", callback_data="book:cancel")],
        ]
    )


def phone_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [[KeyboardButton("📱 Отправить мой контакт", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Подтвердить запись", callback_data="book:confirm")],
            [
                InlineKeyboardButton("← Назад", callback_data="book:back"),
                InlineKeyboardButton("❌ Отмена", callback_data="book:cancel"),
            ],
        ]
    )
