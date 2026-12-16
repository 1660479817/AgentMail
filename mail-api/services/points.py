"""Account points ledger (earn on first daily send).

Plan upgrades via points are retired — multi-tier plans are gone. Points may
still accumulate for future use; they are not redeemable right now.
"""

from __future__ import annotations

from typing import Any

from db import Store
from services.inbox_quota import org_quota_bucket
from timeutil import quota_day, utc_now

POINTS_DAY_KIND = "points_day"


def points_public(store: Store, user_id: str) -> dict[str, Any]:
    with store.conn() as c:
        row = c.execute(
            "SELECT points FROM users WHERE user_id=?", (user_id,)
        ).fetchone()
    points = int(row["points"] or 0) if row else 0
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
        # Upgrade path removed; kept empty for older clients.
        "upgrade_costs": {},
        "next_upgrade": None,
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
