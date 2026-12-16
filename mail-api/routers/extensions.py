from __future__ import annotations

from typing import Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from access import require_owned_inbox
from auth import AuthContext, require_auth
from errors import raise_error
from routers.ops import require_ops
from serializers import RESERVED_LOCAL_PARTS, get_inbox
from services import contacts as contacts_svc
from services import crypto_keys as crypto_keys_svc
from timeutil import quota_day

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


def _agent_inbox_id(auth: AuthContext) -> str:
    if not auth.inbox_id:
        raise_error(
            400,
            "validation_error",
            "API key is not scoped to an inbox",
            code="inbox_scope_required",
            fix="Use an inbox-scoped API key",
        )
    return auth.inbox_id


@router.get("/contacts/groups")
async def agent_list_contact_groups(
    request: Request, auth: AuthContext = Depends(require_auth)
):
    """List contact groups for this agent inbox (read-only)."""
    inbox_id = _agent_inbox_id(auth)
    groups = contacts_svc.list_groups(_store(request), auth.user_id, inbox_id)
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
    group_id: Optional[str] = Query(default=None),
    group: Optional[str] = Query(default=None, description="Group name (case-insensitive)"),
    ungrouped: bool = Query(default=False),
    q: Optional[str] = Query(default=None),
):
    """Search this inbox's address book. Prefer looking up a recipient before send."""
    inbox_id = _agent_inbox_id(auth)
    return contacts_svc.agent_list_contacts(
        _store(request),
        auth.user_id,
        inbox_id=inbox_id,
        group_id=group_id,
        group_name=group,
        ungrouped=ungrouped,
        q=q,
    )


@router.get("/contacts/by-email/{email}")
async def agent_get_contact_by_email(
    email: str, request: Request, auth: AuthContext = Depends(require_auth)
):
    inbox_id = _agent_inbox_id(auth)
    return contacts_svc.agent_get_contact_by_email(
        _store(request), auth.user_id, unquote(email), inbox_id=inbox_id
    )


@router.get("/contacts/{contact_id}")
async def agent_get_contact(
    contact_id: str, request: Request, auth: AuthContext = Depends(require_auth)
):
    inbox_id = _agent_inbox_id(auth)
    return contacts_svc.agent_get_contact(
        _store(request), auth.user_id, contact_id, inbox_id=inbox_id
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


@router.get("/retired-addresses")
async def retired_addresses(request: Request, auth: AuthContext = Depends(require_ops)):
    """Platform-wide retirement list.

    retired_addresses has no user_id or workspace_id (DATABASE.md §2.16). The row
    is only the address, so it cannot be scoped to the caller. Full table is
    restricted to unrestricted ops keys; per-user history is not stored here.
    """
    _ = auth
    with _store(request).conn() as c:
        rows = c.execute(
            "SELECT address,retired_at,reason FROM retired_addresses ORDER BY retired_at DESC"
        ).fetchall()
    return {"addresses": [dict(r) for r in rows]}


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
