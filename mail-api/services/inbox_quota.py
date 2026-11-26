"""Account-level plan totals with per-inbox allocations for send + storage.

- user_settings.daily_send_limit / storage_quota_bytes = 主账号总额
- inboxes.daily_send_limit / storage_quota_bytes = 单个邮箱分配（总和 ≤ 总额）
- 新建默认：50 封/天、1 GiB（不超过剩余额度）
- 每日新收件人：主账号级（联系人本来就是账号级）
"""

from __future__ import annotations

from typing import Any, Optional

from db import Store
from errors import raise_error

DEFAULT_INBOX_DAILY_SEND = 50
DEFAULT_INBOX_STORAGE_BYTES = 1 * 1024 * 1024 * 1024  # 1 GiB


def org_quota_bucket(user_id: str) -> str:
    return f"__user__:{user_id}"


def account_limits(store: Store, user_id: str) -> dict[str, int]:
    s = store.get_user_settings(user_id)
    return {
        "daily_send_limit": int(s.get("daily_send_limit") or DEFAULT_INBOX_DAILY_SEND),
        "daily_new_recipients_limit": int(
            s.get("daily_new_recipients_limit") or DEFAULT_INBOX_DAILY_SEND
        ),
        "storage_quota_bytes": int(
            s.get("storage_quota_bytes") or DEFAULT_INBOX_STORAGE_BYTES
        ),
    }


def _row_send(row: Any) -> int:
    if row is None:
        return 0
    keys = row.keys() if hasattr(row, "keys") else []
    if "daily_send_limit" in keys and row["daily_send_limit"] is not None:
        return max(0, int(row["daily_send_limit"]))
    return DEFAULT_INBOX_DAILY_SEND


def _row_storage(row: Any) -> int:
    if row is None:
        return 0
    keys = row.keys() if hasattr(row, "keys") else []
    if "storage_quota_bytes" in keys and row["storage_quota_bytes"] is not None:
        return max(0, int(row["storage_quota_bytes"]))
    return DEFAULT_INBOX_STORAGE_BYTES


def allocated_sums(
    store: Store, user_id: str, *, exclude_inbox_id: Optional[str] = None
) -> dict[str, int]:
    with store.conn() as c:
        rows = c.execute(
            "SELECT inbox_id, daily_send_limit, storage_quota_bytes FROM inboxes WHERE user_id=?",
            (user_id,),
        ).fetchall()
    send = 0
    storage = 0
    for r in rows:
        if exclude_inbox_id and str(r["inbox_id"]).lower() == str(exclude_inbox_id).lower():
            continue
        send += _row_send(r)
        storage += _row_storage(r)
    return {"daily_send_limit": send, "storage_quota_bytes": storage}


def remaining_budget(store: Store, user_id: str, *, exclude_inbox_id: Optional[str] = None) -> dict[str, int]:
    acct = account_limits(store, user_id)
    used = allocated_sums(store, user_id, exclude_inbox_id=exclude_inbox_id)
    return {
        "daily_send_limit": max(0, acct["daily_send_limit"] - used["daily_send_limit"]),
        "storage_quota_bytes": max(
            0, acct["storage_quota_bytes"] - used["storage_quota_bytes"]
        ),
    }


def default_allocation(store: Store, user_id: str) -> dict[str, int]:
    rem = remaining_budget(store, user_id)
    send = min(DEFAULT_INBOX_DAILY_SEND, rem["daily_send_limit"])
    storage = min(DEFAULT_INBOX_STORAGE_BYTES, rem["storage_quota_bytes"])
    if send <= 0:
        raise_error(
            403,
            "limit_exceeded",
            "account daily send budget fully allocated to existing mailboxes",
            code="inbox_send_budget_exhausted",
            fix="Lower another mailbox's daily_send_limit, or upgrade the plan",
        )
    if storage <= 0:
        raise_error(
            403,
            "limit_exceeded",
            "account storage budget fully allocated to existing mailboxes",
            code="inbox_storage_budget_exhausted",
            fix="Lower another mailbox's storage_quota_bytes, or upgrade the plan",
        )
    return {"daily_send_limit": send, "storage_quota_bytes": storage}


def assert_allocation_fits(
    store: Store,
    user_id: str,
    *,
    daily_send_limit: int,
    storage_quota_bytes: int,
    exclude_inbox_id: Optional[str] = None,
) -> None:
    if daily_send_limit < 0 or storage_quota_bytes < 0:
        raise_error(
            422,
            "validation_error",
            "daily_send_limit and storage_quota_bytes must be >= 0",
            code="validation_error",
        )
    acct = account_limits(store, user_id)
    used = allocated_sums(store, user_id, exclude_inbox_id=exclude_inbox_id)
    if used["daily_send_limit"] + daily_send_limit > acct["daily_send_limit"]:
        raise_error(
            422,
            "validation_error",
            f"mailbox daily_send_limit exceeds account budget "
            f"({used['daily_send_limit'] + daily_send_limit}/{acct['daily_send_limit']})",
            code="inbox_send_over_budget",
            fix="Reduce this or other mailboxes' daily_send_limit",
        )
    if used["storage_quota_bytes"] + storage_quota_bytes > acct["storage_quota_bytes"]:
        raise_error(
            422,
            "validation_error",
            f"mailbox storage_quota_bytes exceeds account budget "
            f"({used['storage_quota_bytes'] + storage_quota_bytes}/{acct['storage_quota_bytes']})",
            code="inbox_storage_over_budget",
            fix="Reduce this or other mailboxes' storage_quota_bytes",
        )


def inbox_send_limit(row: Any, store: Store | None = None, user_id: str | None = None) -> int:
    keys = row.keys() if hasattr(row, "keys") else []
    if "daily_send_limit" in keys and row["daily_send_limit"] is not None:
        return max(0, int(row["daily_send_limit"]))
    if store is not None and user_id:
        return account_limits(store, user_id)["daily_send_limit"]
    return DEFAULT_INBOX_DAILY_SEND


def inbox_storage_limit(row: Any, store: Store | None = None, user_id: str | None = None) -> int:
    keys = row.keys() if hasattr(row, "keys") else []
    if "storage_quota_bytes" in keys and row["storage_quota_bytes"] is not None:
        return max(0, int(row["storage_quota_bytes"]))
    if store is not None and user_id:
        return account_limits(store, user_id)["storage_quota_bytes"]
    return DEFAULT_INBOX_STORAGE_BYTES
