"""Owner-assisted Agent mailbox provisioning (no OTP in the happy path).

Flow:
  POST /v0/agent/provision {human_email, username}
    → validate external email + quota + free local-part
    → create/reuse org bound to human_email (verified)
    → create inbox + API key + Mailu user
    → email owner the full api_key in the message body (claim link kept as backup)
  GET /v0/agent/claim/{token}
    → reveal api_key once (compat / if email client truncated the body)
"""

from __future__ import annotations

import logging
import secrets
from typing import Any, Optional

from auth import mint_token
from config import ENV, MAIL_DOMAIN, PUBLIC_BASE
from db import Store
from errors import raise_error
from services.at_rest import seal_str, unseal_str
from services.mail_policy import validate_local_part
from services.mail_send import build_and_send
from timeutil import new_id, parse_utc, utc_after, utc_now

log = logging.getLogger("agent_provision")

CLAIM_TTL_HOURS = 24
# Soft rate limits per human_email (abuse / mailbox flooding).
MIN_INTERVAL_SEC = 60
MAX_PER_DAY = 10


def _normalize_human_email(email: str) -> str:
    return (email or "").strip().lower()


def _assert_external_human(email: str) -> None:
    if not email or "@" not in email:
        raise_error(422, "validation_error", "valid human_email required", code="validation_error")
    local, _, domain = email.partition("@")
    if not local or domain.lower() == MAIL_DOMAIN.lower():
        raise_error(
            422,
            "validation_error",
            f"human email must be outside @{MAIL_DOMAIN}",
            code="human_email_platform_domain",
            fix=f"Use a personal or company mailbox that is not @{MAIL_DOMAIN}",
        )


def _rate_limit(store: Store, human_email: str) -> None:
    now = utc_now()
    day = now[:10]
    with store.conn() as c:
        row = c.execute(
            "SELECT last_at, day, day_count FROM provision_rate WHERE human_email=? COLLATE NOCASE",
            (human_email,),
        ).fetchone()
        if row:
            last = parse_utc(row["last_at"])
            now_dt = parse_utc(now)
            if last and now_dt and (now_dt - last).total_seconds() < MIN_INTERVAL_SEC:
                raise_error(
                    429,
                    "rate_limited",
                    f"wait {MIN_INTERVAL_SEC}s between provision requests for this human_email",
                    code="provision_rate_limited",
                )
            day_count = int(row["day_count"] or 0) if row["day"] == day else 0
            if day_count >= MAX_PER_DAY:
                raise_error(
                    429,
                    "rate_limited",
                    f"max {MAX_PER_DAY} provisions per day for this human_email",
                    code="provision_daily_limit",
                )
            c.execute(
                "UPDATE provision_rate SET last_at=?, day=?, day_count=? WHERE human_email=? COLLATE NOCASE",
                (now, day, day_count + 1, human_email),
            )
        else:
            c.execute(
                "INSERT INTO provision_rate(human_email,last_at,day,day_count) VALUES(?,?,?,1)",
                (human_email, now, day),
            )


def _history_for_human(store: Store, human_email: str) -> list[dict[str, Any]]:
    with store.conn() as c:
        rows = c.execute(
            """
            SELECT i.email, i.display_name, i.status, i.created_at, u.user_id
            FROM inboxes i
            JOIN users u ON u.user_id=i.user_id
            WHERE u.email=? COLLATE NOCASE
            ORDER BY i.created_at DESC
            """,
            (human_email,),
        ).fetchall()
    return [
        {
            "email": r["email"],
            "display_name": r["display_name"],
            "status": r["status"],
            "created_at": r["created_at"],
            "organization_id": r["user_id"],
        }
        for r in rows
    ]


def _find_or_create_org(store: Store, human_email: str) -> str:
    """Reuse verified org for this human_email, or create a new verified free org."""
    from services.plans import DEFAULT_PLAN, plan_limits

    with store.conn() as c:
        row = c.execute(
            "SELECT user_id, verified FROM users WHERE email=? COLLATE NOCASE ORDER BY verified DESC, created_at ASC",
            (human_email,),
        ).fetchone()
        if row and int(row["verified"] or 0):
            return row["user_id"]
        if row and not int(row["verified"] or 0):
            # Promote previously unfinished OTP signup to verified owner org.
            # Do NOT call apply_plan while this connection is open (nested conn / lock).
            org_id = row["user_id"]
            c.execute(
                "UPDATE users SET verified=1, verify_otp=NULL, verify_otp_expires_at=NULL,"
                " verify_otp_attempts=0, email=?, updated_at=? WHERE user_id=?",
                (human_email, utc_now(), org_id),
            )
            # Revoke any API keys minted during the unverified agent signup path.
            c.execute(
                "UPDATE api_keys SET enabled=0 WHERE user_id=?",
                (org_id,),
            )
        else:
            org_id = None
    if org_id:
        store.apply_plan(org_id, DEFAULT_PLAN)
        return org_id

    org_id = new_id("org")
    now = utc_now()
    lim = plan_limits(DEFAULT_PLAN)
    with store.conn() as c:
        c.execute(
            "INSERT INTO users(user_id,email,nickname,display_name,verified,points,plan,status,"
            "created_at,updated_at)"
            " VALUES(?,?,?,?,1,0,?,?,?,?)",
            (
                org_id,
                human_email,
                human_email,
                human_email,
                DEFAULT_PLAN,
                "active",
                now,
                now,
            ),
        )
        c.execute(
            "INSERT INTO user_settings("
            "user_id,message_retention_days,storage_quota_bytes,attachment_max_bytes,"
            "daily_send_limit,daily_new_recipients_limit,max_inboxes,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (
                org_id,
                lim["message_retention_days"],
                lim["storage_quota_bytes"],
                lim["attachment_max_bytes"],
                lim["daily_send_limit"],
                lim["daily_new_recipients_limit"],
                lim["max_inboxes"],
                now,
            ),
        )
        workspace_id = new_id("pod")
        c.execute(
            "INSERT INTO workspaces(workspace_id,user_id,name,client_id,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?)",
            (workspace_id, org_id, "default", None, now, now),
        )
    store.upsert_user_link(
        user_id=org_id, link_type="workspace", target_id=workspace_id, workspace_id=workspace_id
    )
    return org_id


def _send_owner_email(
    *,
    human_email: str,
    inbox_email: str,
    display_name: Optional[str],
    api_key: str,
    claim_url: str,
    claim_expires_at: str,
    history: list[dict[str, Any]],
) -> None:
    from_addr = ENV.get("MAIL_FROM") or f"noreply@{MAIL_DOMAIN}"
    hist_lines = "\n".join(
        f"- {h['email']}  ({h.get('status') or 'active'}, created {h.get('created_at')})"
        for h in history
    ) or "(none yet besides this one)"
    subject = f"[llmworld] Agent mailbox ready: {inbox_email}"
    text = (
        f"An Agent requested a mailbox bound to your address ({human_email}).\n\n"
        f"New mailbox: {inbox_email}\n"
        f"Display name: {display_name or '(none)'}\n\n"
        f"API key (copy and paste to your Agent — store securely):\n{api_key}\n\n"
        f"Base URL: {PUBLIC_BASE}\n"
        f"Auth header: Authorization: Bearer <api_key>\n"
        f"MCP: {PUBLIC_BASE}/mcp  (same Bearer / x-api-key)\n\n"
        f"Backup one-time claim link (if the key above was truncated), "
        f"expires {claim_expires_at}:\n{claim_url}\n\n"
        f"Your Agent mailboxes under this contact email:\n{hist_lines}\n\n"
        f"If you did not expect this, ignore this email and do not share the key.\n"
    )
    build_and_send(
        from_addr=from_addr,
        to=[human_email],
        subject=subject,
        text=text,
        raise_on_error=True,
    )


def provision_inbox(
    store: Store,
    *,
    human_email: str,
    username: str,
    display_name: Optional[str] = None,
) -> dict[str, Any]:
    human_email = _normalize_human_email(human_email)
    _assert_external_human(human_email)
    username = (username or "").strip().lower()
    local_err = validate_local_part(username)
    if local_err:
        raise_error(
            422,
            "validation_error",
            "invalid or reserved username / local_part",
            code=local_err,
        )
    inbox_email = f"{username}@{MAIL_DOMAIN}"
    _rate_limit(store, human_email)

    with store.conn() as c:
        if c.execute(
            "SELECT 1 FROM retired_addresses WHERE address=? COLLATE NOCASE", (inbox_email,)
        ).fetchone():
            raise_error(409, "conflict", "address is retired", code="address_retired")
        if c.execute(
            "SELECT 1 FROM inboxes WHERE email=? COLLATE NOCASE", (inbox_email,)
        ).fetchone():
            raise_error(409, "conflict", "inbox already exists", code="inbox_exists")

    org_id = _find_or_create_org(store, human_email)
    settings = store.get_user_settings(org_id)
    max_inboxes = int(settings.get("max_inboxes") or 0)
    with store.conn() as c:
        inbox_count = c.execute(
            "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?", (org_id,)
        ).fetchone()["n"]
    if max_inboxes >= 0 and inbox_count >= max_inboxes:
        hist = _history_for_human(store, human_email)
        raise_error(
            403,
            "limit_exceeded",
            f"max inboxes reached ({inbox_count}/{max_inboxes}) for this human_email",
            code="max_inboxes_exceeded",
            fix="Delete an existing Agent mailbox or ask ops to raise the plan",
            extra={"existing_inboxes": [h["email"] for h in hist]},
        )

    workspace_id = store.default_pod_id(org_id)
    now = utc_now()
    raw_key, th, prefix = mint_token()

    from services.inbox_quota import default_allocation

    alloc = default_allocation(store, org_id)

    with store.conn() as c:
        c.execute(
            "INSERT INTO inboxes(inbox_id,user_id,workspace_id,email,display_name,client_id,status,"
            "deactivate_at,signature_json,metadata_json,daily_send_limit,storage_quota_bytes,"
            "created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                inbox_email,
                org_id,
                workspace_id,
                inbox_email,
                display_name,
                None,
                "active",
                None,
                None,
                "{}",
                alloc["daily_send_limit"],
                alloc["storage_quota_bytes"],
                now,
                now,
            ),
        )
    store.upsert_user_link(
        user_id=org_id, link_type="inbox", target_id=inbox_email, workspace_id=workspace_id
    )
    meta = store.create_api_key(
        organization_id=org_id,
        name=f"inbox:{username}",
        token_hash=th,
        prefix=prefix,
        inbox_id=inbox_email,
        permissions=None,
    )
    try:
        from services.mailu_client import MailuError, provision_mailbox

        provision_mailbox(inbox_email, raw_key)
        store.set_inbox_secret(inbox_email, raw_key)
    except MailuError as e:
        with store.conn() as c:
            c.execute("DELETE FROM api_keys WHERE api_key_id=?", (meta["api_key_id"],))
            c.execute("DELETE FROM inboxes WHERE inbox_id=?", (inbox_email,))
        raise_error(502, "mailu_error", f"mailbox provision failed: {e.message}", code="mailu_error")
    except RuntimeError as e:
        with store.conn() as c:
            c.execute("DELETE FROM api_keys WHERE api_key_id=?", (meta["api_key_id"],))
            c.execute("DELETE FROM inboxes WHERE inbox_id=?", (inbox_email,))
        raise_error(503, "mailu_unconfigured", str(e), code="mailu_unconfigured")

    claim_token = secrets.token_urlsafe(32)
    claim_expires = utc_after(hours=CLAIM_TTL_HOURS)
    sealed = seal_str(raw_key, context=f"claim:{claim_token}") or raw_key
    with store.conn() as c:
        c.execute(
            "INSERT INTO credential_claims(token,user_id,inbox_id,api_key_id,api_key_sealed,"
            "expires_at,created_at) VALUES(?,?,?,?,?,?,?)",
            (
                claim_token,
                org_id,
                inbox_email,
                meta["api_key_id"],
                sealed,
                claim_expires,
                now,
            ),
        )

    history = _history_for_human(store, human_email)
    claim_url = f"{PUBLIC_BASE}/app/claim/{claim_token}"
    try:
        _send_owner_email(
            human_email=human_email,
            inbox_email=inbox_email,
            display_name=display_name,
            api_key=raw_key,
            claim_url=claim_url,
            claim_expires_at=claim_expires,
            history=history,
        )
    except Exception as e:
        log.exception("owner email failed: %s", e)
        # Mailbox exists; owner can ask ops to resend. Surface soft warning.
        return {
            "organization_id": org_id,
            "inbox_id": inbox_email,
            "email": inbox_email,
            "human_email": human_email,
            "api_key_id": meta["api_key_id"],
            "api_key_prefix": prefix,
            "claim_expires_at": claim_expires,
            "existing_inboxes": [h["email"] for h in history],
            "status": "provisioned_email_failed",
            "message": (
                f"Mailbox created but failed to email {human_email}: {e}. "
                f"Ask the owner to contact support or retry claim via ops."
            ),
            "warning": "owner_email_failed",
        }

    return {
        "organization_id": org_id,
        "inbox_id": inbox_email,
        "email": inbox_email,
        "human_email": human_email,
        "api_key_id": meta["api_key_id"],
        "api_key_prefix": prefix,
        "claim_expires_at": claim_expires,
        "existing_inboxes": [h["email"] for h in history],
        "status": "provisioned",
        "message": (
            f"Mailbox created. The full API key was emailed to {human_email}; "
            "ask the owner to copy it from the email body and share it with the Agent."
        ),
    }


def claim_credentials(store: Store, token: str) -> dict[str, Any]:
    token = (token or "").strip()
    if not token:
        raise_error(400, "validation_error", "claim token required", code="validation_error")
    now = utc_now()
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM credential_claims WHERE token=?", (token,)
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "claim not found or already used", code="claim_not_found")
        if row["claimed_at"]:
            raise_error(410, "gone", "claim already used", code="claim_used")
        if row["expires_at"] and str(row["expires_at"]) < now:
            c.execute("DELETE FROM credential_claims WHERE token=?", (token,))
            raise_error(410, "gone", "claim expired", code="claim_expired")
        sealed = row["api_key_sealed"]
        raw = unseal_str(sealed, context=f"claim:{token}") or sealed
        c.execute(
            "UPDATE credential_claims SET claimed_at=?, api_key_sealed=NULL WHERE token=?",
            (now, token),
        )
    return {
        "inbox_id": row["inbox_id"],
        "email": row["inbox_id"],
        "organization_id": row["user_id"],
        "api_key_id": row["api_key_id"],
        "api_key": raw,
        "base_url": PUBLIC_BASE,
        "message": "Store this api_key now; it will not be shown again via this link.",
    }
