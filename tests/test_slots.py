from datetime import datetime, time, timedelta

from config.business_loader import apply_working_hours
from models import appointments as appt_db
from services import slots


def _future_day(tz):
    return (datetime.now(tz) + timedelta(days=2)).date()


async def test_available_slots_empty_day(database, business, tz):
    day = _future_day(tz)
    now = datetime.now(tz)
    res = await slots.get_available_slots(
        day=day,
        doctor_id="box1",
        service_id="wash",
        business=business,
        slot_step_min=30,
        tz=tz,
        today=now.date(),
        now=now,
    )
    # 10:00..17:00 с шагом 30 мин (мойка 60 мин, конец 18:00) → 15 слотов
    assert len(res) == 15
    assert res[0].strftime("%H:%M") == "10:00"
    assert res[-1].strftime("%H:%M") == "17:00"


async def test_taken_slot_excluded(database, business, tz):
    day = _future_day(tz)
    now = datetime.now(tz)
    start = datetime.combine(day, time(12, 0), tzinfo=tz)
    end = start + timedelta(minutes=60)
    await appt_db.upsert_user(1, 1, "U", "+79149585188")
    await appt_db.create(1, "wash", "Мойка", "box1", "Бокс 1", start, end, "U", "+79149585188")

    res = await slots.get_available_slots(
        day=day,
        doctor_id="box1",
        service_id="wash",
        business=business,
        slot_step_min=30,
        tz=tz,
        today=now.date(),
        now=now,
    )
    times = [s.strftime("%H:%M") for s in res]
    assert "12:00" not in times  # занято
    assert "11:30" not in times  # 11:30-12:30 пересекается с занятым 12:00-13:00
    assert "11:00" in times  # 11:00-12:00 не пересекается → свободно
    assert "13:00" in times  # после занятого слота свободно


async def test_find_free_doctor_picks_other_box(database, business, tz):
    day = _future_day(tz)
    start = datetime.combine(day, time(12, 0), tzinfo=tz)
    end = start + timedelta(minutes=60)
    await appt_db.upsert_user(1, 1, "U", "+7")
    await appt_db.create(1, "wash", "Мойка", "box1", "Бокс 1", start, end, "U", "+79149585188")

    free = await slots.find_free_doctor(start, end, "wash", business, day, tz)
    assert free is not None
    assert free.id == "box2"  # box1 занят → выбран box2


async def test_create_if_free_blocks_double_booking(database, tz):
    day = _future_day(tz)
    start = datetime.combine(day, time(12, 0), tzinfo=tz)
    end = start + timedelta(minutes=60)
    await appt_db.upsert_user(1, 1, "U", "+79149585188")

    a1 = await appt_db.create_if_free(
        1, "wash", "Мойка", "box1", "Бокс 1", start, end, "U", "+79149585188"
    )
    assert a1 is not None

    # тот же слот того же бокса — отказ
    a2 = await appt_db.create_if_free(
        2, "wash", "Мойка", "box1", "Бокс 1", start, end, "U2", "+79149585199"
    )
    assert a2 is None

    # пересекающийся слот (12:30-13:30) — тоже отказ
    s2 = datetime.combine(day, time(12, 30), tzinfo=tz)
    a3 = await appt_db.create_if_free(
        3, "wash", "Мойка", "box1", "Бокс 1", s2, s2 + timedelta(minutes=60), "U3", "+79149585200"
    )
    assert a3 is None

    # другой бокс на то же время — можно
    a4 = await appt_db.create_if_free(
        4, "wash", "Мойка", "box2", "Бокс 2", start, end, "U4", "+79149585201"
    )
    assert a4 is not None


async def test_closed_day_has_no_slots(database, business, tz):
    day = _future_day(tz)
    closed = apply_working_hours(business, {day.weekday(): None})
    now = datetime.now(tz)
    res = await slots.get_available_slots(
        day=day,
        doctor_id="box1",
        service_id="wash",
        business=closed,
        slot_step_min=30,
        tz=tz,
        today=now.date(),
        now=now,
    )
    assert res == []
