from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from keyboards.main_menu import BTN_MYAPPTS, build_main_menu
from keyboards.reminders import build_my_appt_keyboard
from models import appointments as appt_db
from services import reminders as reminders_svc
from services import sheets as sheets_svc
from texts import ru


async def show_my_appts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Работает и для inline-кнопки (callback_query), и для текста с reply-кнопки.
    query = update.callback_query
    if query:
        await query.answer()
    tz: ZoneInfo = context.application.bot_data["tz"]
    now = datetime.now(tz)
    user_id = update.effective_user.id
    appts = await appt_db.get_active_by_user(user_id, now)

    if not appts:
        if query:
            await query.edit_message_text(
                ru.my_appts_empty(),
                reply_markup=build_main_menu(),
            )
        else:
            await update.effective_message.reply_text(
                ru.my_appts_empty(),
                reply_markup=build_main_menu(),
            )
        return

    if query:
        await query.edit_message_text(ru.my_appts_header())
    else:
        await update.effective_message.reply_text(ru.my_appts_header())
    for appt in appts:
        await update.effective_message.reply_text(
            ru.my_appt_line(appt),
            reply_markup=build_my_appt_keyboard(appt.id),
            parse_mode=ParseMode.HTML,
        )
    await update.effective_message.reply_text(
        ru.main_menu_caption(),
        reply_markup=build_main_menu(),
    )


async def on_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    appt_id = int(query.data.split(":")[2])
    appt = await appt_db.get(appt_id)
    if appt is None or appt.status != "confirmed":
        await query.edit_message_text(ru.already_cancelled_text())
        return
    await appt_db.update_status(appt_id, "cancelled")
    await reminders_svc.cancel_for_appointment(context.application, appt_id)
    settings = context.application.bot_data["settings"]
    tz: ZoneInfo = context.application.bot_data["tz"]
    appt = await appt_db.get(appt_id)
    context.application.create_task(sheets_svc.sync_appointment(appt, settings, tz))
    await query.edit_message_text(ru.cancelled_text())


def register(application: Application) -> None:
    application.add_handler(CallbackQueryHandler(show_my_appts, pattern=r"^menu:myappts$"))
    # Текст с нижней reply-кнопки ведёт в тот же хендлер.
    application.add_handler(MessageHandler(filters.Text([BTN_MYAPPTS]), show_my_appts))
    application.add_handler(CallbackQueryHandler(on_cancel, pattern=r"^myappt:cancel:\d+$"))
    # myappt:reschedule:* перехватывает ConversationHandler как entry_point
