from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def build_reminder_keyboard(appointment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Подтвердить", callback_data=f"rem:confirm:{appointment_id}")],
            [
                InlineKeyboardButton(
                    "🔄 Перенести", callback_data=f"rem:reschedule:{appointment_id}"
                )
            ],
            [InlineKeyboardButton("❌ Отменить", callback_data=f"rem:cancel:{appointment_id}")],
        ]
    )


def build_my_appt_keyboard(appointment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🔄 Перенести", callback_data=f"myappt:reschedule:{appointment_id}"
                ),
                InlineKeyboardButton(
                    "❌ Отменить", callback_data=f"myappt:cancel:{appointment_id}"
                ),
            ],
        ]
    )
