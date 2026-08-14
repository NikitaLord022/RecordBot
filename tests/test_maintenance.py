"""Тесты автозакрытия прошедших записей и аналитики (посетители/воронка)."""

from datetime import datetime, timedelta

from models import analytics, stats
from models import appointments as appt_db


async def test_complete_past_marks_only_finished(database, tz):
    await appt_db.upsert_user(1, 1, "A", "+79149585188")
    now = datetime.now(tz)

    # Прошедшая запись (закончилась час назад).
    past_start = now - timedelta(hours=2)
    past_end = now - timedelta(hours=1)
    past_id = await appt_db.create(
        1, "wash", "Мойка", "box1", "Бокс 1", past_start, past_end, "A", "+79149585188"
    )
    # Будущая запись — трогать нельзя.
    fut_start = now + timedelta(days=1)
    fut_end = fut_start + timedelta(hours=1)
    fut_id = await appt_db.create(
        1, "wash", "Мойка", "box1", "Бокс 1", fut_start, fut_end, "A", "+79149585188"
    )

    affected = await appt_db.complete_past(now)
    assert affected == [past_id]

    assert (await appt_db.get(past_id)).status == "completed"
    assert (await appt_db.get(fut_id)).status == "confirmed"

    # Повторный прогон ничего не делает (идемпотентность).
    assert await appt_db.complete_past(now) == []


async def test_visitors_and_funnel(database, tz):
    # Один и тот же посетитель учитывается один раз.
    await analytics.track_visit(10)
    await analytics.track_visit(10)
    await analytics.track_visit(20)
    await analytics.track_event(analytics.EV_BOOK_START, 10)
    await analytics.track_event(analytics.EV_BOOK_CONFIRMED, 10)

    data = await stats.collect()
    assert data["visitors_total"] == 2
    assert data["book_started"] == 1
    assert data["book_confirmed"] == 1
    # 1 запись из 2 посетителей → 50%.
    assert data["conversion"] == 50
