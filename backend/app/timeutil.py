from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .config import get_settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def plant_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().plant_timezone)


def to_plant(value: datetime) -> datetime:
    return ensure_utc(value).astimezone(plant_tz())
