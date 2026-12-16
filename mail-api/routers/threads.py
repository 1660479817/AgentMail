from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from access import require_owned_inbox, require_owned_thread
from auth import AuthContext, require_auth
from errors import raise_error
from serializers import (
    message_out,
    slice_by_page_token,
    thread_out,
)
from services.retention import retention_cutoff_for_user, within_retention
from timeutil import utc_now

router = APIRouter(tags=["threads"])


class UpdateThreadBody(BaseModel):
    add_labels: Optional[list[str]] = None
    remove_labels: Optional[list[str]] = None


def _store(request: Request):
    return request.app.state.store


def _list_threads(store, auth, *, inbox_id: Optional[str] = None, workspace_id: Optional[str] = None, q: Optional[str] = None, limit=50, page_token=None):
    cutoff = retention_cutoff_for_user(store, auth.user_id)
    with store.conn() as c:
        sql = (
            "SELECT t.* FROM threads t JOIN inboxes i ON i.inbox_id=t.inbox_id "
            "WHERE i.user_id=? AND COALESCE(t.timestamp, t.updated_at) >= ?"
        )
        args = [auth.user_id, cutoff]
        if inbox_id:
            sql += " AND t.inbox_id=? COLLATE NOCASE"
            args.append(inbox_id)
        if workspace_id or auth.workspace_id:
            sql += " AND i.workspace_id=?"
            args.append(workspace_id or auth.workspace_id)
        if auth.inbox_id:
            sql += " AND t.inbox_id=? COLLATE NOCASE"
            args.append(auth.inbox_id)
        if q:
            sql += " AND (t.subject LIKE ? OR t.preview LIKE ?)"
            args.extend([f"%{q}%", f"%{q}%"])
        rows = c.execute(
            sql + " ORDER BY COALESCE(t.timestamp, t.updated_at) DESC, t.thread_id DESC LIMIT 500",
            args,
        ).fetchall()
    page, nxt, total = slice_by_page_token(
        rows,
        limit=limit,
        page_token=page_token,
        ts_key="timestamp",
        id_key="thread_id",
    )
    return {
        "count": total,
        "limit": max(1, min(int(limit or 50), 100)),
        "next_page_token": nxt,
        "threads": [thread_out(r, []) for r in page],
    }


@router.get("/v0/threads")
@router.get("/v0/inboxes/{inbox_id}/threads")
@router.get("/v0/pods/{workspace_id}/threads")
async def list_threads(
    request: Request,
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    limit: int = 50,
    page_token: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    store = _store(request)
    if inbox_id:
        inbox_id = require_owned_inbox(store, auth, inbox_id)["inbox_id"]
    if workspace_id:
        auth.assert_pod(workspace_id)
    return _list_threads(store, auth, inbox_id=inbox_id, workspace_id=workspace_id, limit=limit, page_token=page_token)


@router.get("/v0/threads/search")
@router.get("/v0/inboxes/{inbox_id}/threads/search")
@router.get("/v0/pods/{workspace_id}/threads/search")
async def search_threads(
    request: Request,
    q: str = "",
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    limit: int = 50,
    page_token: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    store = _store(request)
    if inbox_id:
        inbox_id = require_owned_inbox(store, auth, inbox_id)["inbox_id"]
    if workspace_id:
        auth.assert_pod(workspace_id)
    return _list_threads(store, auth, inbox_id=inbox_id, workspace_id=workspace_id, q=q, limit=limit, page_token=page_token)


@router.get("/v0/threads/{thread_id}")
@router.get("/v0/inboxes/{inbox_id}/threads/{thread_id}")
@router.get("/v0/pods/{workspace_id}/threads/{thread_id}")
async def get_thread(
    thread_id: str,
    request: Request,
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    store = _store(request)
    row, inbox = require_owned_thread(store, auth, thread_id, path_inbox_id=inbox_id)
    with store.conn() as c:
        msgs = c.execute(
            "SELECT * FROM messages WHERE thread_id=? ORDER BY timestamp ASC", (thread_id,)
        ).fetchall()
    cutoff = retention_cutoff_for_user(store, inbox["user_id"])
    if cutoff:
        msgs = [m for m in msgs if within_retention(m["timestamp"], cutoff)]
        if not msgs and row["timestamp"] and not within_retention(row["timestamp"], cutoff):
            raise_error(404, "not_found", "thread not found", code="thread_not_found")
    return thread_out(row, [message_out(m) for m in msgs])


@router.patch("/v0/threads/{thread_id}")
@router.patch("/v0/inboxes/{inbox_id}/threads/{thread_id}")
@router.patch("/v0/pods/{workspace_id}/threads/{thread_id}")
async def update_thread(
    thread_id: str,
    body: UpdateThreadBody,
    request: Request,
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_update")
    store = _store(request)
    require_owned_thread(store, auth, thread_id, path_inbox_id=inbox_id)
    with store.conn() as c:
        row = c.execute("SELECT * FROM threads WHERE thread_id=?", (thread_id,)).fetchone()
        if not row:
            raise_error(404, "not_found", "thread not found", code="thread_not_found")
        labs = set(json.loads(row["labels_json"] or "[]"))
        for x in body.add_labels or []:
            labs.add(x)
        for x in body.remove_labels or []:
            labs.discard(x)
        c.execute(
            "UPDATE threads SET labels_json=?, updated_at=? WHERE thread_id=?",
            (json.dumps(sorted(labs)), utc_now(), thread_id),
        )
        row = c.execute("SELECT * FROM threads WHERE thread_id=?", (thread_id,)).fetchone()
    return thread_out(row, [])


@router.delete("/v0/threads/{thread_id}", status_code=204)
@router.delete("/v0/inboxes/{inbox_id}/threads/{thread_id}", status_code=204)
@router.delete("/v0/pods/{workspace_id}/threads/{thread_id}", status_code=204)
async def delete_thread(
    thread_id: str,
    request: Request,
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_delete")
    store = _store(request)
    require_owned_thread(store, auth, thread_id, path_inbox_id=inbox_id)
    with store.conn() as c:
        c.execute("DELETE FROM messages WHERE thread_id=?", (thread_id,))
        c.execute("DELETE FROM threads WHERE thread_id=?", (thread_id,))
    return None


@router.get("/v0/threads/{thread_id}/attachments/{attachment_id}")
@router.get("/v0/inboxes/{inbox_id}/threads/{thread_id}/attachments/{attachment_id}")
@router.get("/v0/pods/{workspace_id}/threads/{thread_id}/attachments/{attachment_id}")
async def thread_attachment(
    thread_id: str,
    attachment_id: str,
    request: Request,
    inbox_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    store = _store(request)
    _thr, inbox = require_owned_thread(store, auth, thread_id, path_inbox_id=inbox_id)
    cutoff = retention_cutoff_for_user(store, inbox["user_id"])
    with store.conn() as c:
        rows = c.execute(
            "SELECT attachments_json, timestamp FROM messages WHERE thread_id=? AND timestamp>=?",
            (thread_id, cutoff),
        ).fetchall()
    for r in rows:
        for att in json.loads(r["attachments_json"] or "[]"):
            if att.get("attachment_id") == attachment_id:
                base = request.app.state.public_base.rstrip("/")
                return {
                    "attachment_id": attachment_id,
                    "filename": att.get("filename") or "attachment",
                    "content_type": att.get("content_type") or "application/octet-stream",
                    "size": int(att.get("size") or 0),
                    "download_url": f"{base}/v0/threads/{thread_id}/attachments/{attachment_id}",
                    "expires_at": None,
                }
    raise_error(404, "not_found", "attachment not found", code="attachment_not_found")
