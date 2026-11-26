"""User plan templates → materialize into user_settings."""

from __future__ import annotations

from typing import Any

# All plans share the same message retention (cleanup job enforces).
MESSAGE_RETENTION_DAYS = 7

PLAN_LIMITS: dict[str, dict[str, Any]] = {
    "free": {
        "max_inboxes": 1,
        "daily_send_limit": 50,
        "daily_new_recipients_limit": 50,
        "storage_quota_bytes": 1 * 1024 * 1024 * 1024,  # 1 GiB
        "attachment_max_bytes": 25 * 1024 * 1024,
        "message_retention_days": MESSAGE_RETENTION_DAYS,
    },
    "pro": {
        "max_inboxes": 3,
        "daily_send_limit": 100,
        "daily_new_recipients_limit": 100,
        "storage_quota_bytes": 5 * 1024 * 1024 * 1024,  # 5 GiB
        "attachment_max_bytes": 25 * 1024 * 1024,
        "message_retention_days": MESSAGE_RETENTION_DAYS,
    },
    "business": {
        "max_inboxes": 10,
        "daily_send_limit": 500,
        "daily_new_recipients_limit": 200,
        "storage_quota_bytes": 20 * 1024 * 1024 * 1024,  # 20 GiB
        "attachment_max_bytes": 25 * 1024 * 1024,
        "message_retention_days": MESSAGE_RETENTION_DAYS,
    },
}

DEFAULT_PLAN = "free"
VALID_PLANS = frozenset(PLAN_LIMITS) | {"custom"}


def plan_limits(plan: str) -> dict[str, Any]:
    key = (plan or DEFAULT_PLAN).lower()
    if key == "custom":
        return dict(PLAN_LIMITS[DEFAULT_PLAN])
    if key not in PLAN_LIMITS:
        raise KeyError(f"unknown plan: {plan}")
    return dict(PLAN_LIMITS[key])
