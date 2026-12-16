from __future__ import annotations

"""Deprecated /v1 compatibility shim → /v0 AgentMail-compatible API."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field

from auth import AuthContext, require_auth
from config import V1_SHIM_ENABLED
from errors import raise_error
from routers.messages import SendBody, send_message
from serializers import get_inbox

router = APIRouter(tags=["v1-deprecated"])


class V1Send(BaseModel):
    to: list[str]
    subject: str
    text: str
    html: Optional[str] = None
    mailbox: Optional[str] = None
    attachments: Optional[list[dict[str, Any]]] = None
    cold_outreach: Optional[bool] = None
    list_unsubscribe: Optional[str] = None


def _ensure_shim():
    if not V1_SHIM_ENABLED:
        raise_error(410, "gone", "/v1 shim disabled; use /v0", code="gone")


@router.get("/health")
@router.get("/v1/admin/health")
async def health(request: Request):
    return {"ok": True, "mailu": "up", "compat": "agentmail-v0", "v1_shim": V1_SHIM_ENABLED}


@router.post("/v1/send")
async def v1_send(body: V1Send, request: Request, auth: AuthContext = Depends(require_auth)):
    _ensure_shim()
    mailbox = body.mailbox or auth.inbox_id
    if not mailbox:
        raise_error(422, "validation_error", "mailbox required", code="validation_error")
    sb = SendBody(
        to=body.to,
        subject=body.subject,
        text=body.text,
        html=body.html,
        attachments=body.attachments,
        cold_outreach=body.cold_outreach,
        list_unsubscribe=body.list_unsubscribe,
    )
    out = await send_message(mailbox, sb, request, auth)
    return {
        "ok": True,
        "id": out["message_id"],
        "to": body.to,
        "skipped": [],
        "deprecated": True,
        "migration": f"POST /v0/inboxes/{mailbox}/messages/send",
    }


@router.post("/v1/public/apply", status_code=410)
async def v1_apply():
    _ensure_shim()
    raise_error(
        410,
        "gone",
        "invite apply removed; use POST /v0/agent/sign-up then POST /v0/inboxes",
        code="invite_gone",
    )


@router.get("/v1/admin/mailboxes/{address}/send-quota")
async def v1_quota(address: str, request: Request, auth: AuthContext = Depends(require_auth)):
    _ensure_shim()
    from routers.extensions import send_quota

    return await send_quota(address, request, auth)


@router.get("/v1/admin/mailboxes/{address}")
async def v1_get_mailbox(address: str, request: Request, auth: AuthContext = Depends(require_auth)):
    _ensure_shim()
    from serializers import inbox_out
    from urllib.parse import unquote

    row = get_inbox(request.app.state.store, unquote(address))
    if not row or row["user_id"] != auth.user_id:
        raise_error(404, "mailbox_not_found", "mailbox not found", code="mailbox_not_found")
    if auth.workspace_id and row["workspace_id"] and row["workspace_id"] != auth.workspace_id:
        raise_error(404, "mailbox_not_found", "mailbox not found", code="mailbox_not_found")
    auth.assert_inbox(row["inbox_id"])
    out = inbox_out(row)
    out["deprecated"] = True
    out["migration"] = f"GET /v0/inboxes/{row['inbox_id']}"
    return out
