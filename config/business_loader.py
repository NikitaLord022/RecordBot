from dataclasses import dataclass, replace
from pathlib import Path

import yaml


@dataclass(frozen=True)
class BusinessInfo:
    name: str
    phone: str
    address: str
    website: str | None
    route_url: str | None
    lat: float | None
    lon: float | None
    portfolio_url: str | None = None  # альбом/Instagram с примерами работ
    reviews_url: str | None = None  # страница отзывов (2ГИС/Яндекс/канал)


@dataclass(frozen=True)
class WorkingDay:
    start: str  # "HH:MM"
    end: str  # "HH:MM"


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    duration_min: int
    price: float | None


@dataclass(frozen=True)
class Doctor:
    id: str
    name: str
    specialty: str
    services: tuple[str, ...]  # пустой кортеж = врач оказывает все услуги


@dataclass(frozen=True)
class PrebookedSlot:
    doctor_id: str
    days_offset: int
    time: str
    duration_min: int


@dataclass(frozen=True)
class BusinessConfig:
    info: BusinessInfo
    working_hours: dict[int, WorkingDay | None]  # 0=Mon..6=Sun
    services: tuple[Service, ...]
    doctors: tuple[Doctor, ...]
    prebooked_slots: tuple[PrebookedSlot, ...]

    def get_service(self, service_id: str) -> Service | None:
        for s in self.services:
            if s.id == service_id:
                return s
        return None

    def get_doctor(self, doctor_id: str) -> Doctor | None:
        for d in self.doctors:
            if d.id == doctor_id:
                return d
        return None

    def doctors_for_service(self, service_id: str) -> tuple[Doctor, ...]:
        result = []
        for d in self.doctors:
            if not d.services or service_id in d.services:
                result.append(d)
        return tuple(result)


def load_business_config(path: Path) -> BusinessConfig:
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    info_raw = raw["info"]
    coords = info_raw.get("coordinates") or {}
    info = BusinessInfo(
        name=info_raw["name"],
        phone=info_raw["phone"],
        address=info_raw["address"],
        website=info_raw.get("website"),
        route_url=info_raw.get("route_url"),
        lat=coords.get("lat"),
        lon=coords.get("lon"),
        portfolio_url=info_raw.get("portfolio_url"),
        reviews_url=info_raw.get("reviews_url"),
    )

    wh_raw = raw.get("working_hours") or {}
    working_hours: dict[int, WorkingDay | None] = {}
    for day in range(7):
        v = wh_raw.get(day)
        if v is None:
            working_hours[day] = None
        else:
            working_hours[day] = WorkingDay(start=str(v["start"]), end=str(v["end"]))

    services = tuple(
        Service(
            id=str(s["id"]),
            name=s["name"],
            duration_min=int(s["duration_min"]),
            price=s.get("price"),
        )
        for s in raw.get("services", [])
    )

    doctors = tuple(
        Doctor(
            id=str(d["id"]),
            name=d["name"],
            specialty=d.get("specialty", ""),
            services=tuple(str(x) for x in (d.get("services") or ())),
        )
        for d in raw.get("doctors", [])
    )

    prebooked = tuple(
        PrebookedSlot(
            doctor_id=str(p["doctor_id"]),
            days_offset=int(p["days_offset"]),
            time=str(p["time"]),
            duration_min=int(p["duration_min"]),
        )
        for p in raw.get("prebooked_slots", [])
    )

    return BusinessConfig(
        info=info,
        working_hours=working_hours,
        services=services,
        doctors=doctors,
        prebooked_slots=prebooked,
    )


def apply_service_overrides(business: BusinessConfig, overrides: dict[str, dict]) -> BusinessConfig:
    """Возвращает копию конфига с применёнными правками услуг из админки.

    overrides: {service_id: {"name", "price", "duration_min"}} (любое поле None —
    берётся из YAML).
    """
    if not overrides:
        return business
    new_services = []
    for s in business.services:
        ov = overrides.get(s.id)
        if not ov:
            new_services.append(s)
            continue
        new_services.append(
            replace(
                s,
                name=ov["name"] if ov.get("name") else s.name,
                price=ov["price"] if ov.get("price") is not None else s.price,
                duration_min=ov["duration_min"] if ov.get("duration_min") else s.duration_min,
            )
        )
    return replace(business, services=tuple(new_services))


# Поля BusinessInfo, которые админ может редактировать. Для url-полей пустая строка
# означает «очистить» → None (кнопка-ссылка скрывается).
_EDITABLE_INFO_FIELDS = {"phone", "address", "route_url", "portfolio_url", "reviews_url", "website"}
_URL_INFO_FIELDS = {"route_url", "portfolio_url", "reviews_url", "website"}


def apply_info_overrides(
    business: BusinessConfig, info_overrides: dict[str, str]
) -> BusinessConfig:
    """Накладывает правки контактов студии (телефон/адрес/ссылки) на BusinessInfo."""
    if not info_overrides:
        return business
    changes = {}
    for field, value in info_overrides.items():
        if field not in _EDITABLE_INFO_FIELDS:
            continue
        if field in _URL_INFO_FIELDS and not value:
            changes[field] = None  # пустая ссылка → кнопка скрыта
        else:
            changes[field] = value
    if not changes:
        return business
    return replace(business, info=replace(business.info, **changes))


def build_services(
    business: BusinessConfig,
    custom_services: list[dict],
    deleted_ids: set[str],
) -> BusinessConfig:
    """Эффективный список услуг: из business.yaml убираем скрытые админом и
    добавляем созданные админом. Правки цен/названий накладываются отдельно
    (apply_service_overrides) уже поверх результата."""
    services = [s for s in business.services if s.id not in deleted_ids]
    for c in custom_services:
        services.append(
            Service(
                id=c["id"],
                name=c["name"],
                duration_min=int(c["duration_min"]),
                price=c.get("price"),
            )
        )
    return replace(business, services=tuple(services))


def apply_working_hours(
    business: BusinessConfig, wh_overrides: dict[int, dict | None]
) -> BusinessConfig:
    """Накладывает правки режима работы из админки (значение None = выходной)."""
    if not wh_overrides:
        return business
    hours = dict(business.working_hours)
    for wd, val in wh_overrides.items():
        if val is None:
            hours[wd] = None
        else:
            hours[wd] = WorkingDay(start=val["start"], end=val["end"])
    return replace(business, working_hours=hours)
