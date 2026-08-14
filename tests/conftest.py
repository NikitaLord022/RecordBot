"""Общие фикстуры тестов: временная БД, тестовый конфиг бизнеса, таймзона."""

from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio

from config.business_loader import (
    BusinessConfig,
    BusinessInfo,
    Doctor,
    Service,
    WorkingDay,
)
from models import db


def _make_business() -> BusinessConfig:
    info = BusinessInfo(
        name="Тест-студия",
        phone="+7 914 000-00-00",
        address="Тестовый адрес",
        website=None,
        route_url=None,
        lat=None,
        lon=None,
    )
    working_hours = {i: WorkingDay("10:00", "18:00") for i in range(7)}
    services = (
        Service("wash", "Мойка", 60, 1500.0),
        Service("insp", "Осмотр и расчёт", 30, 0.0),
    )
    doctors = (
        Doctor("box1", "Бокс 1", "", ()),
        Doctor("box2", "Бокс 2", "", ()),
    )
    return BusinessConfig(
        info=info,
        working_hours=working_hours,
        services=services,
        doctors=doctors,
        prebooked_slots=(),
    )


@pytest.fixture
def tz() -> ZoneInfo:
    return ZoneInfo("UTC")


@pytest.fixture
def business() -> BusinessConfig:
    return _make_business()


@pytest_asyncio.fixture
async def database(tmp_path):
    """Свежая SQLite-БД на каждый тест."""
    db.configure(tmp_path / "test.db")
    await db.init_schema()
    yield
    db._db_path = None
