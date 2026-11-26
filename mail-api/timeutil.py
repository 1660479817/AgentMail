from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

# Daily send / new-recipient / points buckets reset at Beijing midnight.
QUOTA_TZ = ZoneInfo("Asia/Shanghai")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_day() -> str:
    """UTC calendar day (legacy). Prefer quota_day() for send/points counters."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def quota_day(when: Optional[datetime] = None) -> str:
    """Asia/Shanghai calendar day — daily quotas reset at Beijing 00:00."""
    if when is None:
        return datetime.now(QUOTA_TZ).strftime("%Y-%m-%d")
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(QUOTA_TZ).strftime("%Y-%m-%d")


def utc_after(*, hours: int = 0, minutes: int = 0) -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        + timedelta(hours=hours, minutes=minutes)
    ).isoformat().replace("+00:00", "Z")


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def new_id(prefix: str) -> str:
    import secrets

    return f"{prefix}_{secrets.token_hex(8)}"
