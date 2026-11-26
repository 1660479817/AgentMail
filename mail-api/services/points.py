"""Account points: earn on first daily send; redeem for plan upgrades.

Rules (product):
- Start at 0
- First successful outbound send each Beijing (Asia/Shanghai) day → +1 point (account-level)
- free → pro costs 1; pro → business costs 7
"""

from __future__ import annotations

from typing import Any, Optional

from db import Store
from errors import raise_error
from services.inbox_quota import org_quota_bucket
from services.plans import VALID_PLANS, plan_limits
from timeutil import quota_day, utc_now

# One-step self-serve upgrades only.
UPGRADE_COSTS: dict[tuple[str, str], int] = {
    ("free", "pro"): 1,
    ("pro", "business"): 7,
}

POINTS_DAY_KIND = "points_day"


def upgrade_cost(from_plan: str, to_plan: str) -> Optional[int]:
    return UPGRADE_COSTS.get(
        ((from_plan or "free").lower(), (to_plan or "").lower())
    )


def next_upgrade(plan: str) -> Optional[dict[str, Any]]:
    key = (plan or "free").lower()
    for (frm, to), cost in UPGRADE_COSTS.items():
        if frm == key:
            return {"from": frm, "to": to, "cost": cost}
    return None


def points_public(store: Store, user_id: str) -> dict[str, Any]:
    with store.conn() as c:
        row = c.execute(
            "SELECT points, plan FROM users WHERE user_id=?", (user_id,)
        ).fetchone()
    points = int(row["points"] or 0) if row else 0
    plan = (row["plan"] if row else "free") or "free"
    nxt = next_upgrade(plan)
    day = quota_day()
    bucket = org_quota_bucket(user_id)
    with store.conn() as c:
        earned = c.execute(
            "SELECT sent FROM quota_state WHERE inbox_id=? AND kind=? AND key=?",
            (bucket, POINTS_DAY_KIND, day),
        ).fetchone()
    earned_today = bool(earned and int(earned["sent"] or 0) >= 1)
    return {
        "points": points,
        "earned_today": earned_today,
        "earn_rule": "Send one email to earn 1 point (once per Beijing day, Asia/Shanghai).",
        "upgrade_costs": {"pro": 1, "business": 7},
        "next_upgrade": nxt,
    }


def award_daily_send_point(store: Store, user_id: str) -> bool:
    """Award +1 on first successful send of the Beijing day. Returns True if awarded."""
    if not user_id:
        return False
    day = quota_day()
    bucket = org_quota_bucket(user_id)
    now = utc_now()
    with store.conn() as c:
        row = c.execute(
            "SELECT sent FROM quota_state WHERE inbox_id=? AND kind=? AND key=?",
            (bucket, POINTS_DAY_KIND, day),
        ).fetchone()
        if row and int(row["sent"] or 0) >= 1:
            return False
        if row:
            c.execute(
                "UPDATE quota_state SET sent=1 WHERE inbox_id=? AND kind=? AND key=?",
                (bucket, POINTS_DAY_KIND, day),
            )
        else:
            c.execute(
                "INSERT INTO quota_state(inbox_id,kind,key,sent,new_recipients)"
                " VALUES(?,?,?,1,0)",
                (bucket, POINTS_DAY_KIND, day),
            )
        c.execute(
            "UPDATE users SET points=COALESCE(points,0)+1, updated_at=? WHERE user_id=?",
            (now, user_id),
        )
    return True


def redeem_upgrade(store: Store, user_id: str, target_plan: str) -> dict[str, Any]:
    target = (target_plan or "").lower().strip()
    if target not in ("pro", "business"):
        raise_error(
            422,
            "validation_error",
            "target_plan must be pro or business",
            code="invalid_upgrade_target",
        )
    if target not in VALID_PLANS:
        raise_error(422, "validation_error", f"unknown plan: {target}", code="invalid_plan")

    now = utc_now()
    with store.conn() as c:
        user = c.execute(
            "SELECT points, plan FROM users WHERE user_id=?", (user_id,)
        ).fetchone()
        if not user:
            raise_error(404, "not_found", "organization not found", code="org_not_found")
        current = (user["plan"] or "free").lower()
        cost = upgrade_cost(current, target)
        if cost is None:
            raise_error(
                422,
                "validation_error",
                f"cannot upgrade from {current} to {target} via points"
                + (
                    "; already on this or a higher self-serve plan"
                    if current in ("business", "custom", target)
                    else "; upgrade one step at a time (free→pro→business)"
                ),
                code="upgrade_path_invalid",
                fix="Use the next step upgrade, or contact ops for custom plans",
            )
        points = int(user["points"] or 0)
        if points < cost:
            raise_error(
                403,
                "limit_exceeded",
                f"need {cost} points to upgrade to {target} (have {points})",
                code="insufficient_points",
                fix="Send email on more days to earn points (1/day)",
            )
        updated = c.execute(
            "UPDATE users SET points=points-?, plan=?, updated_at=?"
            " WHERE user_id=? AND plan=? AND points>=?",
            (cost, target, now, user_id, current, cost),
        )
        if updated.rowcount != 1:
            raise_error(
                409,
                "conflict",
                "plan or points changed; retry",
                code="upgrade_conflict",
            )
        lim = plan_limits(target)
        if c.execute(
            "SELECT 1 FROM user_settings WHERE user_id=?", (user_id,)
        ).fetchone():
            c.execute(
                "UPDATE user_settings SET message_retention_days=?, storage_quota_bytes=?,"
                " attachment_max_bytes=?, daily_send_limit=?, daily_new_recipients_limit=?,"
                " max_inboxes=?, updated_at=? WHERE user_id=?",
                (
                    lim["message_retention_days"],
                    lim["storage_quota_bytes"],
                    lim["attachment_max_bytes"],
                    lim["daily_send_limit"],
                    lim["daily_new_recipients_limit"],
                    lim["max_inboxes"],
                    now,
                    user_id,
                ),
            )
        else:
            c.execute(
                "INSERT INTO user_settings("
                "user_id,message_retention_days,storage_quota_bytes,attachment_max_bytes,"
                "daily_send_limit,daily_new_recipients_limit,max_inboxes,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (
                    user_id,
                    lim["message_retention_days"],
                    lim["storage_quota_bytes"],
                    lim["attachment_max_bytes"],
                    lim["daily_send_limit"],
                    lim["daily_new_recipients_limit"],
                    lim["max_inboxes"],
                    now,
                ),
            )
        new_points = c.execute(
            "SELECT points FROM users WHERE user_id=?", (user_id,)
        ).fetchone()["points"]

    return {
        "ok": True,
        "plan": target,
        "points": int(new_points or 0),
        "points_spent": cost,
        "settings": store.get_user_settings(user_id),
        "next_upgrade": next_upgrade(target),
        "message": f"Upgraded to {target}; spent {cost} points",
    }
