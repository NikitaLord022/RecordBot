"""Кнопка «Задать вопрос»: клиент пишет один вопрос — он уходит всем админам
студии (с контактом клиента для ответа). Упрощённая односторонняя связь —
без полноценного чата: админ отвечает клиенту напрямую в личке.
"""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from keyboards.main_menu import build_main_menu
from services import notify as notify_svc
from texts import ru

ASK = 0


async def ask_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Отмена", callback_data="ask:cancel")]])
    await query.edit_message_text(ru.ask_question_prompt(), reply_markup=kb)
    return ASK


async def ask_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()
    if not text:
        await update.message.reply_text(ru.ask_question_empty())
        return ASK
    settings = context.application.bot_data["settings"]
    user = update.effective_user
    await notify_svc.notify_question(
        context.application, settings, user.full_name, user.username, user.id, text
    )
    await update.message.reply_text(ru.ask_question_sent(), reply_markup=build_main_menu())
    return ConversationHandler.END


async def ask_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer("Отменено")
        await query.edit_message_text(ru.main_menu_caption(), reply_markup=build_main_menu())
    return ConversationHandler.END


def register(application: Application) -> None:
    application.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(ask_start, pattern=r"^menu:ask$")],
            states={
                ASK: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, ask_receive),
                    CallbackQueryHandler(ask_cancel, pattern=r"^ask:cancel$"),
                ],
            },
            fallbacks=[
                CommandHandler("cancel", ask_cancel),
                CommandHandler("start", ask_cancel),
            ],
            name="contact_ask",
            persistent=False,
            allow_reentry=True,
        )
    )
