"""Учёт посещений и событий воронки для статистики в /admin.

В отличие от таблицы users (туда попадают только записавшиеся клиенты), сюда
пишется любой, кто открыл бота. Так в статистике видно реальный охват и конверсию
«зашло → записалось».
"""

import logging

from models import db

logger = logging.getLogger(__name__)

# Действия воронки.
EV_START = "start"  # открыл бота (/start)
EV_BOOK_START = "book_start"  # начал запись (нажал «Записаться»)
EV_BOOK_CONFIRMED = "book_confirmed"  # подтвердил запись


async def track_visit(tg_user_id: int) -> None:
    """Отметить посещение: новый посетитель или обновление last_seen у существующего.

    Не пробрасывает ошибки — аналитика не должна мешать основному сценарию.
    """
    try:
        async with db.connect() as conn:
            await conn.execute(
                """
                INSERT INTO visitors (tg_user_id)
                VALUES (?)
                ON CONFLICT(tg_user_id) DO UPDATE SET last_seen = datetime('now')
                """,
                (tg_user_id,),
            )
            await conn.commit()
    except Exception:
        logger.warning("Не удалось записать посещение пользователя %s", tg_user_id, exc_info=True)


async def track_event(action: str, tg_user_id: int | None = None) -> None:
    """Записать событие воронки. Ошибки не пробрасываются."""
    try:
        async with db.connect() as conn:
            await conn.execute(
                "INSERT INTO events (tg_user_id, action) VALUES (?, ?)",
                (tg_user_id, action),
            )
            await conn.commit()
    except Exception:
        logger.warning("Не удалось записать событие %s", action, exc_info=True)
