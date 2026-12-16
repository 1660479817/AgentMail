from __future__ import annotations

import json
import secrets
import sqlite3
from typing import Any, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from auth import AuthContext, mint_token, require_auth
from config import MAIL_DOMAIN
from db import Store
from errors import raise_error
from serializers import (
    decode_page_token,
    encode_page_token,
    get_inbox,
    inbox_out,
)
from services.mail_policy import validate_local_part
from timeutil import new_id, utc_now

router = APIRouter(tags=["inboxes"])


class CreateInboxBody(BaseModel):
    username: Optional[str] = None
    domain: Optional[str] = None
    display_name: Optional[str] = None
    client_id: Optional[str] = None
    status: Optional[str] = None
    deactivate_at: Optional[str] = None
    signature: Optional[dict[str, Any]] = None
    metadata: Optional[dict[str, Any]] = None


class UpdateInboxBody(BaseModel):
    display_name: Optional[str] = None
    status: Optional[str] = None
    deactivate_at: Optional[Any] = None
    signature: Optional[Any] = None
    metadata: Optional[Any] = None


def _store(request: Request) -> Store:
    return request.app.state.store


@router.get("/v0/inboxes")
async def list_inboxes(
    request: Request,
    limit: int = 50,
    page_token: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("inbox_read")
    store = _store(request)
    offset = decode_page_token(page_token)
    limit = max(1, min(limit, 100))
    with store.conn() as c:
        q = "SELECT * FROM inboxes WHERE user_id=?"
        args: list[Any] = [auth.user_id]
        if auth.workspace_id:
            q += " AND workspace_id=?"
            args.append(auth.workspace_id)
        if auth.inbox_id:
            q += " AND inbox_id=? COLLATE NOCASE"
            args.append(auth.inbox_id)
        total = c.execute(f"SELECT COUNT(*) AS n FROM ({q})", args).fetchone()["n"]
        rows = c.execute(
            q + " ORDER BY created_at DESC LIMIT ? OFFSET ?", (*args, limit, offset)
        ).fetchall()
    return {
        "count": total,
        "limit": limit,
        "next_page_token": encode_page_token(offset, total, limit),
        "inboxes": [inbox_out(r) for r in rows],
    }


@router.get("/v0/inboxes/search")
async def search_inboxes(
    request: Request,
    q: str = "",
    limit: int = 50,
    page_token: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("inbox_read")
    store = _store(request)
    offset = decode_page_token(page_token)
    like = f"%{q}%"
    with store.conn() as c:
        q_sql = "SELECT * FROM inboxes WHERE user_id=? AND (email LIKE ? OR display_name LIKE ?)"
        args: list[Any] = [auth.user_id, like, like]
        if auth.workspace_id:
            q_sql += " AND workspace_id=?"
            args.append(auth.workspace_id)
        if auth.inbox_id:
            q_sql += " AND inbox_id=? COLLATE NOCASE"
            args.append(auth.inbox_id)
        total = c.execute(f"SELECT COUNT(*) AS n FROM ({q_sql})", args).fetchone()["n"]
        rows = c.execute(
            q_sql + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (*args, limit, offset),
        ).fetchall()
    return {
        "count": total,
        "limit": limit,
        "next_page_token": encode_page_token(offset, total, limit),
        "inboxes": [inbox_out(r) for r in rows],
    }


@router.post("/v0/inboxes", status_code=201)
async def create_inbox(
    body: CreateInboxBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("inbox_create")
    if auth.inbox_id:
        raise_error(403, "forbidden", "inbox-scoped key cannot create inboxes", code="forbidden")
    store = _store(request)
    domain = (body.domain or MAIL_DOMAIN).lower()
    if domain != MAIL_DOMAIN.lower():
        raise_error(
            501,
            "not_implemented",
            f"custom domains stubbed; only platform domain @{MAIL_DOMAIN} is allowed",
            code="domains_stub",
        )
    username = (body.username or f"agent-{secrets.token_hex(4)}").lower()
    local_err = validate_local_part(username)
    if local_err:
        raise_error(
            422,
            "validation_error",
            "invalid or reserved username / local_part",
            code=local_err,
        )
    email = f"{username}@{domain}"
    settings = store.get_user_settings(auth.user_id)
    max_inboxes = int(settings.get("max_inboxes") or 0)
    workspace_id = auth.workspace_id or store.default_pod_id(auth.user_id)
    now = utc_now()
    status = body.status or "active"
    # IMAP/Mailu password = API key used to create (AgentMail model)
    auth_header = request.headers.get("authorization") or ""
    password = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else ""
    if not password:
        raise_error(401, "unauthorized", "bearer token required to provision mailbox", code="unauthorized")

    from services.inbox_quota import default_allocation

    # Count and insert share one write transaction so a concurrent create cannot
    # pass the cap check and then insert. Unique email/inbox_id races become 409.
    try:
        with store.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM retired_addresses WHERE address=? COLLATE NOCASE", (email,)).fetchone():
                raise_error(409, "conflict", "address is retired", code="address_retired")
            if c.execute("SELECT 1 FROM inboxes WHERE email=? COLLATE NOCASE", (email,)).fetchone():
                raise_error(409, "conflict", "inbox already exists", code="inbox_exists")
            if body.client_id:
                existing = c.execute(
                    "SELECT * FROM inboxes WHERE user_id=? AND client_id=?",
                    (auth.user_id, body.client_id),
                ).fetchone()
                if existing:
                    return inbox_out(existing)
            inbox_count = c.execute(
                "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?",
                (auth.user_id,),
            ).fetchone()["n"]
            if max_inboxes >= 0 and inbox_count >= max_inboxes:
                raise_error(
                    403,
                    "limit_exceeded",
                    f"max inboxes reached ({inbox_count}/{max_inboxes})",
                    code="max_inboxes_exceeded",
                    fix="Delete an inbox or ask ops to raise user_settings.max_inboxes",
                )
            alloc = default_allocation(store, auth.user_id)
            c.execute(
                "INSERT INTO inboxes(inbox_id,user_id,workspace_id,email,display_name,client_id,status,"
                "deactivate_at,signature_json,metadata_json,daily_send_limit,storage_quota_bytes,"
                "created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    email,
                    auth.user_id,
                    workspace_id,
                    email,
                    body.display_name,
                    body.client_id,
                    status,
                    body.deactivate_at,
                    json.dumps(body.signature) if body.signature is not None else None,
                    json.dumps(body.metadata or {}),
                    alloc["daily_send_limit"],
                    alloc["storage_quota_bytes"],
                    now,
                    now,
                ),
            )
            row = c.execute("SELECT * FROM inboxes WHERE inbox_id=?", (email,)).fetchone()
    except sqlite3.IntegrityError:
        raise_error(409, "conflict", "inbox already exists", code="inbox_exists")

    store.upsert_user_link(
        user_id=auth.user_id,
        link_type="inbox",
        target_id=email,
        workspace_id=workspace_id,
    )

    try:
        from services.mailu_client import MailuError, provision_mailbox

        provision_mailbox(email, password)
        store.set_inbox_secret(email, password)
    except MailuError as e:
        with store.conn() as c:
            c.execute("DELETE FROM inboxes WHERE inbox_id=?", (email,))
        raise_error(502, "mailu_error", f"mailbox provision failed: {e.message}", code="mailu_error")
    except RuntimeError as e:
        with store.conn() as c:
            c.execute("DELETE FROM inboxes WHERE inbox_id=?", (email,))
        raise_error(503, "mailu_unconfigured", str(e), code="mailu_unconfigured")

    return inbox_out(row)


@router.get("/v0/inboxes/{inbox_id}")
async def get_inbox_route(
    inbox_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("inbox_read")
    inbox_id = unquote(inbox_id)
    auth.assert_inbox(inbox_id)
    row = get_inbox(_store(request), inbox_id)
    if not row or row["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    return inbox_out(row)


@router.patch("/v0/inboxes/{inbox_id}")
async def update_inbox(
    inbox_id: str,
    body: UpdateInboxBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("inbox_update")
    inbox_id = unquote(inbox_id)
    auth.assert_inbox(inbox_id)
    store = _store(request)
    row = get_inbox(store, inbox_id)
    if not row or row["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    if body.display_name is None and body.status is None and body.deactivate_at is None and body.signature is None and body.metadata is None:
        raise_error(400, "validation_error", "at least one field required", code="validation_error")
    meta = json.loads(row["metadata_json"] or "{}")
    if isinstance(body.metadata, dict):
        for k, v in body.metadata.items():
            if v is None:
                meta.pop(k, None)
            else:
                meta[k] = v
    elif body.metadata is None and "metadata" in body.model_fields_set:
        meta = {}
    sig = row["signature_json"]
    if "signature" in body.model_fields_set:
        sig = None if body.signature is None else json.dumps(body.signature)
    now = utc_now()
    with store.conn() as c:
        c.execute(
            "UPDATE inboxes SET display_name=?, status=?, deactivate_at=?, signature_json=?, metadata_json=?, updated_at=? "
            "WHERE inbox_id=?",
            (
                body.display_name if body.display_name is not None else row["display_name"],
                body.status if body.status is not None else row["status"],
                body.deactivate_at if "deactivate_at" in body.model_fields_set else row["deactivate_at"],
                sig,
                json.dumps(meta),
                now,
                row["inbox_id"],
            ),
        )
        out = c.execute("SELECT * FROM inboxes WHERE inbox_id=?", (row["inbox_id"],)).fetchone()
    return inbox_out(out)


@router.delete("/v0/inboxes/{inbox_id}")
async def delete_inbox(
    inbox_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
    confirm_token: Optional[str] = None,
):
    """Two-step delete: first call returns confirm_token; second call with token retires forever."""
    auth.require("inbox_delete")
    inbox_id = unquote(inbox_id)
    auth.assert_inbox(inbox_id)
    store = _store(request)
    row = get_inbox(store, inbox_id)
    if not row or row["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")

    # Step 1: issue confirm token (no data deleted yet).
    if not confirm_token:
        token = secrets.token_urlsafe(24)
        now = utc_now()
        # 10 minutes
        from datetime import datetime, timedelta, timezone

        try:
            exp = (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            exp = now
        with store.conn() as c:
            c.execute("DELETE FROM pending_deletes WHERE inbox_id=? AND user_id=?", (row["inbox_id"], auth.user_id))
            c.execute(
                "INSERT INTO pending_deletes(token,inbox_id,user_id,expires_at,created_at) VALUES(?,?,?,?,?)",
                (token, row["inbox_id"], auth.user_id, exp, now),
            )
        return {
            "inbox_id": row["inbox_id"],
            "email": row["email"],
            "confirm_token": token,
            "expires_at": exp,
            "warning": (
                "Confirming permanently deletes this inbox (messages, threads, drafts, "
                "attachments, and API keys) and retires the address; it cannot be recreated."
            ),
            "confirm": f"DELETE /v0/inboxes/{row['inbox_id']}?confirm_token={token}",
        }

    # Step 2: validate token and permanently delete + retire.
    now = utc_now()
    with store.conn() as c:
        pend = c.execute(
            "SELECT * FROM pending_deletes WHERE token=? AND inbox_id=? COLLATE NOCASE AND user_id=?",
            (confirm_token, row["inbox_id"], auth.user_id),
        ).fetchone()
        if not pend:
            raise_error(
                400,
                "validation_error",
                "invalid or expired confirm_token; request a new one with DELETE without confirm_token",
                code="confirm_token_invalid",
            )
        if pend["expires_at"] and str(pend["expires_at"]) < now:
            c.execute("DELETE FROM pending_deletes WHERE token=?", (confirm_token,))
            raise_error(
                400,
                "validation_error",
                "confirm_token expired; request a new one",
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
    from services.inbox_lifecycle import purge_inbox_data

    purge_inbox_data(store, row["inbox_id"])
    try:
        from services.mailu_client import deprovision_mailbox

        deprovision_mailbox(row["email"])
    except Exception:
        pass
    return Response(status_code=204)


class CreateInboxKeyBody(BaseModel):
    name: str = Field(..., min_length=1)
    permissions: Optional[dict[str, bool]] = None


@router.get("/v0/inboxes/{inbox_id}/api-keys")
async def list_inbox_keys(inbox_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("api_key_read")
    inbox_id = unquote(inbox_id)
    auth.assert_inbox(inbox_id)
    keys = [k for k in _store(request).list_api_keys(auth.user_id) if (k.get("inbox_id") or "").lower() == inbox_id.lower()]
    return {"count": len(keys), "api_keys": keys}


@router.post("/v0/inboxes/{inbox_id}/api-keys", status_code=201)
async def create_inbox_key(
    inbox_id: str,
    body: CreateInboxKeyBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("api_key_create")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    row = get_inbox(store, inbox_id)
    if not row or row["user_id"] != auth.user_id:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    raw, th, prefix = mint_token()
    meta = store.create_api_key(
        user_id=auth.user_id,
        name=body.name,
        token_hash=th,
        prefix=prefix,
        workspace_id=row["workspace_id"],
        inbox_id=row["inbox_id"],
        permissions=body.permissions,
    )
    return {**meta, "api_key": raw}


@router.patch("/v0/inboxes/{inbox_id}/api-keys/{api_key_id}")
@router.delete("/v0/inboxes/{inbox_id}/api-keys/{api_key_id}", status_code=204)
async def mutate_inbox_key(
    inbox_id: str,
    api_key_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    if request.method == "PATCH":
        auth.require("api_key_update")
    else:
        auth.require("api_key_delete")
    store = _store(request)
    with store.conn() as c:
        if request.method == "DELETE":
            c.execute(
                "DELETE FROM api_keys WHERE api_key_id=? AND user_id=?",
                (api_key_id, auth.user_id),
            )
            return None
        return {"api_key_id": api_key_id, "updated": True}


@router.post("/v0/inboxes/{inbox_id}/authorize")
async def authorize_inbox(inbox_id: str, auth: AuthContext = Depends(require_auth)):
    auth.require("app_connect")
    return {
        "inbox_id": unquote(inbox_id),
        "api_key_id": auth.api_key_id,
        "authorized": True,
        "instructions": "authorized",
    }
