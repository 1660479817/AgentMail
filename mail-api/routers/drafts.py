from __future__ import annotations

import json
from typing import Any, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from auth import AuthContext, require_auth
from errors import raise_error
from routers.messages import _assert_attachments, _persist_outbound, _require_active_inbox, _send_limits
from db import QuotaError
from serializers import as_list, decode_page_token, encode_page_token, draft_out, get_inbox
from services.at_rest import seal_str, unseal_draft_row
from timeutil import new_id, utc_now

router = APIRouter(tags=["drafts"])


class DraftBody(BaseModel):
    client_id: Optional[str] = None
    labels: Optional[list[str]] = None
    reply_to: Optional[Any] = None
    to: Optional[Any] = None
    cc: Optional[Any] = None
    bcc: Optional[Any] = None
    subject: Optional[str] = None
    text: Optional[str] = None
    html: Optional[str] = None
    attachments: Optional[list[dict[str, Any]]] = None
    in_reply_to: Optional[str] = None
    forward_of: Optional[str] = None
    references: Optional[list[str]] = None
    send_at: Optional[str] = None


def _store(request: Request):
    return request.app.state.store


@router.get("/v0/drafts")
@router.get("/v0/inboxes/{inbox_id}/drafts")
@router.get("/v0/pods/{workspace_id}/drafts")
async def list_drafts(
    request: Request,
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    limit: int = 50,
    page_token: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("draft_read")
    store = _store(request)
    offset = decode_page_token(page_token)
    with store.conn() as c:
        sql = "SELECT d.* FROM drafts d JOIN inboxes i ON i.inbox_id=d.inbox_id WHERE i.user_id=?"
        args: list[Any] = [auth.user_id]
        if inbox_id:
            sql += " AND d.inbox_id=? COLLATE NOCASE"
            args.append(unquote(inbox_id))
        if auth.inbox_id:
            sql += " AND d.inbox_id=? COLLATE NOCASE"
            args.append(auth.inbox_id)
        rows = c.execute(sql + " ORDER BY d.updated_at DESC", args).fetchall()
    total = len(rows)
    page = rows[offset : offset + limit]
    return {
        "count": total,
        "limit": limit,
        "next_page_token": encode_page_token(offset, total, limit),
        "drafts": [draft_out(r) for r in page],
    }


@router.post("/v0/inboxes/{inbox_id}/drafts", status_code=201)
async def create_draft(inbox_id: str, body: DraftBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("draft_create")
    store = _store(request)
    inbox = get_inbox(store, unquote(inbox_id))
    if not inbox or inbox["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    auth.assert_inbox(inbox["inbox_id"])
    _assert_attachments(body.attachments)
    now = utc_now()
    did = new_id("drf")
    att_meta = []
    for a in body.attachments or []:
        if not isinstance(a, dict):
            continue
        att_meta.append(
            {
                "attachment_id": a.get("attachment_id") or new_id("att"),
                "filename": a.get("filename") or "attachment",
                "content_type": a.get("content_type") or "application/octet-stream",
                "size": a.get("size") or 0,
            }
        )
    with store.conn() as c:
        if body.client_id:
            existing = c.execute(
                "SELECT * FROM drafts WHERE inbox_id=? AND client_id=?",
                (inbox["inbox_id"], body.client_id),
            ).fetchone()
            if existing:
                return draft_out(existing)
        c.execute(
            "INSERT INTO drafts(draft_id,inbox_id,client_id,labels_json,reply_to_json,to_json,cc_json,bcc_json,"
            "subject,preview,text,html,attachments_json,in_reply_to,forward_of,references_json,send_status,send_at,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                did,
                inbox["inbox_id"],
                body.client_id,
                json.dumps(body.labels or []),
                json.dumps(as_list(body.reply_to)) if body.reply_to is not None else None,
                json.dumps(as_list(body.to)) if body.to is not None else None,
                json.dumps(as_list(body.cc)) if body.cc is not None else None,
                json.dumps(as_list(body.bcc)) if body.bcc is not None else None,
                body.subject,
                (body.text or "")[:160],
                seal_str(body.text, context="draft:text"),
                seal_str(body.html, context="draft:html"),
                json.dumps(att_meta),
                body.in_reply_to,
                body.forward_of,
                json.dumps(body.references) if body.references else None,
                "scheduled" if body.send_at else None,
                body.send_at,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM drafts WHERE draft_id=?", (did,)).fetchone()
    return draft_out(row)


@router.get("/v0/drafts/{draft_id}")
@router.get("/v0/inboxes/{inbox_id}/drafts/{draft_id}")
@router.get("/v0/pods/{workspace_id}/drafts/{draft_id}")
async def get_draft(draft_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("draft_read")
    store = _store(request)
    with store.conn() as c:
        row = c.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
    if not row:
        raise_error(404, "not_found", "draft not found", code="draft_not_found")
    auth.assert_inbox(row["inbox_id"])
    return draft_out(row)


@router.patch("/v0/inboxes/{inbox_id}/drafts/{draft_id}")
async def update_draft(
    inbox_id: str,
    draft_id: str,
    body: DraftBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("draft_update")
    store = _store(request)
    with store.conn() as c:
        row = c.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
        if not row or row["inbox_id"].lower() != unquote(inbox_id).lower():
            raise_error(404, "not_found", "draft not found", code="draft_not_found")
        auth.assert_inbox(row["inbox_id"])
        fields = body.model_dump(exclude_unset=True)
        mapping = {
            "labels": "labels_json",
            "reply_to": "reply_to_json",
            "to": "to_json",
            "cc": "cc_json",
            "bcc": "bcc_json",
            "attachments": "attachments_json",
            "references": "references_json",
        }
        sets = ["updated_at=?"]
        args: list[Any] = [utc_now()]
        for k, v in fields.items():
            col = mapping.get(k, k)
            if col.endswith("_json"):
                v = json.dumps(as_list(v) if k in ("to", "cc", "bcc", "reply_to") else v)
            elif k == "text":
                v = seal_str(v, context="draft:text")
            elif k == "html":
                v = seal_str(v, context="draft:html")
            sets.append(f"{col}=?")
            args.append(v)
        args.append(draft_id)
        c.execute(f"UPDATE drafts SET {', '.join(sets)} WHERE draft_id=?", args)
        row = c.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
    return draft_out(row)


@router.delete("/v0/inboxes/{inbox_id}/drafts/{draft_id}", status_code=204)
@router.delete("/v0/drafts/{draft_id}", status_code=204)
async def delete_draft(draft_id: str, request: Request, auth: AuthContext = Depends(require_auth), inbox_id: Optional[str] = None):
    auth.require("draft_delete")
    store = _store(request)
    with store.conn() as c:
        row = c.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
        if not row:
            raise_error(404, "not_found", "draft not found", code="draft_not_found")
        auth.assert_inbox(row["inbox_id"])
        c.execute("DELETE FROM drafts WHERE draft_id=?", (draft_id,))
    return None


@router.post("/v0/inboxes/{inbox_id}/drafts/{draft_id}/send", status_code=201)
async def send_draft(inbox_id: str, draft_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("draft_send")
    store = _store(request)
    inbox = _require_active_inbox(store, auth, unquote(inbox_id))
    with store.conn() as c:
        row = c.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
    if not row:
        raise_error(404, "not_found", "draft not found", code="draft_not_found")
    row = unseal_draft_row(row)
    to = json.loads(row["to_json"] or "[]")
    if not to:
        raise_error(422, "validation_error", "draft has no recipients", code="validation_error")
    limits = _send_limits(store, auth.user_id, inbox)
    try:
        store.check_send_quota(
            inbox["inbox_id"],
            [t.lower() for t in to],
            limits["daily_send_limit"],
            limits["daily_new_recipients"],
        )
    except QuotaError as e:
        raise_error(429, e.code, e.message, code=e.code)
    out = _persist_outbound(
        store,
        inbox=inbox,
        to=to,
        subject=row["subject"] or "",
        text=row["text"],
        html=row["html"],
        cc=json.loads(row["cc_json"] or "null"),
        bcc=json.loads(row["bcc_json"] or "null"),
        reply_to=json.loads(row["reply_to_json"] or "null"),
        attachments=json.loads(row["attachments_json"] or "[]"),
        in_reply_to=row["in_reply_to"],
        references=json.loads(row["references_json"] or "null"),
    )
    with store.conn() as c:
        c.execute(
            "UPDATE drafts SET send_status=?, updated_at=? WHERE draft_id=?",
            ("sent", utc_now(), draft_id),
        )
    return out


@router.get("/v0/drafts/{draft_id}/attachments/{attachment_id}")
@router.get("/v0/inboxes/{inbox_id}/drafts/{draft_id}/attachments/{attachment_id}")
@router.get("/v0/pods/{workspace_id}/drafts/{draft_id}/attachments/{attachment_id}")
async def draft_attachment(draft_id: str, attachment_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("draft_read")
    store = _store(request)
    with store.conn() as c:
        row = c.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
    if not row:
        raise_error(404, "not_found", "draft not found", code="draft_not_found")
    for att in json.loads(row["attachments_json"] or "[]"):
        if att.get("attachment_id") == attachment_id:
            base = request.app.state.public_base.rstrip("/")
            return {
                "attachment_id": attachment_id,
                "filename": att.get("filename") or "attachment",
                "content_type": att.get("content_type") or "application/octet-stream",
                "size": int(att.get("size") or 0),
                "download_url": f"{base}/v0/drafts/{draft_id}/attachments/{attachment_id}",
                "expires_at": None,
            }
    raise_error(404, "not_found", "attachment not found", code="attachment_not_found")
