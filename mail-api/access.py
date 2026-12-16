"""Shared ownership / scope checks for API routes.

Prefer these helpers over bare get_inbox() + assert_inbox(): org-level keys have
inbox_id=None, so assert_inbox alone does not prevent cross-tenant access.
"""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import unquote

from auth import AuthContext
from db import Store
from errors import raise_error
from serializers import get_inbox


def require_owned_inbox(
    store: Store,
    auth: AuthContext,
    inbox_id: str,
    *,
    require_active: bool = False,
) -> Any:
    """Return inbox row owned by auth.user_id (and within key inbox/pod scope)."""
    inbox_id = unquote(inbox_id)
    row = get_inbox(store, inbox_id)
    if not row or row["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    auth.assert_inbox(row["inbox_id"])
    if auth.workspace_id and row.get("workspace_id") and row["workspace_id"] != auth.workspace_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    if require_active and row["status"] == "deactivated":
        raise_error(
            403,
            "inbox_deactivated",
            "inbox is deactivated",
            code="inbox_deactivated",
        )
    return row


def require_owned_thread(
    store: Store,
    auth: AuthContext,
    thread_id: str,
    *,
    path_inbox_id: Optional[str] = None,
) -> tuple[Any, Any]:
    """Return (thread_row, inbox_row) if the thread belongs to auth.user_id."""
    with store.conn() as c:
        row = c.execute(
            "SELECT t.*, i.user_id AS _owner_user_id, i.status AS _inbox_status, "
            "i.workspace_id AS _inbox_workspace_id, i.email AS _inbox_email "
            "FROM threads t JOIN inboxes i ON i.inbox_id=t.inbox_id "
            "WHERE t.thread_id=?",
            (thread_id,),
        ).fetchone()
    if not row or row["_owner_user_id"] != auth.user_id:
        raise_error(404, "not_found", "thread not found", code="thread_not_found")
    if path_inbox_id and row["inbox_id"].lower() != unquote(path_inbox_id).lower():
        raise_error(404, "not_found", "thread not found", code="thread_not_found")
    auth.assert_inbox(row["inbox_id"])
    inbox = get_inbox(store, row["inbox_id"])
    if not inbox or inbox["user_id"] != auth.user_id:
        raise_error(404, "not_found", "thread not found", code="thread_not_found")
    return row, inbox


def require_owned_draft(
    store: Store,
    auth: AuthContext,
    draft_id: str,
    *,
    path_inbox_id: Optional[str] = None,
) -> tuple[Any, Any]:
    """Return (draft_row, inbox_row) owned by auth.user_id."""
    with store.conn() as c:
        row = c.execute(
            "SELECT d.*, i.user_id AS _owner_user_id FROM drafts d "
            "JOIN inboxes i ON i.inbox_id=d.inbox_id WHERE d.draft_id=?",
            (draft_id,),
        ).fetchone()
    if not row or row["_owner_user_id"] != auth.user_id:
        raise_error(404, "not_found", "draft not found", code="draft_not_found")
    if path_inbox_id and row["inbox_id"].lower() != unquote(path_inbox_id).lower():
        raise_error(404, "not_found", "draft not found", code="draft_not_found")
    auth.assert_inbox(row["inbox_id"])
    inbox = get_inbox(store, row["inbox_id"])
    if not inbox or inbox["user_id"] != auth.user_id:
        raise_error(404, "not_found", "draft not found", code="draft_not_found")
    return row, inbox
