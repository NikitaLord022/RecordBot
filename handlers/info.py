from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from keyboards.main_menu import BTN_INFO, BTN_PRICE, build_main_menu
from texts import ru


async def show_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Один и тот же хендлер обслуживает inline-кнопку (callback_query) и текст
    # с нижней reply-кнопки (обычное сообщение).
    query = update.callback_query
    if query:
        await query.answer()
    business = context.application.bot_data["business"]
    rows = []
    if business.info.route_url:
        rows.append([InlineKeyboardButton("🗺 Построить маршрут", url=business.info.route_url)])
    if business.info.portfolio_url:
        rows.append([InlineKeyboardButton("🖼 Примеры работ", url=business.info.portfolio_url)])
    if business.info.reviews_url:
        rows.append([InlineKeyboardButton("⭐ Отзывы", url=business.info.reviews_url)])
    if business.info.website:
        rows.append([InlineKeyboardButton("🌐 Сайт студии", url=business.info.website)])
    rows.append([InlineKeyboardButton("← В меню", callback_data="menu:main")])
    markup = InlineKeyboardMarkup(rows)
    if query:
        await query.edit_message_text(
            ru.info_text(business),
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
    else:
        await update.effective_message.reply_text(
            ru.info_text(business),
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )


async def show_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Прайс: список услуг текстом (переносится, длинные названия видны целиком),
    снизу — кнопки действий «Записаться» / «В меню»."""
    query = update.callback_query
    if query:
        await query.answer()
    business = context.application.bot_data["business"]
    rows = [
        [InlineKeyboardButton("📅 Записаться", callback_data="menu:book")],
        [InlineKeyboardButton("← В меню", callback_data="menu:main")],
    ]
    markup = InlineKeyboardMarkup(rows)
    text = ru.price_list_text(business)
    if query:
        await query.edit_message_text(text, reply_markup=markup, parse_mode=ParseMode.HTML)
    else:
        await update.effective_message.reply_text(
            text, reply_markup=markup, parse_mode=ParseMode.HTML
        )


async def back_to_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        ru.main_menu_caption(),
        reply_markup=build_main_menu(),
    )


def register(application: Application) -> None:
    application.add_handler(CallbackQueryHandler(show_info, pattern=r"^menu:info$"))
    application.add_handler(CallbackQueryHandler(show_price, pattern=r"^menu:price$"))
    # Текст с нижних reply-кнопок ведёт в те же хендлеры.
    application.add_handler(MessageHandler(filters.Text([BTN_INFO]), show_info))
    application.add_handler(MessageHandler(filters.Text([BTN_PRICE]), show_price))
    application.add_handler(CallbackQueryHandler(back_to_menu, pattern=r"^menu:main$"))
