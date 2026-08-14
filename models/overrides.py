"""Правки из админки (хранятся в БД, накладываются на config/business.yaml при
старте и после каждого изменения):
  • услуги — цена / название / длительность (service_overrides);
  • контакты студии — телефон / адрес / ссылки (info_overrides).
"""

from models import db

# --------------------------- услуги ---------------------------


async def get_service_overrides() -> dict[str, dict]:
    """{service_id: {"name": str|None, "price": float|None, "duration_min": int|None}}."""
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT service_id, name, price, duration_min FROM service_overrides"
        )
        rows = await cur.fetchall()
        return {r[0]: {"name": r[1], "price": r[2], "duration_min": r[3]} for r in rows}


async def set_service_override(
    service_id: str,
    name: str | None = None,
    price: float | None = None,
    duration_min: int | None = None,
) -> None:
    """Upsert правки услуги. Переданное поле обновляется, непереданное (None) — нет."""
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO service_overrides (service_id, name, price, duration_min)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(service_id) DO UPDATE SET
                name         = COALESCE(excluded.name, service_overrides.name),
                price        = COALESCE(excluded.price, service_overrides.price),
                duration_min = COALESCE(excluded.duration_min, service_overrides.duration_min),
                updated_at   = datetime('now')
            """,
            (service_id, name, price, duration_min),
        )
        await conn.commit()


# --------------------------- добавленные / удалённые услуги ---------------------------


async def get_custom_services() -> list[dict]:
    """Услуги, добавленные админом поверх business.yaml."""
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id, name, duration_min, price FROM custom_services ORDER BY created_at"
        )
        rows = await cur.fetchall()
        return [{"id": r[0], "name": r[1], "duration_min": r[2], "price": r[3]} for r in rows]


async def add_custom_service(
    service_id: str, name: str, duration_min: int, price: float | None
) -> None:
    async with db.connect() as conn:
        await conn.execute(
            "INSERT INTO custom_services (id, name, duration_min, price) VALUES (?, ?, ?, ?)",
            (service_id, name, duration_min, price),
        )
        await conn.commit()


async def delete_custom_service(service_id: str) -> None:
    async with db.connect() as conn:
        await conn.execute("DELETE FROM custom_services WHERE id = ?", (service_id,))
        await conn.commit()


async def get_deleted_ids() -> set[str]:
    """id услуг из business.yaml, скрытых админом."""
    async with db.connect() as conn:
        cur = await conn.execute("SELECT service_id FROM deleted_services")
        rows = await cur.fetchall()
        return {r[0] for r in rows}


async def mark_service_deleted(service_id: str) -> None:
    async with db.connect() as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO deleted_services (service_id) VALUES (?)", (service_id,)
        )
        await conn.commit()


# --------------------------- контакты студии ---------------------------


async def get_info_overrides() -> dict[str, str]:
    """{field: value} по полям BusinessInfo (phone, address, route_url, ...)."""
    async with db.connect() as conn:
        cur = await conn.execute("SELECT field, value FROM info_overrides")
        rows = await cur.fetchall()
        return {r[0]: r[1] for r in rows}


async def get_working_hours_overrides() -> dict[int, dict | None]:
    """{weekday: {"start","end"}} — рабочий день; {weekday: None} — выходной."""
    async with db.connect() as conn:
        cur = await conn.execute("SELECT weekday, start, end FROM working_hours_ov")
        rows = await cur.fetchall()
        result: dict[int, dict | None] = {}
        for wd, start, end in rows:
            result[wd] = {"start": start, "end": end} if (start and end) else None
        return result


async def set_working_day(weekday: int, start: str | None, end: str | None) -> None:
    """Сохранить часы дня. start/end = None → выходной."""
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO working_hours_ov (weekday, start, end)
            VALUES (?, ?, ?)
            ON CONFLICT(weekday) DO UPDATE SET
                start = excluded.start,
                end = excluded.end,
                updated_at = datetime('now')
            """,
            (weekday, start, end),
        )
        await conn.commit()


async def set_info_override(field: str, value: str) -> None:
    """Сохранить правку поля контактов студии (пустая строка = очистить)."""
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO info_overrides (field, value)
            VALUES (?, ?)
            ON CONFLICT(field) DO UPDATE SET
                value = excluded.value,
                updated_at = datetime('now')
            """,
            (field, value),
        )
        await conn.commit()
