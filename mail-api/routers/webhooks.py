from __future__ import annotations

import json
import secrets
from typing import Any, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from auth import AuthContext, require_auth
from errors import raise_error
from serializers import decode_page_token, encode_page_token, page_envelope, webhook_out
from timeutil import new_id, utc_now

router = APIRouter(tags=["webhooks"])


class WebhookBody(BaseModel):
    url: Optional[str] = None
    event_types: Optional[list[str]] = None
    pod_ids: Optional[list[str]] = None
    inbox_ids: Optional[list[str]] = None
    client_id: Optional[str] = None
    enabled: Optional[bool] = True


class HeadersBody(BaseModel):
    headers: dict[str, str] = Field(default_factory=dict)


def _store(request: Request):
    return request.app.state.store


def _assert_webhook_body(body: WebhookBody, *, polling: bool = False) -> None:
    if body.event_types is not None and len(body.event_types) == 0:
        raise_error(
            400,
            "validation_error",
            "event_types must be non-empty when provided (omit for all events)",
            code="empty_event_types",
            fix='Pass event types like ["message.received"] or omit the field',
        )
    if polling:
        return
    url = (body.url or "").strip()
    if not url:
        raise_error(422, "validation_error", "url is required", code="validation_error")
    if not url.lower().startswith("https://"):
        raise_error(
            422,
            "validation_error",
            "webhook url must use https://",
            code="insecure_webhook_url",
            fix="Use an HTTPS callback URL",
        )


def _create(store, auth, body: WebhookBody, *, inbox_id=None, workspace_id=None, polling=False):
    _assert_webhook_body(body, polling=polling)
    now = utc_now()
    wid = new_id("wh")
    secret = secrets.token_urlsafe(24)
    with store.conn() as c:
        if body.client_id:
            ex = c.execute(
                "SELECT * FROM webhooks WHERE user_id=? AND client_id=?",
                (auth.user_id, body.client_id),
            ).fetchone()
            if ex:
                return webhook_out(ex, include_token=polling)
        c.execute(
            "INSERT INTO webhooks(webhook_id,user_id,workspace_id,inbox_id,url,secret,event_types_json,"
            "workspace_ids_json,inbox_ids_json,headers_json,enabled,client_id,is_polling,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                wid,
                auth.user_id,
                workspace_id or auth.workspace_id,
                inbox_id,
                body.url or ("polling://local" if polling else ""),
                secret,
                json.dumps(body.event_types),
                json.dumps(body.pod_ids),
                json.dumps(body.inbox_ids or ([inbox_id] if inbox_id else None)),
                "{}",
                1 if body.enabled is not False else 0,
                body.client_id,
                1 if polling else 0,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM webhooks WHERE webhook_id=?", (wid,)).fetchone()
    return webhook_out(row, include_token=polling, include_secret=True)


def _list(store, auth, *, inbox_id=None, workspace_id=None, polling=False):
    with store.conn() as c:
        sql = "SELECT * FROM webhooks WHERE user_id=? AND is_polling=?"
        args: list[Any] = [auth.user_id, 1 if polling else 0]
        if inbox_id:
            sql += " AND inbox_id=? COLLATE NOCASE"
            args.append(inbox_id)
        if workspace_id:
            sql += " AND workspace_id=?"
            args.append(workspace_id)
        rows = c.execute(sql + " ORDER BY created_at DESC", args).fetchall()
    items = [webhook_out(r, include_token=polling) for r in rows]
    key = "polling_webhooks" if polling else "webhooks"
    return page_envelope(key, items)


@router.get("/v0/webhooks")
@router.get("/v0/inboxes/{inbox_id}/webhooks")
@router.get("/v0/pods/{workspace_id}/webhooks")
async def list_webhooks(
    request: Request,
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("webhook_read")
    return _list(_store(request), auth, inbox_id=unquote(inbox_id) if inbox_id else None, workspace_id=workspace_id)


@router.post("/v0/webhooks", status_code=201)
@router.post("/v0/inboxes/{inbox_id}/webhooks", status_code=201)
@router.post("/v0/pods/{workspace_id}/webhooks", status_code=201)
async def create_webhook(
    body: WebhookBody,
    request: Request,
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("webhook_create")
    return _create(
        _store(request),
        auth,
        body,
        inbox_id=unquote(inbox_id) if inbox_id else None,
        workspace_id=workspace_id,
    )


@router.get("/v0/webhooks/polling")
@router.get("/v0/inboxes/{inbox_id}/webhooks/polling")
@router.get("/v0/pods/{workspace_id}/webhooks/polling")
async def list_polling(request: Request, inbox_id: Optional[str] = None, workspace_id: Optional[str] = None, auth: AuthContext = Depends(require_auth)):
    auth.require("webhook_read")
    return _list(_store(request), auth, inbox_id=unquote(inbox_id) if inbox_id else None, workspace_id=workspace_id, polling=True)


@router.post("/v0/webhooks/polling", status_code=201)
@router.post("/v0/inboxes/{inbox_id}/webhooks/polling", status_code=201)
@router.post("/v0/pods/{workspace_id}/webhooks/polling", status_code=201)
async def create_polling(body: WebhookBody, request: Request, inbox_id: Optional[str] = None, workspace_id: Optional[str] = None, auth: AuthContext = Depends(require_auth)):
    auth.require("webhook_create")
    return _create(_store(request), auth, body, inbox_id=unquote(inbox_id) if inbox_id else None, workspace_id=workspace_id, polling=True)


@router.get("/v0/webhooks/{webhook_id}")
@router.get("/v0/inboxes/{inbox_id}/webhooks/{webhook_id}")
@router.get("/v0/pods/{workspace_id}/webhooks/{webhook_id}")
@router.get("/v0/webhooks/polling/{webhook_id}")
@router.get("/v0/inboxes/{inbox_id}/webhooks/polling/{webhook_id}")
@router.get("/v0/pods/{workspace_id}/webhooks/polling/{webhook_id}")
async def get_webhook(webhook_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("webhook_read")
    store = _store(request)
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM webhooks WHERE webhook_id=? AND user_id=?",
            (webhook_id, auth.user_id),
        ).fetchone()
    if not row:
        raise_error(404, "not_found", "webhook not found", code="webhook_not_found")
    out = webhook_out(row)
    if row["is_polling"]:
        with store.conn() as c:
            events = c.execute(
                "SELECT payload_json,created_at FROM webhook_events WHERE webhook_id=? ORDER BY id DESC LIMIT 100",
                (webhook_id,),
            ).fetchall()
            c.execute("UPDATE webhook_events SET delivered=1 WHERE webhook_id=?", (webhook_id,))
        out["events"] = [json.loads(e["payload_json"]) for e in events]
    return out


@router.patch("/v0/webhooks/{webhook_id}")
@router.patch("/v0/inboxes/{inbox_id}/webhooks/{webhook_id}")
@router.patch("/v0/pods/{workspace_id}/webhooks/{webhook_id}")
async def update_webhook(webhook_id: str, body: WebhookBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("webhook_update")
    store = _store(request)
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM webhooks WHERE webhook_id=? AND user_id=?",
            (webhook_id, auth.user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "webhook not found", code="webhook_not_found")
        merged = WebhookBody(
            url=body.url if body.url is not None else row["url"],
            event_types=body.event_types
            if body.event_types is not None
            else json.loads(row["event_types_json"] or "null"),
            enabled=body.enabled if body.enabled is not None else bool(row["enabled"]),
        )
        _assert_webhook_body(merged, polling=bool(row["is_polling"]))
        c.execute(
            "UPDATE webhooks SET url=?, event_types_json=?, enabled=?, updated_at=? WHERE webhook_id=?",
            (
                merged.url,
                json.dumps(merged.event_types) if merged.event_types is not None else row["event_types_json"],
                1 if merged.enabled is not False else 0,
                utc_now(),
                webhook_id,
            ),
        )
        row = c.execute("SELECT * FROM webhooks WHERE webhook_id=?", (webhook_id,)).fetchone()
    return webhook_out(row)


@router.delete("/v0/webhooks/{webhook_id}", status_code=204)
@router.delete("/v0/inboxes/{inbox_id}/webhooks/{webhook_id}", status_code=204)
@router.delete("/v0/pods/{workspace_id}/webhooks/{webhook_id}", status_code=204)
@router.delete("/v0/webhooks/polling/{webhook_id}", status_code=204)
@router.delete("/v0/inboxes/{inbox_id}/webhooks/polling/{webhook_id}", status_code=204)
@router.delete("/v0/pods/{workspace_id}/webhooks/polling/{webhook_id}", status_code=204)
async def delete_webhook(webhook_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("webhook_delete")
    store = _store(request)
    with store.conn() as c:
        c.execute(
            "DELETE FROM webhooks WHERE webhook_id=? AND user_id=?",
            (webhook_id, auth.user_id),
        )
    return None


@router.get("/v0/webhooks/{webhook_id}/headers")
@router.get("/v0/inboxes/{inbox_id}/webhooks/{webhook_id}/headers")
@router.get("/v0/pods/{workspace_id}/webhooks/{webhook_id}/headers")
async def get_headers(webhook_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("webhook_read")
    store = _store(request)
    with store.conn() as c:
        row = c.execute(
            "SELECT headers_json FROM webhooks WHERE webhook_id=? AND user_id=?",
            (webhook_id, auth.user_id),
        ).fetchone()
    if not row:
        raise_error(404, "not_found", "webhook not found", code="webhook_not_found")
    headers = json.loads(row["headers_json"] or "{}")
    return {"headers": headers, "header_names": list(headers.keys())}


@router.patch("/v0/webhooks/{webhook_id}/headers")
@router.patch("/v0/inboxes/{inbox_id}/webhooks/{webhook_id}/headers")
@router.patch("/v0/pods/{workspace_id}/webhooks/{webhook_id}/headers")
async def update_headers(webhook_id: str, body: HeadersBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("webhook_update")
    store = _store(request)
    with store.conn() as c:
        c.execute(
            "UPDATE webhooks SET headers_json=?, updated_at=? WHERE webhook_id=? AND user_id=?",
            (json.dumps(body.headers), utc_now(), webhook_id, auth.user_id),
        )
    return {"headers": body.headers, "header_names": list(body.headers.keys())}
