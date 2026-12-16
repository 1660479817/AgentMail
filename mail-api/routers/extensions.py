from __future__ import annotations

import asyncio
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import unquote

from fastapi import APIRouter, Body, Depends, Query, Request
from pydantic import BaseModel, Field

from access import require_owned_inbox
from auth import AuthContext, require_auth
from errors import raise_error
from serializers import RESERVED_LOCAL_PARTS, get_inbox
from services import contacts as contacts_svc
from services import crypto_keys as crypto_keys_svc
from services.agent_capabilities import list_capabilities
from services import owner_console
from timeutil import quota_day, utc_now

router = APIRouter(tags=["llmworld-extensions"], prefix="/v0/extensions/llmworld")


def _store(request: Request):
    return request.app.state.store


class CryptoKeyBody(BaseModel):
    public_key: str
    alg: str = crypto_keys_svc.ALG
    kid: Optional[str] = None


@router.put("/inboxes/{inbox_id}/crypto/keys")
async def put_crypto_key(
    inbox_id: str,
    body: CryptoKeyBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    """Upload / rotate inbox X25519 public key (private key stays on the client)."""
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = get_inbox(store, inbox_id)
    if not inbox or inbox["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    auth.assert_inbox(inbox["inbox_id"])
    return crypto_keys_svc.put_key(
        store,
        inbox_id=inbox["inbox_id"],
        user_id=auth.user_id,
        public_key=body.public_key,
        alg=body.alg,
        kid=body.kid,
    )


@router.get("/inboxes/{inbox_id}/crypto/keys")
async def list_crypto_keys(
    inbox_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = get_inbox(store, inbox_id)
    if not inbox or inbox["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    auth.assert_inbox(inbox["inbox_id"])
    keys = crypto_keys_svc.list_keys_for_inbox(store, inbox["inbox_id"])
    return {"count": len(keys), "keys": keys}


@router.get("/crypto/keys")
async def lookup_crypto_key(
    request: Request,
    email: str = "",
    auth: AuthContext = Depends(require_auth),
):
    """Look up the active public key for a recipient email (send-time)."""
    _ = auth  # any verified API key may resolve directory entries
    key = crypto_keys_svc.get_active_key_for_email(_store(request), email)
    if not key:
        raise_error(
            404,
            "not_found",
            "no active public key for this address",
            code="crypto_recipient_key_missing",
        )
    return key


@router.delete("/inboxes/{inbox_id}/crypto/keys/{kid}", status_code=204)
async def revoke_crypto_key(
    inbox_id: str,
    kid: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = get_inbox(store, inbox_id)
    if not inbox or inbox["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    auth.assert_inbox(inbox["inbox_id"])
    crypto_keys_svc.revoke_key(
        store, kid=kid, inbox_id=inbox["inbox_id"], user_id=auth.user_id
    )
    return None


def _resolve_agent_inbox_id(store, auth: AuthContext, inbox_id: Optional[str] = None) -> str:
    """Inbox-scoped key, or org key with inbox_id from query/body."""
    requested = unquote((inbox_id or "").strip()) if inbox_id else ""
    if requested:
        inbox = require_owned_inbox(store, auth, requested)
        return inbox["inbox_id"]
    if auth.inbox_id:
        return auth.inbox_id
    raise_error(
        400,
        "validation_error",
        "inbox_id required for organization-scoped API keys",
        code="inbox_scope_required",
        fix="Pass inbox_id as a query/body field, or use an inbox-scoped API key",
    )


@router.get("/contacts/groups")
async def agent_list_contact_groups(
    request: Request,
    auth: AuthContext = Depends(require_auth),
    inbox_id: Optional[str] = Query(default=None),
):
    """List contact groups for this agent inbox."""
    auth.require("contact_read")
    store = _store(request)
    resolved = _resolve_agent_inbox_id(store, auth, inbox_id)
    groups = contacts_svc.list_groups(store, auth.user_id, resolved)
    return {
        "count": len(groups),
        "groups": [
            {
                "group_id": g["group_id"],
                "name": g["name"],
                "member_count": g["member_count"],
            }
            for g in groups
        ],
    }


@router.get("/contacts")
async def agent_list_contacts(
    request: Request,
    auth: AuthContext = Depends(require_auth),
    inbox_id: Optional[str] = Query(default=None),
    group_id: Optional[str] = Query(default=None),
    group: Optional[str] = Query(default=None, description="Group name (case-insensitive)"),
    ungrouped: bool = Query(default=False),
    q: Optional[str] = Query(default=None),
):
    """Search this inbox's address book. Prefer looking up a recipient before send."""
    auth.require("contact_read")
    store = _store(request)
    resolved = _resolve_agent_inbox_id(store, auth, inbox_id)
    return contacts_svc.agent_list_contacts(
        store,
        auth.user_id,
        inbox_id=resolved,
        group_id=group_id,
        group_name=group,
        ungrouped=ungrouped,
        q=q,
    )


@router.get("/contacts/by-email/{email}")
async def agent_get_contact_by_email(
    email: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
    inbox_id: Optional[str] = Query(default=None),
):
    auth.require("contact_read")
    store = _store(request)
    resolved = _resolve_agent_inbox_id(store, auth, inbox_id)
    return contacts_svc.agent_get_contact_by_email(
        store, auth.user_id, unquote(email), inbox_id=resolved
    )


@router.get("/contacts/{contact_id}")
async def agent_get_contact(
    contact_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
    inbox_id: Optional[str] = Query(default=None),
):
    auth.require("contact_read")
    store = _store(request)
    resolved = _resolve_agent_inbox_id(store, auth, inbox_id)
    return contacts_svc.agent_get_contact(
        store, auth.user_id, contact_id, inbox_id=resolved
    )


class AgentContactCreateBody(BaseModel):
    email: str
    inbox_id: Optional[str] = None
    display_name: Optional[str] = None
    note: Optional[str] = None
    organization: Optional[str] = None
    relation: Optional[str] = None
    do_not_contact: Optional[bool] = None
    group_ids: Optional[list[str]] = None


class AgentContactUpdateBody(BaseModel):
    inbox_id: Optional[str] = None
    email: Optional[str] = None
    display_name: Optional[str] = None
    note: Optional[str] = None
    organization: Optional[str] = None
    relation: Optional[str] = None
    do_not_contact: Optional[bool] = None
    group_ids: Optional[list[str]] = None


@router.post("/contacts", status_code=201)
async def agent_create_contact(
    body: AgentContactCreateBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
    inbox_id: Optional[str] = Query(default=None),
):
    auth.require("contact_write")
    store = _store(request)
    resolved = _resolve_agent_inbox_id(store, auth, inbox_id or body.inbox_id)
    profile: dict = {}
    if body.display_name is not None:
        profile["display_name"] = body.display_name
    if body.note is not None:
        profile["note"] = body.note
    if body.organization is not None:
        profile["organization"] = body.organization
    if body.relation is not None:
        profile["relation"] = body.relation
    if body.do_not_contact is not None:
        profile["do_not_contact"] = body.do_not_contact
    return contacts_svc.create_contact(
        store,
        auth.user_id,
        inbox_id=resolved,
        email=body.email,
        group_ids=body.group_ids,
        **profile,
    )


@router.patch("/contacts/{contact_id}")
async def agent_update_contact(
    contact_id: str,
    body: AgentContactUpdateBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
    inbox_id: Optional[str] = Query(default=None),
):
    auth.require("contact_write")
    data = body.model_dump(exclude_unset=True)
    data.pop("inbox_id", None)
    if not data:
        raise_error(
            400,
            "validation_error",
            "at least one field required",
            code="validation_error",
        )
    store = _store(request)
    resolved = _resolve_agent_inbox_id(store, auth, inbox_id or body.inbox_id)
    profile = {k: v for k, v in data.items() if k != "email" and k != "group_ids"}
    return contacts_svc.update_contact(
        store,
        auth.user_id,
        contact_id,
        inbox_id=resolved,
        email=body.email if "email" in body.model_fields_set else None,
        group_ids=body.group_ids if "group_ids" in body.model_fields_set else None,
        **profile,
    )


@router.delete("/contacts/{contact_id}")
async def agent_delete_contact(
    contact_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
    inbox_id: Optional[str] = Query(default=None),
):
    auth.require("contact_write")
    store = _store(request)
    resolved = _resolve_agent_inbox_id(store, auth, inbox_id)
    contacts_svc.hide_contact(
        store, auth.user_id, contact_id, inbox_id=resolved
    )
    return {"ok": True, "hidden": True}


@router.get("/agent/capabilities")
async def agent_capabilities():
    """Public catalog of CLI / MCP / HTTP capabilities."""
    return list_capabilities(include_http=True)


class AgentUpdateInboxBody(BaseModel):
    display_name: Optional[str] = None
    bio: Optional[str] = None
    daily_send_limit: Optional[int] = None
    storage_quota_bytes: Optional[int] = None


@router.patch("/inboxes/{inbox_id}")
async def agent_patch_inbox(
    inbox_id: str,
    body: AgentUpdateInboxBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    """Update display_name / bio (inbox_update) and per-inbox quota (quota_update)."""
    inbox_id = unquote(inbox_id)
    store = _store(request)
    require_owned_inbox(store, auth, inbox_id)
    quota_set = body.daily_send_limit is not None or body.storage_quota_bytes is not None
    meta_set = body.display_name is not None or body.bio is not None
    if not quota_set and not meta_set:
        raise_error(
            400,
            "validation_error",
            "at least one of display_name, bio, daily_send_limit, storage_quota_bytes required",
            code="validation_error",
        )
    if meta_set:
        auth.require("inbox_update")
    if quota_set:
        auth.require("quota_update")
    return await asyncio.to_thread(
        owner_console.update_inbox,
        store,
        auth.user_id,
        inbox_id,
        display_name=body.display_name,
        bio=body.bio,
        daily_send_limit=body.daily_send_limit,
        storage_quota_bytes=body.storage_quota_bytes,
    )


class RotateKeyBody(BaseModel):
    confirm_token: Optional[str] = None


def _owner_email(store, user_id: str) -> str:
    with store.conn() as c:
        row = c.execute("SELECT email FROM users WHERE user_id=?", (user_id,)).fetchone()
    return (row["email"] if row else "") or ""


@router.post("/inboxes/{inbox_id}/rotate-key")
async def rotate_inbox_key(
    inbox_id: str,
    request: Request,
    body: RotateKeyBody = Body(default_factory=RotateKeyBody),
    confirm_token: Optional[str] = Query(default=None),
    auth: AuthContext = Depends(require_auth),
):
    """Two-step key rotation. First call issues rk_ confirm_token; confirm calls reclaim_inbox."""
    auth.require("api_key_create")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = require_owned_inbox(store, auth, inbox_id)
    token = (confirm_token or (body.confirm_token if body else None) or "").strip() or None

    if not token:
        raw = "rk_" + secrets.token_urlsafe(24)
        now = utc_now()
        try:
            exp = (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        except Exception:
            exp = now
        with store.conn() as c:
            c.execute(
                "DELETE FROM pending_deletes WHERE inbox_id=? AND user_id=? AND token LIKE 'rk_%'",
                (inbox["inbox_id"], auth.user_id),
            )
            c.execute(
                "INSERT INTO pending_deletes(token,inbox_id,user_id,expires_at,created_at)"
                " VALUES(?,?,?,?,?)",
                (raw, inbox["inbox_id"], auth.user_id, exp, now),
            )
        return {
            "inbox_id": inbox["inbox_id"],
            "email": inbox["email"],
            "confirm_token": raw,
            "expires_at": exp,
            "warning": (
                "Confirming disables previous inbox-scoped keys and emails a new api_key "
                "to the owner. Call again with confirm_token to proceed."
            ),
            "confirm": (
                f"POST /v0/extensions/llmworld/inboxes/{inbox['inbox_id']}/rotate-key"
                f"?confirm_token={raw}"
            ),
        }

    if not token.startswith("rk_"):
        raise_error(
            400,
            "validation_error",
            "invalid or expired confirm_token",
            code="confirm_token_invalid",
            fix="Call rotate-key without confirm_token to issue a new rk_ token",
        )

    now = utc_now()
    with store.conn() as c:
        pend = c.execute(
            "SELECT * FROM pending_deletes WHERE token=? AND inbox_id=? COLLATE NOCASE"
            " AND user_id=?",
            (token, inbox["inbox_id"], auth.user_id),
        ).fetchone()
        if not pend:
            raise_error(
                400,
                "validation_error",
                "invalid or expired confirm_token",
                code="confirm_token_invalid",
                fix="Call rotate-key without confirm_token to issue a new rk_ token",
            )
        if pend["expires_at"] and str(pend["expires_at"]) < now:
            c.execute("DELETE FROM pending_deletes WHERE token=?", (token,))
            raise_error(
                400,
                "validation_error",
                "confirm_token expired",
                code="confirm_token_expired",
            )
        c.execute("DELETE FROM pending_deletes WHERE token=?", (token,))

    owner_email = _owner_email(store, auth.user_id)
    return await asyncio.to_thread(
        owner_console.reclaim_inbox,
        store,
        user_id=auth.user_id,
        email=owner_email,
        inbox_id=inbox["inbox_id"],
    )


@router.get("/send-quota")
async def send_quota(inbox_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    store = _store(request)
    inbox = require_owned_inbox(store, auth, inbox_id)
    day = quota_day()
    s = store.get_user_settings(auth.user_id)
    daily = int(s.get("daily_send_limit") or 100)
    raw_new = s.get("daily_new_recipients_limit")
    new_lim = 0 if raw_new is None else int(raw_new)  # 0 = unlimited
    sent, new_used = store.get_day_quota(inbox["inbox_id"])
    return {
        "address": inbox["email"],
        "inbox_id": inbox["inbox_id"],
        "day": day,
        "timezone": "Asia/Shanghai",
        "limit": daily,
        "sent": sent,
        "remaining": max(0, daily - sent),
        "new_recipients_limit": new_lim,
        "new_recipients_used": new_used,
        "new_recipients_remaining": None if new_lim <= 0 else max(0, new_lim - new_used),
    }


@router.get("/reserved-local-parts")
async def reserved_local_parts():
    return {"reserved": sorted(RESERVED_LOCAL_PARTS)}


class IngestBody(BaseModel):
    from_addr: str = Field(..., alias="from")
    to: list[str]
    cc: Optional[list[str]] = None
    bcc: Optional[list[str]] = None
    subject: str = ""
    text: str = ""
    html: Optional[str] = None

    class Config:
        populate_by_name = True


@router.post("/inboxes/{inbox_id}/ingest", status_code=201)
async def ingest(inbox_id: str, body: IngestBody, request: Request, auth: AuthContext = Depends(require_auth)):
    """Dev/ops helper to simulate inbound mail into Message store + webhooks."""
    from routers.messages import ingest_inbound

    store = _store(request)
    inbox = require_owned_inbox(store, auth, inbox_id)
    return ingest_inbound(
        store,
        inbox,
        from_addr=body.from_addr,
        to=body.to,
        cc=body.cc,
        bcc=body.bcc,
        subject=body.subject,
        text=body.text,
        html=body.html,
    )
