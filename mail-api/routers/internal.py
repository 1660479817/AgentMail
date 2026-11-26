"""Internal endpoints for Mailu auth proxy and delivery/bounce hooks."""

from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel, Field

from auth import hash_token
from config import IMAP_REQUIRE_UNRESTRICTED_KEY, INTERNAL_AUTH_SECRET
from errors import raise_error
from serializers import get_inbox, message_out
from services.events import enqueue_and_deliver
from services.imap_gate import imap_permissions_ok
from timeutil import utc_now

router = APIRouter(tags=["internal"], prefix="/internal")


def _check_secret(secret: Optional[str]) -> None:
    if not INTERNAL_AUTH_SECRET:
        raise_error(503, "misconfigured", "INTERNAL_AUTH_SECRET not set", code="misconfigured")
    if not secret or secret != INTERNAL_AUTH_SECRET:
        raise_error(401, "unauthorized", "invalid internal secret", code="unauthorized")


class ImapAuthBody(BaseModel):
    username: str
    password: str


@router.post("/auth/imap")
async def imap_auth(
    body: ImapAuthBody,
    request: Request,
    x_internal_secret: Optional[str] = Header(default=None),
):
    _check_secret(x_internal_secret)
    store = request.app.state.store
    email = body.username.strip().lower()
    row = store.get_key_by_hash(hash_token(body.password))
    if not row:
        raise_error(401, "unauthorized", "invalid credentials", code="unauthorized")
    perms = json.loads(row["permissions_json"]) if row.get("permissions_json") else None
    if IMAP_REQUIRE_UNRESTRICTED_KEY and perms is not None:
        raise_error(403, "forbidden", "IMAP requires unrestricted API key", code="imap_restricted")
    if not imap_permissions_ok(perms):
        raise_error(403, "forbidden", "API key missing IMAP permissions", code="imap_forbidden")
    if row.get("inbox_id") and row["inbox_id"].lower() != email:
        raise_error(403, "forbidden", "key not scoped to this mailbox", code="forbidden")
    inbox = get_inbox(store, email)
    if not inbox or inbox["status"] != "active":
        raise_error(403, "forbidden", "mailbox inactive or missing", code="forbidden")
    if inbox["user_id"] != row["user_id"]:
        raise_error(403, "forbidden", "organization mismatch", code="forbidden")
    return {
        "ok": True,
        "user_id": row["user_id"],
        "inbox_id": inbox["inbox_id"],
        "api_key_id": row["api_key_id"],
    }


class SmtpCheckBody(BaseModel):
    username: str = Field(..., description="SASL username = mailbox email")
    recipients: list[str] = Field(default_factory=list)
    recipient_count: Optional[int] = None


@router.post("/smtp/check")
async def smtp_check(
    body: SmtpCheckBody,
    request: Request,
    x_internal_secret: Optional[str] = Header(default=None),
):
    """Pre-accept gate for SMTP submission (Postfix policy / hooks).

    Returns {ok:true} when one more send is allowed; 429 when over quota.
    Does not consume quota — counting happens after accept (API persist or Sent sync).
    """
    _check_secret(x_internal_secret)
    store = request.app.state.store
    email = body.username.strip().lower()
    inbox = get_inbox(store, email)
    # System / Mailu-only accounts (e.g. admin@ for OTP) are not AgentMail inboxes.
    # Quota gate applies only to projected agent mailboxes; allow the rest.
    if not inbox:
        return {
            "ok": True,
            "skipped": True,
            "reason": "not_agentmail_inbox",
            "recipient_count": body.recipient_count,
        }
    if inbox["status"] != "active":
        raise_error(403, "forbidden", "mailbox inactive or missing", code="forbidden")
    from db import QuotaError
    from services.inbox_quota import account_limits, inbox_send_limit

    acct = account_limits(store, inbox["user_id"])
    daily = inbox_send_limit(inbox, store, inbox["user_id"])
    rcpts = [r.strip().lower() for r in (body.recipients or []) if r and r.strip()]
    try:
        if rcpts:
            store.check_send_quota(
                inbox["inbox_id"],
                rcpts,
                daily,
                acct["daily_new_recipients_limit"],
            )
        else:
            # Policy without recipient list: enforce daily send only.
            store.check_send_quota(
                inbox["inbox_id"],
                [],
                daily,
                acct["daily_new_recipients_limit"],
            )
    except QuotaError as e:
        raise_error(429, e.code, e.message, code=e.code)
    sent, new_used = store.get_day_quota(inbox["inbox_id"])
    return {
        "ok": True,
        "inbox_id": inbox["inbox_id"],
        "sent": sent,
        "daily_send_limit": daily,
        "new_recipients_used": new_used,
        "daily_new_recipients_limit": acct["daily_new_recipients_limit"],
        "recipient_count": body.recipient_count,
    }


class DeliveryBody(BaseModel):
    message_id: str
    event: str = Field(..., description="delivered|bounced|rejected|opened|complained")
    inbox_id: Optional[str] = None
    recipients: Optional[list[str]] = None
    detail: Optional[dict[str, Any]] = None


@router.post("/delivery")
async def delivery_event(
    body: DeliveryBody,
    request: Request,
    x_internal_secret: Optional[str] = Header(default=None),
):
    _check_secret(x_internal_secret)
    store = request.app.state.store
    allowed = {"delivered", "bounced", "rejected", "opened", "complained"}
    if body.event not in allowed:
        raise_error(422, "validation_error", f"event must be one of {sorted(allowed)}", code="validation_error")
    with store.conn() as c:
        q = "SELECT * FROM messages WHERE message_id=?"
        args: list[Any] = [body.message_id]
        if body.inbox_id:
            q += " AND inbox_id=? COLLATE NOCASE"
            args.append(body.inbox_id)
        row = c.execute(q, args).fetchone()
        if not row:
            raise_error(404, "not_found", "message not found", code="message_not_found")
        inbox = c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE", (row["inbox_id"],)
        ).fetchone()
        labels = json.loads(row["labels_json"] or "[]")
        status_map = {
            "delivered": "delivered",
            "bounced": "bounced",
            "rejected": "rejected",
            "complained": "complained",
            "opened": None,  # open tracking does not change delivery_status
        }
        new_status = status_map.get(body.event)
        if body.event == "opened":
            if "opened" not in labels:
                labels.append("opened")
            c.execute(
                "UPDATE messages SET labels_json=?, opened_at=?, updated_at=? WHERE message_id=?",
                (json.dumps(labels), utc_now(), utc_now(), row["message_id"]),
            )
        elif body.event == "bounced":
            if "bounced" not in labels:
                labels.append("bounced")
            c.execute(
                "UPDATE messages SET labels_json=?, delivery_status=?, updated_at=? WHERE message_id=?",
                (json.dumps(labels), "bounced", utc_now(), row["message_id"]),
            )
        elif body.event == "rejected":
            c.execute(
                "UPDATE messages SET delivery_status=?, updated_at=? WHERE message_id=?",
                ("rejected", utc_now(), row["message_id"]),
            )
        elif body.event == "delivered":
            c.execute(
                "UPDATE messages SET delivery_status=?, updated_at=? WHERE message_id=?",
                ("delivered", utc_now(), row["message_id"]),
            )
        elif body.event == "complained":
            if "complained" not in labels:
                labels.append("complained")
            c.execute(
                "UPDATE messages SET labels_json=?, delivery_status=COALESCE(delivery_status, ?), updated_at=? WHERE message_id=?",
                (json.dumps(labels), "complained", utc_now(), row["message_id"]),
            )
        elif new_status:
            c.execute(
                "UPDATE messages SET delivery_status=?, updated_at=? WHERE message_id=?",
                (new_status, utc_now(), row["message_id"]),
            )
        row = c.execute("SELECT * FROM messages WHERE message_id=?", (row["message_id"],)).fetchone()

    # Bounce / complaint → outbound suppression (do not keep mailing that address).
    if body.event in ("bounced", "complained"):
        rcpts = body.recipients or []
        if not rcpts:
            try:
                rcpts = json.loads(row["to_json"] or "[]")
            except Exception:
                rcpts = []
        from timeutil import new_id, utc_now as _now

        with store.conn() as c:
            for addr in rcpts:
                a = (addr or "").strip().lower()
                if not a or "@" not in a:
                    continue
                exists = c.execute(
                    "SELECT 1 FROM list_entries WHERE user_id=? AND direction='outbound' "
                    "AND list_type='block' AND entry=? COLLATE NOCASE",
                    (inbox["user_id"], a),
                ).fetchone()
                if exists:
                    continue
                c.execute(
                    "INSERT INTO list_entries(id,user_id,workspace_id,inbox_id,direction,list_type,"
                    "entry,entry_type,reason,read_only,created_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        new_id("lst"),
                        inbox["user_id"],
                        inbox["workspace_id"],
                        inbox["inbox_id"],
                        "outbound",
                        "block",
                        a,
                        "address",
                        f"auto:{body.event}",
                        1,
                        _now(),
                    ),
                )

    payload = message_out(row)
    payload["delivery"] = {
        "event": body.event,
        "recipients": body.recipients,
        "detail": body.detail or {},
        "status": "accepted" if body.event == "delivered" else body.event,
    }
    enqueue_and_deliver(
        store,
        user_id=inbox["user_id"],
        event_type=f"message.{body.event}",
        payload=payload,
        inbox_id=inbox["inbox_id"],
        workspace_id=inbox["workspace_id"],
    )
    return {"ok": True, "event": f"message.{body.event}", "message_id": row["message_id"]}
