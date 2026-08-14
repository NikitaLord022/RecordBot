from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

# Единые лейблы кнопок главного меню. Используются и в inline-, и в нижней
# reply-клавиатуре, и в фильтрах текстовых сообщений — так лейблы гарантированно
# совпадают (включая эмодзи), а текст с reply-кнопки попадает в те же хендлеры,
# что и нажатие inline-кнопки.
BTN_BOOK = "📅 Записаться"
BTN_PRICE = "💰 Прайс"
BTN_INFO = "ℹ️ О студии"
BTN_MYAPPTS = "🗂 Мои записи"
BTN_ASK = "✍️ Задать вопрос"


def build_main_menu(webapp_url: str | None = None) -> InlineKeyboardMarkup:
    """Если задан webapp_url — кнопка «Записаться» открывает Mini App (web_app),
    иначе — прежний инлайн-флоу (callback_data='menu:book')."""
    if webapp_url:
        book_btn = InlineKeyboardButton(BTN_BOOK, web_app=WebAppInfo(url=webapp_url))
    else:
        book_btn = InlineKeyboardButton(BTN_BOOK, callback_data="menu:book")
    return InlineKeyboardMarkup(
        [
            [book_btn],
            [InlineKeyboardButton(BTN_PRICE, callback_data="menu:price")],
            [InlineKeyboardButton(BTN_MYAPPTS, callback_data="menu:myappts")],
            [InlineKeyboardButton(BTN_INFO, callback_data="menu:info")],
            [InlineKeyboardButton(BTN_ASK, callback_data="menu:ask")],
        ]
    )


def build_reply_menu() -> ReplyKeyboardMarkup:
    """Нижняя постоянная reply-клавиатура главного меню (сворачивается средствами
    Telegram). Лейблы те же, что у inline-кнопок главного меню."""
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(BTN_BOOK), KeyboardButton(BTN_PRICE)],
            [KeyboardButton(BTN_MYAPPTS), KeyboardButton(BTN_INFO)],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Выберите действие из меню",
    )
