"""Наполнение демо-БД правдоподобными данными, чтобы на показе админка и
статистика не были пустыми.

Создаёт несколько клиентов, записей (на ближайшие дни + одна выполненная и одна
отменённая для разнообразия статусов) и события воронки (посетители/записи).

Запуск (из корня проекта, в venv):
    python -m scripts.seed_demo

Берёт путь к БД из переменной окружения DB_PATH (по умолчанию data/bot.db) и
таймзону из TZ (по умолчанию Asia/Irkutsk). Идемпотентно для пользователей
(upsert), но записи добавляет при каждом запуске — для чистой демо удали файл БД
перед сидом.
"""

import asyncio
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from models import analytics, db
from models import appointments as appt_db

CLIENTS = [
    (900001, "Алексей", "+7 914 111-22-33"),
    (900002, "Марина", "+7 902 333-44-55"),
    (900003, "Сергей", "+7 950 666-77-88"),
    (900004, "Ольга", "+7 983 999-00-11"),
]

# (offset_дней, час, минута, service_id, service_name, box_id, box_name, статус)
APPTS = [
    (0, 14, 0, "wash_complex", "Комплексная мойка", "box1", "Бокс 1", "confirmed"),
    (0, 16, 30, "polish_headlights", "Полировка фар", "box2", "Бокс 2", "confirmed"),
    (1, 11, 0, "dryclean_express", "Экспресс-химчистка салона", "box1", "Бокс 1", "confirmed"),
    (2, 13, 0, "engine_detailing", "Детейлинг двигателя", "box2", "Бокс 2", "confirmed"),
    (-1, 12, 0, "wash_complex", "Комплексная мойка", "box1", "Бокс 1", "completed"),
    (1, 17, 0, "wash_complex", "Комплексная мойка", "box2", "Бокс 2", "cancelled"),
]


async def main() -> None:
    db_path = Path(os.getenv("DB_PATH", "data/bot.db"))
    tz = ZoneInfo(os.getenv("TZ", "Asia/Irkutsk"))
    db.configure(db_path)
    await db.init_schema()

    for uid, name, phone in CLIENTS:
        await appt_db.upsert_user(uid, uid, name, phone)

    today = datetime.now(tz).date()
    for i, (off, hh, mm, sid, sname, did, dname, status) in enumerate(APPTS):
        client = CLIENTS[i % len(CLIENTS)]
        day = today + timedelta(days=off)
        start = datetime.combine(day, datetime.min.time(), tzinfo=tz).replace(hour=hh, minute=mm)
        end = start + timedelta(minutes=60)
        appt_id = await appt_db.create(
            client[0], sid, sname, did, dname, start, end, client[1], client[2]
        )
        if status != "confirmed":
            await appt_db.update_status(appt_id, status)

    # Воронка: 12 посетителей, 6 начали запись, 5 записались (конверсия ~42%).
    for uid in range(910000, 910012):
        await analytics.track_visit(uid)
        await analytics.track_event(analytics.EV_START, uid)
    for uid in range(910000, 910006):
        await analytics.track_event(analytics.EV_BOOK_START, uid)
    for uid in range(910000, 910005):
        await analytics.track_event(analytics.EV_BOOK_CONFIRMED, uid)

    print(f"[OK] Демонстрационные данные записаны в {db_path}")


if __name__ == "__main__":
    asyncio.run(main())
