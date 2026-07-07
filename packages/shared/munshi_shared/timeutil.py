"""Store UTC, render Asia/Karachi (PLAN §3)."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

KARACHI = ZoneInfo("Asia/Karachi")


def utcnow() -> datetime:
    return datetime.now(UTC)


def to_karachi(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(KARACHI)


def fmt_local(dt: datetime, lang: str = "en") -> str:
    """Human date-time in Asia/Karachi: 'Tue 8 Jul, 3:00 pm'."""
    local = to_karachi(dt)
    s = local.strftime("%a %-d %b, %-I:%M %p").replace("AM", "am").replace("PM", "pm")
    return s


def fmt_local_time(dt: datetime) -> str:
    local = to_karachi(dt)
    return local.strftime("%-I:%M %p").replace("AM", "am").replace("PM", "pm")
