"""Account-level plan totals with per-inbox allocations for send + storage.

- user_settings.daily_send_limit / storage_quota_bytes = 主账号总额
- inboxes.daily_send_limit / storage_quota_bytes = 单个邮箱分配（总和 ≤ 总额）
- 单邮箱日发送硬顶：MAX_INBOX_DAILY_SEND（与主账号池叠加约束；0 = 无限，绕过硬顶）
- 新建默认：50 封/天、1 GiB（不超过剩余额度；vip 账号新建为 0/0 无限）
- 每日新收件人：主账号级（联系人本来就是账号级）
- 哨兵：daily_send_limit<=0 / storage_quota_bytes<=0 → 无限；max_inboxes<0 → 无限邮箱数
"""

from __future__ import annotations

from typing import Any, Optional

from db import Store
from errors import raise_error

DEFAULT_INBOX_DAILY_SEND = 50
MAX_INBOX_DAILY_SEND = 500  # hard cap per mailbox (industry-style); 0 bypasses
DEFAULT_INBOX_STORAGE_BYTES = 1 * 1024 * 1024 * 1024  # 1 GiB (capped by remaining slots)


def org_quota_bucket(user_id: str) -> str:
    return f"__user__:{user_id}"


def is_unlimited(value: int | None) -> bool:
    """Send / storage: None treated as unknown (not unlimited); <=0 means unlimited."""
    return value is not None and int(value) <= 0


def account_limits(store: Store, user_id: str) -> dict[str, int]:
    s = store.get_user_settings(user_id)
    # 0 means unlimited for send / storage / new-recipients — do not coalesce with `or`.
    raw_send = s.get("daily_send_limit")
    raw_storage = s.get("storage_quota_bytes")
    raw_new = s.get("daily_new_recipients_limit")
    return {
        "daily_send_limit": (
            DEFAULT_INBOX_DAILY_SEND if raw_send is None else int(raw_send)
        ),
        "daily_new_recipients_limit": 0 if raw_new is None else int(raw_new),
        "storage_quota_bytes": (
            DEFAULT_INBOX_STORAGE_BYTES if raw_storage is None else int(raw_storage)
        ),
    }


def _row_send(row: Any) -> int:
    if row is None:
        return 0
    keys = row.keys() if hasattr(row, "keys") else []
    if "daily_send_limit" in keys and row["daily_send_limit"] is not None:
        # Keep 0 as unlimited sentinel; do not clamp away.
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
        # Unlimited mailbox rows (0) do not consume finite account pool.
        s = _row_send(r)
        st = _row_storage(r)
        if s > 0:
            send += s
        if st > 0:
            storage += st
    return {"daily_send_limit": send, "storage_quota_bytes": storage}


def remaining_budget(
    store: Store, user_id: str, *, exclude_inbox_id: Optional[str] = None
) -> dict[str, Any]:
    acct = account_limits(store, user_id)
    used = allocated_sums(store, user_id, exclude_inbox_id=exclude_inbox_id)
    # Unlimited account pool → remaining also reported as 0 (sentinel).
    if is_unlimited(acct["daily_send_limit"]):
        rem_send = 0
    else:
        rem_send = max(0, acct["daily_send_limit"] - used["daily_send_limit"])
    if is_unlimited(acct["storage_quota_bytes"]):
        rem_storage = 0
    else:
        rem_storage = max(0, acct["storage_quota_bytes"] - used["storage_quota_bytes"])
    return {
        "daily_send_limit": rem_send,
        "storage_quota_bytes": rem_storage,
        "send_unlimited": is_unlimited(acct["daily_send_limit"]),
        "storage_unlimited": is_unlimited(acct["storage_quota_bytes"]),
    }


def default_allocation(store: Store, user_id: str) -> dict[str, int]:
    """Pick a default per-inbox share that leaves room for remaining mailbox slots.

    Accounts have 1 GiB total and max_inboxes=2; allocating a full 1 GiB to the
    first mailbox made the second impossible without a manual Adjust. Split the
    remaining budget across slots still available.

    Vip / unlimited accounts allocate 0/0 (unlimited) to new mailboxes.
    """
    rem = remaining_budget(store, user_id)
    if rem.get("send_unlimited") and rem.get("storage_unlimited"):
        return {"daily_send_limit": 0, "storage_quota_bytes": 0}

    settings = store.get_user_settings(user_id)
    raw_max = settings.get("max_inboxes")
    max_inboxes = int(raw_max) if raw_max is not None else 2
    with store.conn() as c:
        used = int(
            c.execute(
                "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?", (user_id,)
            ).fetchone()["n"]
        )
    slots_left = 1 if max_inboxes < 0 else max(1, max_inboxes - used)

    if rem.get("send_unlimited"):
        send = 0
    else:
        send = min(DEFAULT_INBOX_DAILY_SEND, rem["daily_send_limit"] // slots_left)
        if send <= 0 and rem["daily_send_limit"] > 0:
            send = rem["daily_send_limit"]
        if send <= 0:
            raise_error(
                403,
                "limit_exceeded",
                "account daily send budget fully allocated to existing mailboxes",
                code="inbox_send_budget_exhausted",
                fix="Lower another mailbox's daily_send_limit",
            )

    if rem.get("storage_unlimited"):
        storage = 0
    else:
        storage = min(
            DEFAULT_INBOX_STORAGE_BYTES,
            rem["storage_quota_bytes"] // slots_left,
        )
        if storage <= 0 and rem["storage_quota_bytes"] > 0:
            storage = rem["storage_quota_bytes"]
        if storage <= 0:
            raise_error(
                403,
                "limit_exceeded",
                "account storage budget fully allocated to existing mailboxes",
                code="inbox_storage_budget_exhausted",
                fix="Lower another mailbox's storage_quota_bytes",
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
    # Finite accounts cannot opt into the unlimited (0) sentinel per mailbox.
    if daily_send_limit <= 0 and not is_unlimited(acct["daily_send_limit"]):
        raise_error(
            422,
            "validation_error",
            "daily_send_limit must be >= 1 for finite plans (0 means unlimited)",
            code="quota_zero_not_allowed",
            fix="Set a positive daily_send_limit, or upgrade to an unlimited plan",
        )
    if storage_quota_bytes <= 0 and not is_unlimited(acct["storage_quota_bytes"]):
        raise_error(
            422,
            "validation_error",
            "storage_quota_bytes must be > 0 for finite plans (0 means unlimited)",
            code="quota_zero_not_allowed",
            fix="Set a positive storage_quota_bytes, or upgrade to an unlimited plan",
        )
    # 0 = unlimited mailbox allocation (vip); otherwise hard-cap finite values.
    if daily_send_limit > 0 and daily_send_limit > MAX_INBOX_DAILY_SEND:
        raise_error(
            422,
            "validation_error",
            f"mailbox daily_send_limit cannot exceed {MAX_INBOX_DAILY_SEND} "
            f"(got {daily_send_limit})",
            code="inbox_send_over_mailbox_cap",
            fix=f"Set daily_send_limit to at most {MAX_INBOX_DAILY_SEND} (or 0 for unlimited)",
        )
    used = allocated_sums(store, user_id, exclude_inbox_id=exclude_inbox_id)
    if daily_send_limit > 0 and not is_unlimited(acct["daily_send_limit"]):
        if used["daily_send_limit"] + daily_send_limit > acct["daily_send_limit"]:
            raise_error(
                422,
                "validation_error",
                f"mailbox daily_send_limit exceeds account budget "
                f"({used['daily_send_limit'] + daily_send_limit}/{acct['daily_send_limit']})",
                code="inbox_send_over_budget",
                fix="Reduce this or other mailboxes' daily_send_limit",
            )
    if storage_quota_bytes > 0 and not is_unlimited(acct["storage_quota_bytes"]):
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
    """Return per-inbox daily send cap. 0 = unlimited (skip enforcement)."""
    keys = row.keys() if hasattr(row, "keys") else []
    if "daily_send_limit" in keys and row["daily_send_limit"] is not None:
        v = int(row["daily_send_limit"])
        if v <= 0:
            return 0
        return min(MAX_INBOX_DAILY_SEND, max(0, v))
    if store is not None and user_id:
        acct = account_limits(store, user_id)["daily_send_limit"]
        if is_unlimited(acct):
            return 0
        return min(MAX_INBOX_DAILY_SEND, acct)
    return DEFAULT_INBOX_DAILY_SEND


def inbox_storage_limit(row: Any, store: Store | None = None, user_id: str | None = None) -> int:
    """Return per-inbox storage cap. 0 = unlimited."""
    keys = row.keys() if hasattr(row, "keys") else []
    if "storage_quota_bytes" in keys and row["storage_quota_bytes"] is not None:
        return max(0, int(row["storage_quota_bytes"]))
    if store is not None and user_id:
        return account_limits(store, user_id)["storage_quota_bytes"]
    return DEFAULT_INBOX_STORAGE_BYTES
