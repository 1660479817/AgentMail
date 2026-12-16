"""Platform ops API under /v0/extensions/llmworld/ops — read-only v0 store views.

Auth: unrestricted API key whose user_id is in OPS_ORG_IDS.
"""

from __future__ import annotations

from typing import Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel

from auth import AuthContext, require_auth
from config import ops_org_ids
from errors import raise_error
from serializers import decode_page_token, encode_page_token, inbox_out
from services.plans import DEFAULT_PLAN, PLAN_LIMITS, VALID_PLANS, normalize_plan
from timeutil import utc_now

router = APIRouter(tags=["llmworld-ops"], prefix="/v0/extensions/llmworld/ops")


async def require_ops(auth: AuthContext = Depends(require_auth)) -> AuthContext:
    """Platform unrestricted key (no inbox/pod scope) + allowlisted organization."""
    if not auth.unrestricted or auth.inbox_id or auth.workspace_id:
        raise_error(
            403,
            "forbidden",
            "这是邮箱 Token，不能进运营台；请用平台运营 Token（无限制 API Key）",
            code="ops_mailbox_token",
        )
    if auth.user_id not in ops_org_ids():
        raise_error(
            403,
            "forbidden",
            "API key organization is not allowed for ops console",
            code="ops_org_forbidden",
        )
    return auth


def _store(request: Request):
    return request.app.state.store


def _key_scope(row) -> str:
    if row["inbox_id"]:
        return "inbox"
    if row["workspace_id"]:
        return "pod"
    return "org"


def _row_get(row, key, default=None):
    try:
        keys = row.keys()
    except Exception:
        return getattr(row, "get", lambda k, d=None: d)(key, default)
    if key not in keys:
        return default
    return row[key]


def _key_out(row) -> dict:
    return {
        "api_key_id": row["api_key_id"],
        "organization_id": row["user_id"],
        "pod_id": row["workspace_id"],
        "inbox_id": row["inbox_id"],
        "name": row["name"],
        "prefix": row["prefix"],
        "scope": _key_scope(row),
        "unrestricted": not row["permissions_json"],
        "enabled": bool(row["enabled"]),
        "expires_at": _row_get(row, "expires_at"),
        "created_at": _row_get(row, "created_at"),
    }


@router.get("/health")
async def ops_health(request: Request):
    return {
        "ok": True,
        "mode": "v0-store",
        "legacy_admin_loaded": False,
        "compat": "agentmail-v0-ops",
        "mailu": "up",
    }


@router.get("/search")
async def ops_search(
    request: Request,
    _: AuthContext = Depends(require_ops),
    q: str = Query(..., min_length=1),
    limit: int = Query(8, ge=1, le=20),
):
    """Global ops search across accounts, mailboxes, and API keys."""
    store = _store(request)
    term = f"%{q.strip()}%"
    with store.conn() as c:
        orgs = c.execute(
            "SELECT user_id, email, verified FROM users "
            "WHERE user_id LIKE ? OR IFNULL(email,'') LIKE ? "
            "ORDER BY created_at DESC LIMIT ?",
            (term, term, limit),
        ).fetchall()
        boxes = c.execute(
            "SELECT inbox_id, email, user_id, workspace_id, status FROM inboxes "
            "WHERE email LIKE ? OR inbox_id LIKE ? OR IFNULL(display_name,'') LIKE ? "
            "ORDER BY created_at DESC LIMIT ?",
            (term, term, term, limit),
        ).fetchall()
        keys = c.execute(
            "SELECT api_key_id, name, prefix, user_id, workspace_id, inbox_id, "
            "permissions_json, enabled, expires_at, created_at FROM api_keys "
            "WHERE name LIKE ? OR prefix LIKE ? OR api_key_id LIKE ? "
            "ORDER BY created_at DESC LIMIT ?",
            (term, term, term, limit),
        ).fetchall()
    return {
        "q": q.strip(),
        "organizations": [
            {
                "organization_id": r["user_id"],
                "email": r["email"],
                "verified": bool(r["verified"]),
                "href": f"/organizations/{r['user_id']}",
            }
            for r in orgs
        ],
        "inboxes": [
            {
                "inbox_id": r["inbox_id"],
                "email": r["email"],
                "organization_id": r["user_id"],
                "pod_id": r["workspace_id"],
                "status": r["status"] or "active",
                "href": f"/organizations/{r['user_id']}",
            }
            for r in boxes
        ],
        "api_keys": [
            {
                **_key_out(r),
                "href": f"/organizations/{r['user_id']}",
            }
            for r in keys
        ],
    }


@router.get("/stats/overview")
async def stats_overview(request: Request, _: AuthContext = Depends(require_ops)):
    store = _store(request)
    today = utc_now()[:10]
    with store.conn() as c:
        orgs = c.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        inboxes = c.execute("SELECT COUNT(*) AS n FROM inboxes").fetchone()["n"]
        inboxes_active = c.execute(
            "SELECT COUNT(*) AS n FROM inboxes WHERE status IS NULL OR status='active'"
        ).fetchone()["n"]
        keys = c.execute("SELECT COUNT(*) AS n FROM api_keys").fetchone()["n"]
        keys_enabled = c.execute(
            "SELECT COUNT(*) AS n FROM api_keys WHERE enabled=1"
        ).fetchone()["n"]
        messages_today = c.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE substr(created_at,1,10)=?",
            (today,),
        ).fetchone()["n"]
        pods = c.execute("SELECT COUNT(*) AS n FROM workspaces").fetchone()["n"]
    return {
        "ok": True,
        "organizations": orgs,
        "pods": pods,
        "domains": 0,  # custom domains stubbed
        "inboxes": inboxes,
        "inboxes_active": inboxes_active,
        "api_keys": keys,
        "api_keys_enabled": keys_enabled,
        "messages_today": messages_today,
        "day": today,
    }


@router.get("/organizations")
async def list_organizations(
    request: Request,
    _: AuthContext = Depends(require_ops),
    limit: int = Query(50, ge=1, le=200),
    page_token: Optional[str] = None,
    q: Optional[str] = None,
    has_contact: Optional[bool] = Query(
        None,
        description="If true, only orgs with a bound human/contact email; if false, only unbound",
    ),
):
    offset = decode_page_token(page_token)
    store = _store(request)
    with store.conn() as c:
        sql = "SELECT * FROM users WHERE 1=1"
        args: list = []
        if q:
            sql += " AND (user_id LIKE ? OR IFNULL(email,'') LIKE ?)"
            args.extend([f"%{q}%", f"%{q}%"])
        if has_contact is True:
            sql += " AND IFNULL(TRIM(email),'') != ''"
        elif has_contact is False:
            sql += " AND IFNULL(TRIM(email),'') = ''"
        total = c.execute(f"SELECT COUNT(*) AS n FROM ({sql})", args).fetchone()["n"]
        rows = c.execute(
            sql + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
            args + [limit, offset],
        ).fetchall()
        out = []
        for r in rows:
            inbox_rows = c.execute(
                "SELECT email FROM inboxes WHERE user_id=? ORDER BY created_at ASC LIMIT 3",
                (r["user_id"],),
            ).fetchall()
            n = c.execute(
                "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?",
                (r["user_id"],),
            ).fetchone()["n"]
            st = c.execute(
                "SELECT max_inboxes FROM user_settings WHERE user_id=?",
                (r["user_id"],),
            ).fetchone()
            email = r["email"]
            max_inboxes = st["max_inboxes"] if st else None
            sample = [x["email"] for x in inbox_rows]
            out.append(
                {
                    "organization_id": r["user_id"],
                    "verified": bool(r["verified"]),
                    "email": email,
                    "human_email": email,  # ops UI: contact email used for OTP / provision
                    "sample_inboxes": sample,
                    "plan": _row_get(r, "plan") or "default",
                    "points": int(_row_get(r, "points") or 0),
                    "max_inboxes": max_inboxes,
                    "inbox_count": n,
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
    return {
        "count": total,
        "limit": limit,
        "next_page_token": encode_page_token(offset, total, limit),
        "organizations": out,
    }


@router.get("/organizations/{user_id}")
async def get_organization(
    user_id: str,
    request: Request,
    _: AuthContext = Depends(require_ops),
):
    store = _store(request)
    with store.conn() as c:
        r = c.execute(
            "SELECT * FROM users WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if not r:
            raise_error(404, "not_found", "organization not found", code="org_not_found")
        pods_raw = c.execute(
            "SELECT workspace_id,name,client_id,created_at FROM workspaces WHERE user_id=? ORDER BY created_at",
            (user_id,),
        ).fetchall()
        pods = []
        for p in pods_raw:
            inbox_n = c.execute(
                "SELECT COUNT(*) AS n FROM inboxes WHERE workspace_id=?",
                (p["workspace_id"],),
            ).fetchone()["n"]
            key_n = c.execute(
                "SELECT COUNT(*) AS n FROM api_keys WHERE workspace_id=?",
                (p["workspace_id"],),
            ).fetchone()["n"]
            pods.append(
                {
                    "pod_id": p["workspace_id"],
                    "name": p["name"],
                    "client_id": p["client_id"],
                    "inbox_count": inbox_n,
                    "api_key_count": key_n,
                    "created_at": p["created_at"],
                }
            )
        inbox_rows = c.execute(
            "SELECT * FROM inboxes WHERE user_id=? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
        key_rows = c.execute(
            "SELECT api_key_id,user_id,workspace_id,inbox_id,name,prefix,"
            "permissions_json,enabled,expires_at,created_at FROM api_keys "
            "WHERE user_id=? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    settings = store.get_user_settings(user_id)
    links = store.list_user_links(user_id)
    inboxes = [
        inbox_out(row) | {"organization_id": row["user_id"]} for row in inbox_rows
    ]
    api_keys = [_key_out(row) for row in key_rows]
    email = r["email"]
    max_inboxes = settings.get("max_inboxes")
    return {
        "organization_id": r["user_id"],
        "verified": bool(r["verified"]),
        "email": email,
        "human_email": email,  # ops UI: contact email used for OTP
        "plan": _row_get(r, "plan") or "default",
        "points": int(_row_get(r, "points") or 0),
        "max_inboxes": max_inboxes,
        "mail_domain": "llmworld.net",  # platform domain only; custom domains not enabled
        "settings": {
            k: settings.get(k)
            for k in (
                "message_retention_days",
                "storage_quota_bytes",
                "attachment_max_bytes",
                "daily_send_limit",
                "daily_new_recipients_limit",
                "max_inboxes",
            )
        },
        "links": links,
        "inbox_count": len(inboxes),
        "api_key_count": len(api_keys),
        "pods": pods,
        "inboxes": inboxes,
        "api_keys": api_keys,
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


class PlanBody(BaseModel):
    plan: str


@router.get("/plans")
async def list_plans(_: AuthContext = Depends(require_ops)):
    """Product plans: default (signup) + pro + vip; custom freezes numbers."""
    return {
        "plans": PLAN_LIMITS,
        "valid": sorted(VALID_PLANS),
        "default": DEFAULT_PLAN,
        "aliases": {"free": "default", "standard": "default", "business": "pro"},
        "notes": {
            "vip": "unlimited mailboxes (max_inboxes=-1); daily_send_limit=0 and storage_quota_bytes=0 mean unlimited",
        },
    }


@router.patch("/organizations/{user_id}/plan")
async def set_organization_plan(
    user_id: str,
    body: PlanBody,
    request: Request,
    _: AuthContext = Depends(require_ops),
):
    store = _store(request)
    try:
        plan = normalize_plan(body.plan)
    except KeyError:
        raise_error(
            422,
            "validation_error",
            f"plan must be one of {sorted(VALID_PLANS)} "
            f"(aliases: free/standard→default, business→pro; vip=unlimited)",
            code="invalid_plan",
        )
    with store.conn() as c:
        row = c.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,)).fetchone()
    if not row:
        raise_error(404, "not_found", "organization not found", code="org_not_found")
    try:
        applied = store.apply_plan(user_id, plan)
    except ValueError as e:
        raise_error(422, "validation_error", str(e), code="invalid_plan")
    return {
        "organization_id": user_id,
        "plan": applied["plan"],
        "settings": applied["settings"],
        "updated_at": utc_now(),
    }


@router.get("/inboxes")
async def list_inboxes(
    request: Request,
    _: AuthContext = Depends(require_ops),
    limit: int = Query(50, ge=1, le=200),
    page_token: Optional[str] = None,
    q: Optional[str] = None,
    user_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    status: Optional[str] = None,
):
    offset = decode_page_token(page_token)
    store = _store(request)
    with store.conn() as c:
        sql = "SELECT * FROM inboxes WHERE 1=1"
        args: list = []
        if user_id:
            sql += " AND user_id=?"
            args.append(user_id)
        if workspace_id:
            sql += " AND workspace_id=?"
            args.append(workspace_id)
        if status:
            sql += " AND status=?"
            args.append(status)
        if q:
            sql += " AND (email LIKE ? OR inbox_id LIKE ? OR IFNULL(display_name,'') LIKE ?)"
            args.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
        total = c.execute(f"SELECT COUNT(*) AS n FROM ({sql})", args).fetchone()["n"]
        rows = c.execute(
            sql + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
            args + [limit, offset],
        ).fetchall()
        org_ids = {r["user_id"] for r in rows}
        human_by_org: dict[str, Optional[str]] = {}
        for oid in org_ids:
            org = c.execute(
                "SELECT email FROM users WHERE user_id=?",
                (oid,),
            ).fetchone()
            human_by_org[oid] = org["email"] if org else None
    return {
        "count": total,
        "limit": limit,
        "next_page_token": encode_page_token(offset, total, limit),
        "inboxes": [
            inbox_out(r)
            | {
                "organization_id": r["user_id"],
                "human_email": human_by_org.get(r["user_id"]),
            }
            for r in rows
        ],
    }


@router.get("/inboxes/{inbox_id}")
async def get_inbox_ops(
    inbox_id: str,
    request: Request,
    _: AuthContext = Depends(require_ops),
):
    store = _store(request)
    iid = unquote(inbox_id)
    with store.conn() as c:
        r = c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE OR email=? COLLATE NOCASE",
            (iid, iid),
        ).fetchone()
        if not r:
            raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
        msg_n = c.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE inbox_id=? COLLATE NOCASE",
            (r["inbox_id"],),
        ).fetchone()["n"]
        key_n = c.execute(
            "SELECT COUNT(*) AS n FROM api_keys WHERE inbox_id=? COLLATE NOCASE",
            (r["inbox_id"],),
        ).fetchone()["n"]
        org = c.execute(
            "SELECT email FROM users WHERE user_id=?",
            (r["user_id"],),
        ).fetchone()
    out = inbox_out(r)
    out["organization_id"] = r["user_id"]
    out["human_email"] = org["email"] if org else None
    out["message_count"] = msg_n
    out["api_key_count"] = key_n
    return out


@router.get("/api-keys")
async def list_api_keys_ops(
    request: Request,
    _: AuthContext = Depends(require_ops),
    limit: int = Query(50, ge=1, le=200),
    page_token: Optional[str] = None,
    q: Optional[str] = None,
    user_id: Optional[str] = None,
    scope: Optional[str] = Query(None, pattern="^(org|pod|inbox)$"),
):
    offset = decode_page_token(page_token)
    store = _store(request)
    with store.conn() as c:
        sql = (
            "SELECT api_key_id,user_id,workspace_id,inbox_id,name,prefix,"
            "permissions_json,enabled,expires_at,created_at FROM api_keys WHERE 1=1"
        )
        args: list = []
        if user_id:
            sql += " AND user_id=?"
            args.append(user_id)
        if scope == "org":
            sql += " AND inbox_id IS NULL AND workspace_id IS NULL"
        elif scope == "pod":
            sql += " AND workspace_id IS NOT NULL AND inbox_id IS NULL"
        elif scope == "inbox":
            sql += " AND inbox_id IS NOT NULL"
        if q:
            sql += " AND (name LIKE ? OR prefix LIKE ? OR api_key_id LIKE ?)"
            args.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
        total = c.execute(f"SELECT COUNT(*) AS n FROM ({sql})", args).fetchone()["n"]
        rows = c.execute(
            sql + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
            args + [limit, offset],
        ).fetchall()
    return {
        "count": total,
        "limit": limit,
        "next_page_token": encode_page_token(offset, total, limit),
        "api_keys": [_key_out(r) for r in rows],
    }

@router.get("/retired-addresses")
async def ops_list_retired(
    request: Request,
    _: AuthContext = Depends(require_ops),
    limit: int = Query(50, ge=1, le=200),
):
    store = _store(request)
    with store.conn() as c:
        rows = c.execute(
            "SELECT address,retired_at,reason FROM retired_addresses ORDER BY retired_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return {
        "count": len(rows),
        "retired_addresses": [
            {"address": r["address"], "retired_at": r["retired_at"], "reason": r["reason"]}
            for r in rows
        ],
    }


@router.post("/retired-addresses/{address}/unretire")
async def ops_unretire_address(
    address: str,
    request: Request,
    _: AuthContext = Depends(require_ops),
):
    """Ops-only: clear retirement so the address may be recreated. Does not recreate the inbox."""
    address = unquote(address).strip().lower()
    store = _store(request)
    with store.conn() as c:
        row = c.execute(
            "SELECT address,retired_at,reason FROM retired_addresses WHERE address=? COLLATE NOCASE",
            (address,),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "address is not retired", code="not_retired")
        c.execute("DELETE FROM retired_addresses WHERE address=? COLLATE NOCASE", (address,))
    return {
        "ok": True,
        "address": address,
        "was": {"retired_at": row["retired_at"], "reason": row["reason"]},
        "note": "Address cleared from retired_addresses; recreate via POST /v0/inboxes if needed.",
    }


@router.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def ops_not_found(full_path: str):
    return Response(
        content='{"name":"not_found","message":"ops path not found","code":"ops_not_found"}',
        status_code=404,
        media_type="application/json",
    )
