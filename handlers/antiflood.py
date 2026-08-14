"""Антифлуд-защита: не даём одному пользователю «завалить» бота частыми
сообщениями/нажатиями. Реализовано как TypeHandler в группе -1 (выполняется
раньше всех остальных хендлеров); при превышении лимита апдейт отбрасывается
через ApplicationHandlerStop.
"""

import logging
import time
from collections import defaultdict, deque

from telegram import Update
from telegram.ext import Application, ApplicationHandlerStop, ContextTypes, TypeHandler

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 10.0  # окно подсчёта
MAX_UPDATES = 20  # максимум апдейтов на пользователя за окно
WARN_COOLDOWN = 30.0  # как часто предупреждать пользователя

_hits: dict[int, deque[float]] = defaultdict(deque)
_warned_at: dict[int, float] = {}


async def antiflood(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user is None:
        return

    now = time.monotonic()
    dq = _hits[user.id]
    dq.append(now)
    while dq and now - dq[0] > WINDOW_SECONDS:
        dq.popleft()

    if len(dq) <= MAX_UPDATES:
        return

    # Превышение лимита — отбрасываем апдейт, изредка предупреждаем пользователя.
    if now - _warned_at.get(user.id, 0.0) > WARN_COOLDOWN:
        _warned_at[user.id] = now
        logger.warning(
            "Антифлуд: пользователь %s превысил лимит (%d за %.0f c)",
            user.id,
            len(dq),
            WINDOW_SECONDS,
        )
        try:
            if update.callback_query:
                await update.callback_query.answer(
                    "Слишком часто — подождите немного", show_alert=False
                )
            elif update.effective_message:
                await update.effective_message.reply_text(
                    "⏳ Слишком много запросов. Подождите немного."
                )
        except Exception:
            pass

    raise ApplicationHandlerStop


def register(application: Application) -> None:
    application.add_handler(TypeHandler(Update, antiflood), group=-1)
