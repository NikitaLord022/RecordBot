import logging
from dataclasses import dataclass
from datetime import datetime

import aiosqlite

from models import db

logger = logging.getLogger(__name__)


@dataclass
class Appointment:
    id: int
    tg_user_id: int
    service_id: str
    service_name: str
    doctor_id: str | None
    doctor_name: str | None
    start_at: datetime
    end_at: datetime
    status: str
    client_name: str
    client_phone: str


@dataclass
class Reminder:
    id: int
    appointment_id: int
    kind: str
    fire_at: datetime
    status: str
    job_name: str | None


def _row_to_appointment(row) -> Appointment:
    return Appointment(
        id=row[0],
        tg_user_id=row[1],
        service_id=row[2],
        service_name=row[3],
        doctor_id=row[4],
        doctor_name=row[5],
        start_at=datetime.fromisoformat(row[6]),
        end_at=datetime.fromisoformat(row[7]),
        status=row[8],
        client_name=row[9],
        client_phone=row[10],
    )


def _row_to_reminder(row) -> Reminder:
    return Reminder(
        id=row[0],
        appointment_id=row[1],
        kind=row[2],
        fire_at=datetime.fromisoformat(row[3]),
        status=row[4],
        job_name=row[5],
    )


# ------------------- users -------------------


async def upsert_user(tg_user_id: int, tg_chat_id: int, full_name: str, phone: str) -> None:
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO users (tg_user_id, tg_chat_id, full_name, phone)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(tg_user_id) DO UPDATE SET
                tg_chat_id = excluded.tg_chat_id,
                full_name  = excluded.full_name,
                phone      = excluded.phone,
                updated_at = datetime('now')
            """,
            (tg_user_id, tg_chat_id, full_name, phone),
        )
        await conn.commit()


async def get_user_chat_id(tg_user_id: int) -> int | None:
    async with db.connect() as conn:
        cur = await conn.execute("SELECT tg_chat_id FROM users WHERE tg_user_id = ?", (tg_user_id,))
        row = await cur.fetchone()
        return row[0] if row else None


# ------------------- appointments -------------------


async def create(
    tg_user_id: int,
    service_id: str,
    service_name: str,
    doctor_id: str | None,
    doctor_name: str | None,
    start_at: datetime,
    end_at: datetime,
    client_name: str,
    client_phone: str,
) -> int:
    async with db.connect() as conn:
        cur = await conn.execute(
            """
            INSERT INTO appointments
                (tg_user_id, service_id, service_name, doctor_id, doctor_name,
                 start_at, end_at, status, client_name, client_phone)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?)
            """,
            (
                tg_user_id,
                service_id,
                service_name,
                doctor_id,
                doctor_name,
                start_at.isoformat(),
                end_at.isoformat(),
                client_name,
                client_phone,
            ),
        )
        await conn.commit()
        return cur.lastrowid


async def create_if_free(
    tg_user_id: int,
    service_id: str,
    service_name: str,
    doctor_id: str | None,
    doctor_name: str | None,
    start_at: datetime,
    end_at: datetime,
    client_name: str,
    client_phone: str,
) -> int | None:
    """Атомарно создать запись, только если у бокса нет пересекающейся активной
    (confirmed) записи. Возвращает id или None, если слот уже занят.

    Защита от двойной записи: проверка пересечения и вставка идут в одной
    транзакции (BEGIN IMMEDIATE — блокировка записи), плюс частичный уникальный
    индекс idx_appt_unique_active_slot как подстраховка на точное совпадение слота.
    """
    async with db.connect() as conn:
        await conn.execute("BEGIN IMMEDIATE")
        try:
            cur = await conn.execute(
                "SELECT 1 FROM appointments "
                "WHERE doctor_id = ? AND status = 'confirmed' "
                "AND end_at > ? AND start_at < ? LIMIT 1",
                (doctor_id, start_at.isoformat(), end_at.isoformat()),
            )
            if await cur.fetchone() is not None:
                await conn.rollback()
                return None
            cur = await conn.execute(
                """
                INSERT INTO appointments
                    (tg_user_id, service_id, service_name, doctor_id, doctor_name,
                     start_at, end_at, status, client_name, client_phone)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?)
                """,
                (
                    tg_user_id,
                    service_id,
                    service_name,
                    doctor_id,
                    doctor_name,
                    start_at.isoformat(),
                    end_at.isoformat(),
                    client_name,
                    client_phone,
                ),
            )
            await conn.commit()
            return cur.lastrowid
        except aiosqlite.IntegrityError:
            # Сработал уникальный индекс — слот заняли в параллельной транзакции.
            await conn.rollback()
            return None
        except Exception:
            await conn.rollback()
            raise


async def get(appointment_id: int) -> Appointment | None:
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id, tg_user_id, service_id, service_name, doctor_id, doctor_name, "
            "start_at, end_at, status, client_name, client_phone "
            "FROM appointments WHERE id = ?",
            (appointment_id,),
        )
        row = await cur.fetchone()
        return _row_to_appointment(row) if row else None


async def get_active_by_user(tg_user_id: int, now: datetime) -> list[Appointment]:
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id, tg_user_id, service_id, service_name, doctor_id, doctor_name, "
            "start_at, end_at, status, client_name, client_phone "
            "FROM appointments "
            "WHERE tg_user_id = ? AND status = 'confirmed' AND start_at >= ? "
            "ORDER BY start_at",
            (tg_user_id, now.isoformat()),
        )
        rows = await cur.fetchall()
        return [_row_to_appointment(r) for r in rows]


async def get_future_confirmed(now: datetime) -> list[Appointment]:
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id, tg_user_id, service_id, service_name, doctor_id, doctor_name, "
            "start_at, end_at, status, client_name, client_phone "
            "FROM appointments "
            "WHERE status = 'confirmed' AND start_at >= ? "
            "ORDER BY start_at",
            (now.isoformat(),),
        )
        rows = await cur.fetchall()
        return [_row_to_appointment(r) for r in rows]


async def get_between(range_start: datetime, range_end: datetime) -> list[Appointment]:
    """Все подтверждённые записи в интервале [range_start, range_end) — для админки
    (записи на сегодня/завтра), без привязки к пользователю."""
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id, tg_user_id, service_id, service_name, doctor_id, doctor_name, "
            "start_at, end_at, status, client_name, client_phone "
            "FROM appointments "
            "WHERE status = 'confirmed' AND start_at >= ? AND start_at < ? "
            "ORDER BY start_at",
            (range_start.isoformat(), range_end.isoformat()),
        )
        rows = await cur.fetchall()
        return [_row_to_appointment(r) for r in rows]


async def search_by_phone(phone_digits: str, limit: int = 20) -> list[Appointment]:
    """Поиск записей по подстроке цифр телефона (админка). Свежие — первыми."""
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id, tg_user_id, service_id, service_name, doctor_id, doctor_name, "
            "start_at, end_at, status, client_name, client_phone "
            "FROM appointments "
            "WHERE replace(replace(replace(replace(client_phone,' ',''),'-',''),'(',''),')','') "
            "LIKE ? "
            "ORDER BY start_at DESC LIMIT ?",
            (f"%{phone_digits}%", limit),
        )
        rows = await cur.fetchall()
        return [_row_to_appointment(r) for r in rows]


async def update_status(appointment_id: int, status: str) -> None:
    async with db.connect() as conn:
        await conn.execute(
            "UPDATE appointments SET status = ?, updated_at = datetime('now') WHERE id = ?",
            (status, appointment_id),
        )
        await conn.commit()


async def complete_past(now: datetime) -> list[int]:
    """Помечает все подтверждённые записи, у которых визит уже завершился
    (end_at < now), статусом 'completed'. Возвращает id затронутых записей —
    чтобы синхронизировать их статус во внешних системах (Google Sheets).

    Запускается фоновым джобом: иначе прошедшие записи навсегда висят
    'confirmed' и искажают статистику.
    """
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id FROM appointments WHERE status = 'confirmed' AND end_at < ?",
            (now.isoformat(),),
        )
        ids = [r[0] for r in await cur.fetchall()]
        if ids:
            await conn.execute(
                "UPDATE appointments SET status = 'completed', updated_at = datetime('now') "
                "WHERE status = 'confirmed' AND end_at < ?",
                (now.isoformat(),),
            )
            await conn.commit()
        return ids


async def update_slot(appointment_id: int, start_at: datetime, end_at: datetime) -> None:
    async with db.connect() as conn:
        await conn.execute(
            "UPDATE appointments SET start_at = ?, end_at = ?, updated_at = datetime('now') "
            "WHERE id = ?",
            (start_at.isoformat(), end_at.isoformat(), appointment_id),
        )
        await conn.commit()


async def get_taken_slots(
    doctor_id: str, range_start: datetime, range_end: datetime
) -> list[tuple[datetime, datetime]]:
    """Возвращает интервалы (start, end) занятых записей врача в указанный диапазон."""
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT start_at, end_at FROM appointments "
            "WHERE doctor_id = ? AND status = 'confirmed' "
            "AND end_at > ? AND start_at < ?",
            (doctor_id, range_start.isoformat(), range_end.isoformat()),
        )
        rows = await cur.fetchall()
        return [(datetime.fromisoformat(r[0]), datetime.fromisoformat(r[1])) for r in rows]


# ------------------- reminders -------------------


async def create_reminder(appointment_id: int, kind: str, fire_at: datetime, job_name: str) -> int:
    async with db.connect() as conn:
        cur = await conn.execute(
            "INSERT INTO reminders (appointment_id, kind, fire_at, status, job_name) "
            "VALUES (?, ?, ?, 'scheduled', ?)",
            (appointment_id, kind, fire_at.isoformat(), job_name),
        )
        await conn.commit()
        return cur.lastrowid


async def update_reminder_job_name(reminder_id: int, job_name: str) -> None:
    async with db.connect() as conn:
        await conn.execute(
            "UPDATE reminders SET job_name = ? WHERE id = ?", (job_name, reminder_id)
        )
        await conn.commit()


async def mark_reminder_sent(reminder_id: int) -> None:
    async with db.connect() as conn:
        await conn.execute("UPDATE reminders SET status = 'sent' WHERE id = ?", (reminder_id,))
        await conn.commit()


async def cancel_reminders_for(appointment_id: int) -> list[str]:
    """Помечает все запланированные напоминания записи как cancelled,
    возвращает их job_name (для удаления из JobQueue)."""
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT job_name FROM reminders WHERE appointment_id = ? AND status = 'scheduled'",
            (appointment_id,),
        )
        rows = await cur.fetchall()
        job_names = [r[0] for r in rows if r[0]]
        await conn.execute(
            "UPDATE reminders SET status = 'cancelled' "
            "WHERE appointment_id = ? AND status = 'scheduled'",
            (appointment_id,),
        )
        await conn.commit()
        return job_names


async def get_scheduled_reminders(now: datetime) -> list[Reminder]:
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT id, appointment_id, kind, fire_at, status, job_name "
            "FROM reminders WHERE status = 'scheduled' AND fire_at >= ?",
            (now.isoformat(),),
        )
        rows = await cur.fetchall()
        return [_row_to_reminder(r) for r in rows]
