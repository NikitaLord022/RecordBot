from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, ContextTypes

from models import appointments as appt_db
from services import reminders as reminders_svc
from services import sheets as sheets_svc
from texts import ru


async def on_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    appt_id = int(query.data.split(":")[2])
    appt = await appt_db.get(appt_id)
    if appt is None or appt.status != "confirmed":
        await query.edit_message_text(ru.already_cancelled_text())
        return
    # Запись уже confirmed — просто подтверждаем восприятие
    await query.edit_message_text(ru.confirmed_again_text())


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
    tz = context.application.bot_data["tz"]
    appt = await appt_db.get(appt_id)
    context.application.create_task(sheets_svc.sync_appointment(appt, settings, tz))
    await query.edit_message_text(ru.cancelled_text())


def register(application: Application) -> None:
    application.add_handler(CallbackQueryHandler(on_confirm, pattern=r"^rem:confirm:\d+$"))
    application.add_handler(CallbackQueryHandler(on_cancel, pattern=r"^rem:cancel:\d+$"))
    # rem:reschedule:* перехватывает ConversationHandler как entry_point
