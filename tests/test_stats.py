from datetime import datetime, timedelta

from models import appointments as appt_db
from models import stats


async def test_stats_counts(database, tz):
    await appt_db.upsert_user(1, 1, "A", "+79149585188")
    await appt_db.upsert_user(2, 2, "B", "+79149585199")

    start = datetime.now(tz) + timedelta(days=2)
    end = start + timedelta(minutes=60)
    a1 = await appt_db.create(1, "wash", "Мойка", "box1", "Бокс 1", start, end, "A", "+79149585188")
    await appt_db.create(
        2,
        "wash",
        "Мойка",
        "box1",
        "Бокс 1",
        start + timedelta(hours=2),
        end + timedelta(hours=2),
        "B",
        "+79149585199",
    )
    await appt_db.update_status(a1, "completed")

    data = await stats.collect()
    assert data["users_total"] == 2
    assert data["users_7d"] == 2
    assert data["appts_total"] == 2
    assert data["appts_7d"] == 2
    assert data["by_status"].get("confirmed") == 1
    assert data["by_status"].get("completed") == 1
