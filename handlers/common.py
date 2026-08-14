import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from keyboards.main_menu import build_main_menu, build_reply_menu
from models import analytics
from texts import ru

logger = logging.getLogger(__name__)


def _webapp_url(context: ContextTypes.DEFAULT_TYPE) -> str:
    settings = context.application.bot_data.get("settings")
    if settings and getattr(settings, "webapp_enabled", False):
        return settings.webapp_url
    return ""


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    business = context.application.bot_data["business"]
    # Учёт посещения для статистики/воронки (не блокирует приветствие).
    if update.effective_user:
        await analytics.track_visit(update.effective_user.id)
        await analytics.track_event(analytics.EV_START, update.effective_user.id)
    # Приветствие сразу включает нижнюю reply-клавиатуру…
    await update.effective_message.reply_text(
        ru.greeting(business),
        reply_markup=build_reply_menu(),
        parse_mode=ParseMode.HTML,
    )
    # …а следом — привычное inline-меню (кнопка «Записаться» = Mini App, если есть URL).
    await update.effective_message.reply_text(
        ru.main_menu_caption(),
        reply_markup=build_main_menu(_webapp_url(context)),
    )


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        ru.main_menu_caption(),
        reply_markup=build_main_menu(_webapp_url(context)),
    )
    # Гарантируем, что нижняя клавиатура присутствует на главном меню.
    await update.effective_message.reply_text(
        ru.reply_menu_hint(),
        reply_markup=build_reply_menu(),
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Ошибка обработки апдейта", exc_info=context.error)
    try:
        if isinstance(update, Update) and update.effective_message:
            await update.effective_message.reply_text(ru.error_text())
    except Exception:
        logger.exception("Не удалось отправить сообщение об ошибке пользователю")
