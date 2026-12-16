"""Account plan templates → materialize into user_settings.

Plans:
- default — registration default
- pro — higher limits (ops-assigned for now)
- vip — unlimited send/storage pool + unlimited mailbox count (ops-assigned)
- custom — label only; apply_plan does not overwrite quota numbers

Quota sentinels (also used on per-inbox rows for vip):
- max_inboxes < 0 → unlimited mailboxes
- daily_send_limit <= 0 → unlimited daily send
- storage_quota_bytes <= 0 → unlimited storage (retention cleanup skips size eviction)
- daily_new_recipients_limit <= 0 → feature off (unlimited)
"""

from __future__ import annotations

from typing import Any

# All plans share the same message retention (cleanup job enforces).
MESSAGE_RETENTION_DAYS = 7

PLAN_LIMITS: dict[str, dict[str, Any]] = {
    "default": {
        "max_inboxes": 2,
        "daily_send_limit": 300,
        # 0 = unlimited (daily new-recipient cap disabled)
        "daily_new_recipients_limit": 0,
        "storage_quota_bytes": 1 * 1024 * 1024 * 1024,  # 1 GiB
        "attachment_max_bytes": 25 * 1024 * 1024,
        "message_retention_days": MESSAGE_RETENTION_DAYS,
    },
    "pro": {
        "max_inboxes": 5,
        "daily_send_limit": 1500,
        "daily_new_recipients_limit": 0,
        "storage_quota_bytes": 10 * 1024 * 1024 * 1024,  # 10 GiB
        "attachment_max_bytes": 25 * 1024 * 1024,
        "message_retention_days": MESSAGE_RETENTION_DAYS,
    },
    "vip": {
        "max_inboxes": -1,  # unlimited
        "daily_send_limit": 0,  # unlimited
        "daily_new_recipients_limit": 0,
        "storage_quota_bytes": 0,  # unlimited
        "attachment_max_bytes": 25 * 1024 * 1024,
        "message_retention_days": MESSAGE_RETENTION_DAYS,
    },
}

DEFAULT_PLAN = "default"
VALID_PLANS = frozenset(PLAN_LIMITS) | {"custom"}

# Legacy labels accepted on ops PATCH / old DB rows.
_PLAN_ALIASES = {
    "free": DEFAULT_PLAN,
    "standard": DEFAULT_PLAN,
    "business": "pro",
}

# Back-compat: callers that still import ACCOUNT_LIMITS mean the default row.
ACCOUNT_LIMITS: dict[str, Any] = dict(PLAN_LIMITS[DEFAULT_PLAN])


def normalize_plan(plan: str | None) -> str:
    key = (plan or DEFAULT_PLAN).lower().strip()
    if key in _PLAN_ALIASES:
        return _PLAN_ALIASES[key]
    if key in VALID_PLANS:
        return key
    raise KeyError(f"unknown plan: {plan}")


def plan_limits(plan: str | None = None) -> dict[str, Any]:
    """Return quota template for a plan.

    custom (and unknown-after-normalize) falls back to default numbers — callers
    that must not overwrite settings should skip apply when plan == custom.
    """
    try:
        key = normalize_plan(plan)
    except KeyError:
        key = DEFAULT_PLAN
    if key == "custom":
        return dict(PLAN_LIMITS[DEFAULT_PLAN])
    return dict(PLAN_LIMITS[key])
