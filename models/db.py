import logging
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_user_id   INTEGER PRIMARY KEY,
    tg_chat_id   INTEGER NOT NULL,
    full_name    TEXT,
    phone        TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS appointments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_user_id      INTEGER NOT NULL REFERENCES users(tg_user_id),
    service_id      TEXT    NOT NULL,
    service_name    TEXT    NOT NULL,
    doctor_id       TEXT,
    doctor_name     TEXT,
    start_at        TEXT    NOT NULL,
    end_at          TEXT    NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('confirmed','cancelled','rescheduled','completed')),
    client_name     TEXT    NOT NULL,
    client_phone    TEXT    NOT NULL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_appt_doctor_time ON appointments(doctor_id, start_at);
CREATE INDEX IF NOT EXISTS idx_appt_user_status ON appointments(tg_user_id, status);
CREATE INDEX IF NOT EXISTS idx_appt_future_confirmed ON appointments(start_at, status);

CREATE TABLE IF NOT EXISTS reminders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id  INTEGER NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
    kind            TEXT    NOT NULL CHECK (kind IN ('h24','h2')),
    fire_at         TEXT    NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('scheduled','sent','cancelled')),
    job_name        TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_rem_appt ON reminders(appointment_id);
CREATE INDEX IF NOT EXISTS idx_rem_status ON reminders(status, fire_at);

CREATE TABLE IF NOT EXISTS service_overrides (
    service_id   TEXT PRIMARY KEY,
    name         TEXT,
    price        REAL,
    duration_min INTEGER,
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS info_overrides (
    field       TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Услуги, добавленные админом (поверх business.yaml).
CREATE TABLE IF NOT EXISTS custom_services (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    duration_min INTEGER NOT NULL,
    price        REAL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Услуги из business.yaml, скрытые админом (id).
CREATE TABLE IF NOT EXISTS deleted_services (
    service_id  TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Переопределение режима работы по дням недели (0..6).
-- start/end = NULL → выходной; строка отсутствует → берётся из business.yaml.
CREATE TABLE IF NOT EXISTS working_hours_ov (
    weekday     INTEGER PRIMARY KEY,
    start       TEXT,
    end         TEXT,
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Посетители: любой, кто хоть раз открыл бота (/start). Нужно для воронки
-- «зашло → записалось» в статистике (отдельно от users, где только записавшиеся).
CREATE TABLE IF NOT EXISTS visitors (
    tg_user_id  INTEGER PRIMARY KEY,
    first_seen  TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- События воронки (start / book_start / book_confirmed) — для конверсии в админке.
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_user_id  INTEGER,
    action      TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_events_action_time ON events(action, created_at);
"""


_db_path: Path | None = None


def configure(db_path: Path) -> None:
    global _db_path
    _db_path = db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)


def get_db_path() -> Path:
    if _db_path is None:
        raise RuntimeError("DB не сконфигурирована — вызови configure() при старте")
    return _db_path


async def _safe_add_column(conn, table: str, column: str, ddl: str) -> None:
    """Идемпотентно добавить колонку в существующую таблицу (лёгкая миграция)."""
    try:
        await conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    except Exception:
        pass  # колонка уже есть


async def _safe_exec(conn, sql: str) -> None:
    """Выполнить DDL, не падая, если объект уже есть или данные мешают (миграция)."""
    try:
        await conn.execute(sql)
    except Exception:
        logger.warning("Миграция пропущена: %s", sql, exc_info=True)


# Один бокс не может иметь две АКТИВНЫЕ записи на одно и то же время — защита от
# двойной записи на уровне БД (частичный уникальный индекс).
_UNIQUE_SLOT_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_appt_unique_active_slot "
    "ON appointments(doctor_id, start_at) WHERE status = 'confirmed'"
)


async def init_schema() -> None:
    async with aiosqlite.connect(get_db_path()) as conn:
        # WAL даёт быстрые коммиты (особенно на Windows) и параллельное чтение во
        # время записи — режим хранится в файле БД и действует для всех соединений.
        await conn.execute("PRAGMA journal_mode=WAL")
        await conn.execute("PRAGMA synchronous=NORMAL")
        await conn.executescript(SCHEMA)
        # Миграции для БД, созданных более ранней версией.
        await _safe_add_column(conn, "service_overrides", "duration_min", "INTEGER")
        await _safe_exec(conn, _UNIQUE_SLOT_INDEX)
        await conn.commit()
    logger.info("Схема БД готова: %s", get_db_path())


@asynccontextmanager
async def connect():
    """Контекст-менеджер: async with connect() as conn: ...

    На каждом соединении выставляем synchronous=NORMAL (быстрые коммиты в паре с
    WAL) и busy_timeout (ждать вместо ошибки 'database is locked' при параллельной
    записи), вместо того чтобы падать сразу.
    """
    conn = await aiosqlite.connect(get_db_path())
    try:
        await conn.execute("PRAGMA synchronous=NORMAL")
        await conn.execute("PRAGMA busy_timeout=5000")
        yield conn
    finally:
        await conn.close()
