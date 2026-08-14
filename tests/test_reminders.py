"""Тесты планирования напоминаний: прод (за 24ч / за 2ч) и демо (после записи)."""

from datetime import datetime, timedelta
from types import SimpleNamespace

from models import appointments as appt_db
from services import reminders


class FakeJobQueue:
    def __init__(self):
        self.calls = []

    def run_once(self, callback, when, name=None, data=None):
        self.calls.append(SimpleNamespace(when=when, name=name, data=data))

    def get_jobs_by_name(self, name):
        return []


class FakeApp:
    def __init__(self):
        self.job_queue = FakeJobQueue()
        self.bot_data = {}


def _settings(**kw):
    base = dict(
        reminder_after_booking=False,
        reminder_offset_seconds=86400,  # 24ч
        reminder_2h_enabled=False,
        reminder_offset_2_seconds=7200,  # 2ч
    )
    base.update(kw)
    return SimpleNamespace(**base)


async def _make_appt(tz, start):
    await appt_db.upsert_user(1, 1, "U", "+79149585188")
    end = start + timedelta(minutes=60)
    aid = await appt_db.create(
        1, "wash", "Мойка", "box1", "Бокс 1", start, end, "U", "+79149585188"
    )
    return await appt_db.get(aid)


async def test_reminder_24h_before(database, tz):
    app = FakeApp()
    start = datetime.now(tz) + timedelta(days=3)
    appt = await _make_appt(tz, start)

    await reminders.schedule_for_appointment(app, appt, _settings(), tz)

    assert len(app.job_queue.calls) == 1
    fire = app.job_queue.calls[0].when
    expected = start - timedelta(seconds=86400)
    assert abs((fire - expected).total_seconds()) < 1


async def test_reminder_24h_and_2h(database, tz):
    app = FakeApp()
    start = datetime.now(tz) + timedelta(days=3)
    appt = await _make_appt(tz, start)

    await reminders.schedule_for_appointment(app, appt, _settings(reminder_2h_enabled=True), tz)

    assert len(app.job_queue.calls) == 2
    kinds = {c.data["kind"] for c in app.job_queue.calls}
    assert kinds == {"h24", "h2"}
    h2 = next(c for c in app.job_queue.calls if c.data["kind"] == "h2")
    assert abs((h2.when - (start - timedelta(seconds=7200))).total_seconds()) < 1


async def test_reminder_demo_after_booking(database, tz):
    app = FakeApp()
    start = datetime.now(tz) + timedelta(days=3)
    appt = await _make_appt(tz, start)
    now = datetime.now(tz)

    await reminders.schedule_for_appointment(
        app, appt, _settings(reminder_after_booking=True, reminder_offset_seconds=60), tz
    )

    assert len(app.job_queue.calls) == 1  # в демо второго напоминания нет
    fire = app.job_queue.calls[0].when
    assert abs((fire - (now + timedelta(seconds=60))).total_seconds()) < 5
