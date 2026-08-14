from config.business_loader import (
    apply_info_overrides,
    apply_service_overrides,
    apply_working_hours,
    build_services,
)


def test_apply_service_overrides(business):
    b = apply_service_overrides(
        business, {"wash": {"name": "Мойка+", "price": 2000.0, "duration_min": 90}}
    )
    s = b.get_service("wash")
    assert s.name == "Мойка+"
    assert s.price == 2000.0
    assert s.duration_min == 90
    # другие услуги не тронуты
    assert b.get_service("insp").name == "Осмотр и расчёт"


def test_service_override_partial_keeps_others(business):
    # меняем только цену — название и длительность из базы
    b = apply_service_overrides(business, {"wash": {"price": 999.0}})
    s = b.get_service("wash")
    assert s.price == 999.0
    assert s.name == "Мойка"
    assert s.duration_min == 60


def test_build_services_add_and_delete(business):
    b = build_services(
        business,
        [{"id": "c1", "name": "Керамика", "duration_min": 180, "price": 12000}],
        {"wash"},
    )
    ids = [s.id for s in b.services]
    assert "wash" not in ids  # удалена
    assert "c1" in ids  # добавлена
    assert "insp" in ids  # сохранена
    assert b.get_service("c1").duration_min == 180


def test_apply_info_overrides_and_clear_url(business):
    b = apply_info_overrides(business, {"phone": "+70000000000", "reviews_url": ""})
    assert b.info.phone == "+70000000000"
    assert b.info.reviews_url is None  # пустая ссылка → скрыта


def test_apply_working_hours(business):
    b = apply_working_hours(business, {1: None, 0: {"start": "09:00", "end": "21:00"}})
    assert b.working_hours[1] is None  # вторник выходной
    assert b.working_hours[0].start == "09:00"
    assert b.working_hours[0].end == "21:00"
    assert b.working_hours[2].start == "10:00"  # среда не тронута
