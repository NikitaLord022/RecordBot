"""Статистика использования бота — для оценки активности студии
(сколько уникальных пользователей, записей, по статусам). Используется в /admin.
"""

from datetime import UTC, datetime, timedelta

from models import db


def _utc_threshold(days: int) -> str:
    """Порог created_at за последние N дней в формате SQLite datetime('now') (UTC)."""
    dt = datetime.now(UTC) - timedelta(days=days)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


async def _scalar(sql: str, params: tuple = ()) -> int:
    async with db.connect() as conn:
        cur = await conn.execute(sql, params)
        row = await cur.fetchone()
        return int(row[0]) if row and row[0] is not None else 0


async def count_users() -> int:
    return await _scalar("SELECT COUNT(*) FROM users")


async def count_users_since(days: int) -> int:
    return await _scalar(
        "SELECT COUNT(*) FROM users WHERE created_at >= ?", (_utc_threshold(days),)
    )


async def count_appointments() -> int:
    return await _scalar("SELECT COUNT(*) FROM appointments")


async def count_appointments_since(days: int) -> int:
    return await _scalar(
        "SELECT COUNT(*) FROM appointments WHERE created_at >= ?", (_utc_threshold(days),)
    )


async def count_by_status() -> dict[str, int]:
    async with db.connect() as conn:
        cur = await conn.execute("SELECT status, COUNT(*) FROM appointments GROUP BY status")
        rows = await cur.fetchall()
        return {r[0]: int(r[1]) for r in rows}


async def count_visitors() -> int:
    return await _scalar("SELECT COUNT(*) FROM visitors")


async def count_visitors_since(days: int) -> int:
    return await _scalar(
        "SELECT COUNT(*) FROM visitors WHERE last_seen >= ?", (_utc_threshold(days),)
    )


async def count_events(action: str, days: int | None = None) -> int:
    if days is None:
        return await _scalar("SELECT COUNT(*) FROM events WHERE action = ?", (action,))
    return await _scalar(
        "SELECT COUNT(*) FROM events WHERE action = ? AND created_at >= ?",
        (action, _utc_threshold(days)),
    )


async def collect() -> dict:
    """Сводка для админ-панели."""
    by_status = await count_by_status()
    visitors_total = await count_visitors()
    book_started = await count_events("book_start")
    book_confirmed = await count_events("book_confirmed")
    # Конверсия «зашло → записалось»: записей к посетителям (в %). Если посетителей
    # ещё нет — 0, чтобы не делить на ноль.
    conversion = round(100 * book_confirmed / visitors_total) if visitors_total else 0
    return {
        "users_total": await count_users(),
        "users_7d": await count_users_since(7),
        "users_30d": await count_users_since(30),
        "appts_total": await count_appointments(),
        "appts_7d": await count_appointments_since(7),
        "by_status": by_status,
        "visitors_total": visitors_total,
        "visitors_7d": await count_visitors_since(7),
        "visitors_30d": await count_visitors_since(30),
        "book_started": book_started,
        "book_confirmed": book_confirmed,
        "conversion": conversion,
    }
