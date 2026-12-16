"""Owner console data helpers: overview, reclaim API key, etc."""

from __future__ import annotations

import logging
import secrets
from typing import Any, Optional

from auth import mint_token
from config import ENV, MAIL_DOMAIN, PUBLIC_BASE
from db import Store
from errors import raise_error
from services.at_rest import seal_str
from services.owner_auth import MAX_PER_DAY, MIN_INTERVAL_SEC
from timeutil import parse_utc, quota_day, utc_after, utc_now

log = logging.getLogger("owner_console")

CLAIM_TTL_HOURS = 24
# Reclaim emails share soft limits with login OTP table? Plan says reclaim also rate-limited.
# Use a separate lightweight check against owner_otp_rate to avoid mailbox flooding.
RECLAIM_MIN_INTERVAL_SEC = 60


def me_payload(store: Store, user_id: str, email: Optional[str]) -> dict[str, Any]:
    from services.owner_profile import effective_nickname, profile_fields
    from services.points import points_public

    settings = store.get_user_settings(user_id)
    with store.conn() as c:
        user = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        inbox_count = c.execute(
            "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?", (user_id,)
        ).fetchone()["n"]
        key_count = c.execute(
            "SELECT COUNT(*) AS n FROM api_keys WHERE user_id=? AND enabled=1", (user_id,)
        ).fetchone()["n"]
        wh_count = c.execute(
            "SELECT COUNT(*) AS n FROM webhooks WHERE user_id=? AND is_polling=0",
            (user_id,),
        ).fetchone()["n"]
    pts = points_public(store, user_id)
    mail = email or (user["email"] if user else None)
    profile = profile_fields(user, mail)
    nick = effective_nickname(user, mail)
    return {
        "organization_id": user_id,
        "email": mail,
        "display_name": nick or (user["display_name"] if user else None),
        "nickname": profile["nickname"],
        "phone": profile["phone"],
        "address": profile["address"],
        "company": profile["company"],
        "has_avatar": profile["has_avatar"],
        "avatar_url": profile["avatar_url"],
        "plan": (user["plan"] if user else None) or "default",
        "points": pts["points"],
        "points_meta": pts,
        "verified": bool(user["verified"]) if user else False,
        "inbox_count": inbox_count,
        "api_key_count": key_count,
        "webhook_count": wh_count,
        "max_inboxes": settings.get("max_inboxes"),
        "settings": {
            "message_retention_days": settings.get("message_retention_days"),
            "storage_quota_bytes": settings.get("storage_quota_bytes"),
            "attachment_max_bytes": settings.get("attachment_max_bytes"),
            "daily_send_limit": settings.get("daily_send_limit"),
            "daily_new_recipients_limit": settings.get("daily_new_recipients_limit"),
            "max_inboxes": settings.get("max_inboxes"),
        },
        "base_url": PUBLIC_BASE,
        "mail_domain": MAIL_DOMAIN,
    }


def overview(store: Store, user_id: str, email: Optional[str]) -> dict[str, Any]:
    from services.inbox_quota import allocated_sums, inbox_send_limit

    base = me_payload(store, user_id, email)
    day = quota_day()
    with store.conn() as c:
        inboxes = c.execute(
            "SELECT * FROM inboxes WHERE user_id=? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    inbox_cards = []
    for r in inboxes:
        sent, new_used = store.get_day_quota(r["inbox_id"])
        daily = inbox_send_limit(r, store, user_id)
        inbox_cards.append(
            {
                "inbox_id": r["inbox_id"],
                "email": r["email"],
                "display_name": r["display_name"],
                "status": r["status"] or "active",
                "created_at": r["created_at"],
                "daily_send_limit": daily,
                "storage_quota_bytes": r["storage_quota_bytes"]
                if "storage_quota_bytes" in r.keys()
                else None,
                "send_quota": {
                    "day": day,
                    "limit": daily,
                    "sent": sent,
                    "remaining": max(0, daily - sent),
                    "new_recipients_used": new_used,
                },
            }
        )
    base["inboxes"] = inbox_cards
    base["quota_allocation"] = {
        "account": base.get("settings") or {},
        "allocated": allocated_sums(store, user_id),
    }
    return base


def list_inboxes(store: Store, user_id: str) -> dict[str, Any]:
    from serializers import inbox_out
    from services.inbox_quota import allocated_sums, remaining_budget

    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM inboxes WHERE user_id=? ORDER BY created_at DESC", (user_id,)
        ).fetchall()
    items = []
    for r in rows:
        out = inbox_out(r)
        meta = out.get("metadata") or {}
        out["bio"] = meta.get("bio") or meta.get("intro") or ""
        items.append(out)
    return {
        "count": len(items),
        "inboxes": items,
        "quota_allocation": {
            "allocated": allocated_sums(store, user_id),
            "remaining": remaining_budget(store, user_id),
        },
    }


def update_inbox(
    store: Store,
    user_id: str,
    inbox_id: str,
    *,
    display_name: Optional[str] = None,
    bio: Optional[str] = None,
    daily_send_limit: Optional[int] = None,
    storage_quota_bytes: Optional[int] = None,
) -> dict[str, Any]:
    """Update nickname / bio / per-inbox quota allocation."""
    import json as _json

    from services.inbox_quota import assert_allocation_fits, inbox_send_limit, inbox_storage_limit

    inbox_id = (inbox_id or "").strip()
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE AND user_id=?",
            (inbox_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
        meta = {}
        try:
            meta = _json.loads(row["metadata_json"] or "{}") or {}
        except Exception:
            meta = {}
        new_display = row["display_name"]
        if display_name is not None:
            name = display_name.strip()
            if len(name) > 64:
                raise_error(
                    422,
                    "validation_error",
                    "display_name max 64 characters",
                    code="validation_error",
                )
            new_display = name or None
        if bio is not None:
            text = bio.strip()
            if len(text) > 50:
                raise_error(
                    422,
                    "validation_error",
                    "bio max 50 characters",
                    code="validation_error",
                )
            if text:
                meta["bio"] = text
            else:
                meta.pop("bio", None)
                meta.pop("intro", None)

        new_send = inbox_send_limit(row, store, user_id)
        new_storage = inbox_storage_limit(row, store, user_id)
        if daily_send_limit is not None:
            new_send = int(daily_send_limit)
        if storage_quota_bytes is not None:
            new_storage = int(storage_quota_bytes)
        # Finite-plan rejection of 0-sentinel is enforced inside assert_allocation_fits.
        if daily_send_limit is not None or storage_quota_bytes is not None:
            assert_allocation_fits(
                store,
                user_id,
                daily_send_limit=new_send,
                storage_quota_bytes=new_storage,
                exclude_inbox_id=row["inbox_id"],
            )

        now = utc_now()
        c.execute(
            "UPDATE inboxes SET display_name=?, metadata_json=?, daily_send_limit=?,"
            " storage_quota_bytes=?, updated_at=? WHERE inbox_id=?",
            (
                new_display,
                _json.dumps(meta),
                new_send,
                new_storage,
                now,
                row["inbox_id"],
            ),
        )
    return get_inbox(store, user_id, row["inbox_id"])


def create_inbox(
    store: Store,
    user_id: str,
    human_email: str,
    *,
    username: str,
    display_name: Optional[str] = None,
    bio: Optional[str] = None,
) -> dict[str, Any]:
    """Create a new Agent mailbox for the logged-in owner (emails claim link)."""
    from services.agent_provision import provision_inbox

    human_email = (human_email or "").strip().lower()
    if not human_email:
        raise_error(400, "validation_error", "owner email missing", code="validation_error")
    # Ensure the org belongs to this session (human_email → org match via links/users).
    with store.conn() as c:
        user = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    if not user:
        raise_error(404, "not_found", "organization not found", code="not_found")
    result = provision_inbox(
        store,
        human_email=human_email,
        username=username,
        display_name=display_name,
    )
    # provision_inbox may create under a different org if human_email maps elsewhere —
    # verify ownership.
    inbox_id = result.get("inbox_id")
    if inbox_id:
        with store.conn() as c:
            row = c.execute(
                "SELECT user_id FROM inboxes WHERE inbox_id=? COLLATE NOCASE", (inbox_id,)
            ).fetchone()
        if row and row["user_id"] != user_id:
            raise_error(
                403,
                "forbidden",
                "mailbox created under a different organization",
                code="org_mismatch",
            )
        if bio:
            try:
                update_inbox(store, user_id, inbox_id, bio=bio)
            except Exception:
                pass
    return {
        **result,
        "message": result.get("message")
        or "邮箱已创建，领取链接已发到你的主人邮箱。",
    }


def delete_inbox(
    store: Store,
    user_id: str,
    inbox_id: str,
    *,
    confirm_token: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Two-step permanent delete (same semantics as DELETE /v0/inboxes)."""
    from datetime import datetime, timedelta, timezone

    inbox_id = (inbox_id or "").strip()
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE AND user_id=?",
            (inbox_id, user_id),
        ).fetchone()
    if not row:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")

    if not confirm_token:
        token = secrets.token_urlsafe(24)
        now = utc_now()
        try:
            exp = (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        except Exception:
            exp = now
        with store.conn() as c:
            c.execute(
                "DELETE FROM pending_deletes WHERE inbox_id=? AND user_id=?",
                (row["inbox_id"], user_id),
            )
            c.execute(
                "INSERT INTO pending_deletes(token,inbox_id,user_id,expires_at,created_at)"
                " VALUES(?,?,?,?,?)",
                (token, row["inbox_id"], user_id, exp, now),
            )
        return {
            "inbox_id": row["inbox_id"],
            "email": row["email"],
            "confirm_token": token,
            "expires_at": exp,
            "warning": "确认后将永久注销该地址，无法再次创建同名邮箱。",
        }

    now = utc_now()
    with store.conn() as c:
        pend = c.execute(
            "SELECT * FROM pending_deletes WHERE token=? AND inbox_id=? COLLATE NOCASE"
            " AND user_id=?",
            (confirm_token, row["inbox_id"], user_id),
        ).fetchone()
        if not pend:
            raise_error(
                400,
                "validation_error",
                "invalid or expired confirm_token",
                code="confirm_token_invalid",
            )
        if pend["expires_at"] and str(pend["expires_at"]) < now:
            c.execute("DELETE FROM pending_deletes WHERE token=?", (confirm_token,))
            raise_error(
                400,
                "validation_error",
                "confirm_token expired",
                code="confirm_token_expired",
            )
        c.execute(
            "INSERT OR REPLACE INTO retired_addresses(address,retired_at,reason) VALUES(?,?,?)",
            (row["email"], now, "deleted"),
        )
        c.execute(
            "DELETE FROM user_links WHERE link_type='inbox' AND target_id=? COLLATE NOCASE",
            (row["inbox_id"],),
        )
        c.execute("DELETE FROM inboxes WHERE inbox_id=?", (row["inbox_id"],))
        c.execute("DELETE FROM pending_deletes WHERE token=?", (confirm_token,))
        c.execute("DELETE FROM pending_deletes WHERE inbox_id=?", (row["inbox_id"],))
    try:
        from services.mailu_client import deprovision_mailbox

        deprovision_mailbox(row["email"])
    except Exception:
        pass
    return None


def get_inbox(store: Store, user_id: str, inbox_id: str) -> dict[str, Any]:
    from serializers import inbox_out

    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE AND user_id=?",
            (inbox_id, user_id),
        ).fetchone()
    if not row:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    from services.inbox_quota import (
        account_limits,
        allocated_sums,
        inbox_send_limit,
        inbox_storage_limit,
        remaining_budget,
    )

    out = inbox_out(row)
    settings = store.get_user_settings(user_id)
    day = quota_day()
    sent, new_used = store.get_day_quota(row["inbox_id"])
    daily = inbox_send_limit(row, store, user_id)
    acct = account_limits(store, user_id)
    new_lim = acct["daily_new_recipients_limit"]
    out["daily_send_limit"] = daily
    out["storage_quota_bytes"] = inbox_storage_limit(row, store, user_id)
    out["send_quota"] = {
        "day": day,
        "limit": daily,
        "sent": sent,
        # daily <= 0 → unlimited (vip); remaining is null
        "remaining": None if daily <= 0 else max(0, daily - sent),
        "unlimited": daily <= 0,
        "new_recipients_limit": new_lim,
        "new_recipients_used": new_used,
        "new_recipients_remaining": (
            None if new_lim <= 0 else max(0, new_lim - new_used)
        ),
    }
    out["quota_allocation"] = {
        "account": acct,
        "allocated": allocated_sums(store, user_id),
        "remaining": remaining_budget(store, user_id),
    }
    out["imap"] = {
        "host": MAIL_DOMAIN,
        "port": 993,
        "username": row["email"],
        "password_hint": "Use the Agent API key as the IMAP/SMTP password",
    }
    out["smtp"] = {
        "host": MAIL_DOMAIN,
        "ports": [465, 587],
        "username": row["email"],
        "password_hint": "Use the Agent API key as the IMAP/SMTP password",
    }
    # Storage used ≈ sum of retained message sizes for this inbox.
    from services.retention import retention_cutoff_for_user, within_retention

    cutoff = retention_cutoff_for_user(store, user_id)
    used = 0
    with store.conn() as c:
        for r in c.execute(
            "SELECT size, timestamp FROM messages WHERE inbox_id=? COLLATE NOCASE",
            (row["inbox_id"],),
        ).fetchall():
            if within_retention(r["timestamp"], cutoff):
                used += int(r["size"] or 0)
    out["storage"] = {
        "used_bytes": used,
        "quota_bytes": inbox_storage_limit(row, store, user_id),
        "account_quota_bytes": int(settings.get("storage_quota_bytes") or 0),
    }
    # Prefer inbox-scoped enabled key; else infer from mailbox password (Mailu login = API key).
    with store.conn() as c:
        key = c.execute(
            "SELECT api_key_id,prefix,enabled FROM api_keys"
            " WHERE user_id=? AND inbox_id=? COLLATE NOCASE AND enabled=1"
            " ORDER BY created_at DESC LIMIT 1",
            (user_id, row["inbox_id"]),
        ).fetchone()
    pwd = row["password"] if "password" in row.keys() else None
    if key:
        out["api_key"] = {
            "api_key_id": key["api_key_id"],
            "prefix": key["prefix"],
            "enabled": bool(key["enabled"]),
            "configured": True,
        }
    elif pwd:
        out["api_key"] = {
            "api_key_id": None,
            "prefix": str(pwd)[:10],
            "enabled": True,
            "configured": True,
        }
    else:
        out["api_key"] = None
    # Bio / intro for manage UI
    meta = {}
    try:
        import json as _json

        meta = _json.loads(row["metadata_json"] or "{}") or {}
    except Exception:
        meta = {}
    out["bio"] = meta.get("bio") or meta.get("intro") or ""
    return out


def list_messages(
    store: Store,
    user_id: str,
    inbox_id: str,
    *,
    direction: str = "inbound",
    limit: int = 20,
    offset: int = 0,
    q: Optional[str] = None,
) -> dict[str, Any]:
    from serializers import message_out
    from services.retention import retention_cutoff_for_user, within_retention

    direction = (direction or "inbound").lower()
    if direction not in ("inbound", "outbound"):
        raise_error(422, "validation_error", "direction must be inbound|outbound", code="validation_error")
    limit = max(1, min(int(limit or 20), 50))
    offset = max(0, int(offset or 0))
    needle = (q or "").strip().lower()

    with store.conn() as c:
        inbox = c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE AND user_id=?",
            (inbox_id, user_id),
        ).fetchone()
        if not inbox:
            raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
        # Pull a window large enough to filter by label + retention, then page in memory.
        rows = c.execute(
            "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE"
            " ORDER BY timestamp DESC LIMIT 500",
            (inbox["inbox_id"],),
        ).fetchall()
    cutoff = retention_cutoff_for_user(store, user_id)
    filtered = []
    for r in rows:
        if not within_retention(r["timestamp"], cutoff):
            continue
        out = message_out(r, include_body=False)
        labels = [str(x).lower() for x in (out.get("labels") or [])]
        is_sent = "sent" in labels
        if direction == "outbound" and not is_sent:
            continue
        if direction == "inbound" and is_sent:
            continue
        if needle:
            hay = " ".join(
                [
                    str(out.get("subject") or ""),
                    str(out.get("from_") or out.get("from") or ""),
                    " ".join(str(x) for x in (out.get("to") or [])),
                    str(out.get("preview") or out.get("text_preview") or ""),
                ]
            ).lower()
            if needle not in hay:
                continue
        out["direction"] = "outbound" if is_sent else "inbound"
        filtered.append(out)
    page = filtered[offset : offset + limit]
    return {
        "count": len(page),
        "total": len(filtered),
        "limit": limit,
        "offset": offset,
        "direction": direction,
        "q": q or None,
        "messages": page,
        "has_more": offset + limit < len(filtered),
    }


def get_inbox_api_key(store: Store, user_id: str, inbox_id: str) -> dict[str, Any]:
    """Reveal the current inbox API key (stored as mailbox password) for copy/connect."""
    with store.conn() as c:
        inbox = c.execute(
            "SELECT inbox_id, email, password FROM inboxes"
            " WHERE inbox_id=? COLLATE NOCASE AND user_id=?",
            (inbox_id, user_id),
        ).fetchone()
        if not inbox:
            raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
        key_row = c.execute(
            "SELECT api_key_id, prefix, enabled FROM api_keys"
            " WHERE user_id=? AND inbox_id=? COLLATE NOCASE AND enabled=1"
            " ORDER BY created_at DESC LIMIT 1",
            (user_id, inbox["inbox_id"]),
        ).fetchone()
    secret = store.get_inbox_secret(inbox["inbox_id"]) or (
        inbox["password"] if "password" in inbox.keys() else None
    )
    if not secret:
        raise_error(
            404,
            "not_found",
            "api key not available; reclaim to mint a new one",
            code="api_key_not_found",
        )
    return {
        "inbox_id": inbox["inbox_id"],
        "email": inbox["email"],
        "api_key": secret,
        "api_key_id": key_row["api_key_id"] if key_row else None,
        "prefix": (key_row["prefix"] if key_row else str(secret)[:10]),
        "enabled": bool(key_row["enabled"]) if key_row else True,
    }


def list_api_keys(store: Store, user_id: str) -> dict[str, Any]:
    with store.conn() as c:
        rows = c.execute(
            "SELECT api_key_id,name,prefix,workspace_id,inbox_id,enabled,created_at,expires_at"
            " FROM api_keys WHERE user_id=? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    keys = []
    for r in rows:
        keys.append(
            {
                "api_key_id": r["api_key_id"],
                "name": r["name"],
                "prefix": r["prefix"],
                "pod_id": r["workspace_id"],
                "inbox_id": r["inbox_id"],
                "enabled": bool(r["enabled"]),
                "created_at": r["created_at"],
                "expires_at": r["expires_at"],
            }
        )
    return {"count": len(keys), "api_keys": keys}


def delete_api_key(store: Store, user_id: str, api_key_id: str) -> None:
    with store.conn() as c:
        row = c.execute(
            "SELECT api_key_id FROM api_keys WHERE api_key_id=? AND user_id=?",
            (api_key_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "api key not found", code="api_key_not_found")
        c.execute(
            "UPDATE api_keys SET enabled=0 WHERE api_key_id=? AND user_id=?",
            (api_key_id, user_id),
        )


def _reclaim_rate(store: Store, email: str) -> None:
    """Reuse owner_otp_rate so login + reclaim share the same mailbox flood budget."""
    now = utc_now()
    day = now[:10]
    with store.conn() as c:
        row = c.execute(
            "SELECT last_at, day, day_count FROM owner_otp_rate WHERE human_email=? COLLATE NOCASE",
            (email,),
        ).fetchone()
        if row:
            last = parse_utc(row["last_at"])
            now_dt = parse_utc(now)
            if last and now_dt:
                wait = RECLAIM_MIN_INTERVAL_SEC - int((now_dt - last).total_seconds())
                if wait > 0:
                    raise_error(
                        429,
                        "rate_limited",
                        f"wait {wait}s before another credential email",
                        code="owner_otp_rate_limited",
                        extra={"retry_after_seconds": wait},
                    )
            day_count = int(row["day_count"] or 0)
            if row["day"] == day and day_count >= MAX_PER_DAY:
                raise_error(
                    429,
                    "rate_limited",
                    f"max {MAX_PER_DAY} owner credential emails per day",
                    code="owner_otp_daily_limit",
                )
            new_count = day_count + 1 if row["day"] == day else 1
            c.execute(
                "UPDATE owner_otp_rate SET last_at=?, day=?, day_count=? WHERE human_email=? COLLATE NOCASE",
                (now, day, new_count, email),
            )
        else:
            c.execute(
                "INSERT INTO owner_otp_rate(human_email,last_at,day,day_count) VALUES(?,?,?,1)",
                (email, now, day),
            )


def reclaim_inbox(
    store: Store,
    *,
    user_id: str,
    email: str,
    inbox_id: str,
) -> dict[str, Any]:
    """Mint a new inbox-scoped key (disable previous inbox-scoped keys), email claim link."""
    email = (email or "").strip().lower()
    inbox_id = (inbox_id or "").strip()
    if not email:
        raise_error(400, "validation_error", "owner email missing", code="validation_error")
    if not inbox_id:
        raise_error(400, "validation_error", "inbox_id required", code="validation_error")

    with store.conn() as c:
        inbox = c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE AND user_id=?",
            (inbox_id, user_id),
        ).fetchone()
        if not inbox:
            raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
        inbox_id = inbox["inbox_id"]
        old_keys = c.execute(
            "SELECT api_key_id FROM api_keys"
            " WHERE user_id=? AND inbox_id=? COLLATE NOCASE AND enabled=1",
            (user_id, inbox_id),
        ).fetchall()
        workspace_id = inbox["workspace_id"]

    _reclaim_rate(store, email)

    raw_key, th, prefix = mint_token()
    now = utc_now()
    local = inbox_id.split("@", 1)[0]
    meta = store.create_api_key(
        organization_id=user_id,
        name=f"inbox:{local}",
        token_hash=th,
        prefix=prefix,
        inbox_id=inbox_id,
        workspace_id=workspace_id,
        permissions=None,
    )
    previous_ids = [r["api_key_id"] for r in old_keys]
    with store.conn() as c:
        for kid in previous_ids:
            c.execute(
                "UPDATE api_keys SET enabled=0 WHERE api_key_id=? AND user_id=?",
                (kid, user_id),
            )

    try:
        from services.mailu_client import MailuError, provision_mailbox

        provision_mailbox(inbox_id, raw_key)
        store.set_inbox_secret(inbox_id, raw_key)
    except Exception as e:
        from services.mailu_client import MailuError as _MailuError

        with store.conn() as c:
            c.execute("DELETE FROM api_keys WHERE api_key_id=?", (meta["api_key_id"],))
            for kid in previous_ids:
                c.execute(
                    "UPDATE api_keys SET enabled=1 WHERE api_key_id=? AND user_id=?",
                    (kid, user_id),
                )
        log.exception("reclaim mailu update failed: %s", e)
        code = "mailu_error" if isinstance(e, _MailuError) else "mailu_unconfigured"
        raise_error(502, code, f"failed to rotate mailbox credentials: {e}", code=code)

    claim_token = secrets.token_urlsafe(32)
    claim_expires = utc_after(hours=CLAIM_TTL_HOURS)
    sealed = seal_str(raw_key, context=f"claim:{claim_token}") or raw_key
    with store.conn() as c:
        c.execute(
            "INSERT INTO credential_claims(token,user_id,inbox_id,api_key_id,api_key_sealed,"
            "expires_at,created_at) VALUES(?,?,?,?,?,?,?)",
            (
                claim_token,
                user_id,
                inbox_id,
                meta["api_key_id"],
                sealed,
                claim_expires,
                now,
            ),
        )

    claim_url = f"{PUBLIC_BASE}/app/claim/{claim_token}"
    from_addr = ENV.get("MAIL_FROM") or f"noreply@{MAIL_DOMAIN}"
    subject = f"[llmworld] New API key for {inbox_id}"
    text = (
        f"You requested a new API key for mailbox {inbox_id}.\n\n"
        f"API key (copy and paste to your Agent — store securely):\n{raw_key}\n\n"
        f"Previous inbox-scoped keys for this mailbox have been disabled.\n\n"
        f"Backup one-time claim link (expires {claim_expires}):\n{claim_url}\n\n"
        f"If you did not request this, contact support.\n"
    )
    try:
        from services.mail_send import build_and_send

        build_and_send(
            from_addr=from_addr,
            to=[email],
            subject=subject,
            text=text,
            raise_on_error=True,
        )
    except Exception as e:
        log.exception("reclaim email failed: %s", e)
        return {
            "ok": True,
            "api_key_id": meta["api_key_id"],
            "api_key_prefix": prefix,
            "inbox_id": inbox_id,
            "email": inbox_id,
            "claim_expires_at": claim_expires,
            "previous_api_key_ids": previous_ids,
            "status": "rotated_email_failed",
            "message": (
                f"Key rotated but failed to email {email}: {e}. "
                f"Claim URL (save now): {claim_url}"
            ),
            "claim_url": claim_url,
            "warning": "owner_email_failed",
            "cooldown_seconds": MIN_INTERVAL_SEC,
        }

    return {
        "ok": True,
        "api_key_id": meta["api_key_id"],
        "api_key_prefix": prefix,
        "inbox_id": inbox_id,
        "email": inbox_id,
        "claim_expires_at": claim_expires,
        "previous_api_key_ids": previous_ids,
        "status": "rotated",
        "message": f"New key created. Open the claim link emailed to {email}.",
        "cooldown_seconds": MIN_INTERVAL_SEC,
    }


def reclaim_api_key(
    store: Store,
    *,
    user_id: str,
    email: str,
    api_key_id: str,
) -> dict[str, Any]:
    """Back-compat: resolve key → inbox, then reclaim_inbox."""
    with store.conn() as c:
        old = c.execute(
            "SELECT * FROM api_keys WHERE api_key_id=? AND user_id=?",
            (api_key_id, user_id),
        ).fetchone()
        if not old:
            raise_error(404, "not_found", "api key not found", code="api_key_not_found")
        inbox_id = old["inbox_id"]
        if not inbox_id:
            raise_error(
                400,
                "validation_error",
                "key is not inbox-scoped; reclaim via inbox instead",
                code="key_not_inbox_scoped",
            )
    return reclaim_inbox(store, user_id=user_id, email=email, inbox_id=inbox_id)
