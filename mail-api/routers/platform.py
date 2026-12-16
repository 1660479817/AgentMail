from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from auth import AuthContext, mint_token, require_auth
from config import ENV, MAIL_DOMAIN, PUBLIC_BASE
from errors import raise_error
from serializers import decode_page_token, encode_page_token, get_inbox, inbox_out, page_envelope
from timeutil import new_id, parse_utc, utc_after, utc_now

OTP_TTL_HOURS = 24
OTP_MAX_ATTEMPTS = 10

router = APIRouter()


def _store(request: Request):
    return request.app.state.store


# ---- auth / org / agent ----
@router.get("/v0/auth/me")
async def whoami(request: Request, auth: AuthContext = Depends(require_auth)):
    from services.imap_gate import imap_permissions_ok, missing_imap_permissions

    if auth.inbox_id:
        scope_type, scope_id = "inbox", auth.inbox_id
    elif auth.workspace_id:
        scope_type, scope_id = "pod", auth.workspace_id
    else:
        scope_type, scope_id = "organization", auth.user_id
    store = _store(request)
    settings = store.get_user_settings(auth.user_id)
    with store.conn() as c:
        org = c.execute("SELECT plan, verified FROM users WHERE user_id=?", (auth.user_id,)).fetchone()
        inbox_count = c.execute(
            "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?", (auth.user_id,)
        ).fetchone()["n"]
    return {
        "scope_type": scope_type,
        "scope_id": scope_id,
        "api_key_id": auth.api_key_id,
        "organization_id": auth.user_id,
        "pod_id": auth.workspace_id,
        "inbox_id": auth.inbox_id,
        "name": auth.name,
        "permissions": auth.permissions,
        "plan": (org["plan"] if org and "plan" in org.keys() and org["plan"] else "default"),
        "verified": bool(org["verified"]) if org else False,
        "inbox_count": inbox_count,
        "max_inboxes": settings.get("max_inboxes"),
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
        "imap": {
            "allowed": imap_permissions_ok(auth.permissions),
            "missing_permissions": missing_imap_permissions(auth.permissions),
            "note": "LOGIN checked via /internal/auth/imap when Dovecot checkpassword is enabled",
        },
    }


@router.get("/v0/organizations")
async def get_org(request: Request, auth: AuthContext = Depends(require_auth)):
    store = _store(request)
    settings = store.get_user_settings(auth.user_id)
    with store.conn() as c:
        org = c.execute(
            "SELECT * FROM users WHERE user_id=?", (auth.user_id,)
        ).fetchone()
        inbox_count = c.execute(
            "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?", (auth.user_id,)
        ).fetchone()["n"]
    return {
        "organization_id": org["user_id"],
        "inbox_count": inbox_count,
        "domain_count": 0,  # custom domains stubbed; platform domain is MAIL_DOMAIN
        "max_inboxes": settings.get("max_inboxes"),
        "domain_limit": 0,  # domains stubbed; no user_settings.domain_limit
        "plan": (org["plan"] if "plan" in org.keys() and org["plan"] else "default"),
        "points": int(org["points"] or 0) if "points" in org.keys() else 0,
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
        "updated_at": org["updated_at"],
        "created_at": org["created_at"],
    }


@router.get("/v0/organizations/labs")
@router.post("/v0/organizations/labs")
async def labs(request: Request, auth: AuthContext = Depends(require_auth)):
    raise_error(
        501,
        "not_implemented",
        "organizations labs is not enabled on this deployment",
        code="labs_stub",
    )


class AgentSignUp(BaseModel):
    client_id: Optional[str] = None


class AgentProvisionBody(BaseModel):
    human_email: str
    username: str
    display_name: Optional[str] = None


@router.post("/v0/agent/provision", status_code=201)
async def agent_provision(body: AgentProvisionBody, request: Request):
    """Owner-assisted signup: create inbox + email one-time claim link to human_email.

    Preferred path for Agents. Legacy OTP (sign-up → human → verify → inboxes) remains
    available but is not required for this flow.
    """
    from services.agent_provision import provision_inbox

    store = _store(request)
    return await asyncio.to_thread(
        provision_inbox,
        store,
        human_email=body.human_email,
        username=body.username,
        display_name=body.display_name,
    )


@router.get("/v0/agent/claim/{token}")
async def agent_claim(token: str, request: Request):
    """One-time reveal of the API key emailed to the human owner."""
    from services.agent_provision import claim_credentials

    return claim_credentials(_store(request), token)


@router.post("/v0/agent/sign-up", status_code=201)
async def agent_signup(body: AgentSignUp, request: Request):
    from services.plans import DEFAULT_PLAN, plan_limits

    store = _store(request)
    org_id = new_id("org")
    now = utc_now()
    lim = plan_limits(DEFAULT_PLAN)
    with store.conn() as c:
        c.execute(
            "INSERT INTO users(user_id,email,verified,points,plan,status,created_at,updated_at)"
            " VALUES(?,?,0,0,?,?,?,?)",
            (org_id, None, DEFAULT_PLAN, "active", now, now),
        )
        c.execute(
            "INSERT INTO user_settings("
            "user_id,message_retention_days,storage_quota_bytes,attachment_max_bytes,"
            "daily_send_limit,daily_new_recipients_limit,max_inboxes,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (
                org_id,
                lim["message_retention_days"],
                lim["storage_quota_bytes"],
                lim["attachment_max_bytes"],
                lim["daily_send_limit"],
                lim["daily_new_recipients_limit"],
                lim["max_inboxes"],
                now,
            ),
        )
        workspace_id = new_id("pod")
        c.execute(
            "INSERT INTO workspaces(workspace_id,user_id,name,client_id,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (workspace_id, org_id, "default", body.client_id, now, now),
        )
    store.upsert_user_link(
        user_id=org_id, link_type="workspace", target_id=workspace_id, workspace_id=workspace_id
    )
    raw, th, prefix = mint_token()
    meta = store.create_api_key(
        organization_id=org_id,
        name="agent-root",
        token_hash=th,
        prefix=prefix,
        permissions=None,
    )
    return {
        "organization_id": org_id,
        # AgentMail returns an inbox_id at sign-up; we defer mailbox provision to POST /inboxes.
        "inbox_id": "",
        "api_key": raw,
        "api_key_id": meta["api_key_id"],
        "verified": False,
        "message": "Attach a human email and verify to unlock full permissions",
    }


class AttachHuman(BaseModel):
    email: str


class AgentVerify(BaseModel):
    otp_code: str


def _issue_and_send_otp(*, store, user_id: str, email: str, existing_otp: str | None, existing_expires: str | None) -> str:
    """Reuse valid OTP for same address; otherwise mint a new 6-digit code and email it.

    Reusing a code must NOT reset verify_otp_attempts (prevents attempt-budget refresh).
    Minting a new code resets attempts.
    """
    now_dt = parse_utc(utc_now())
    exp_dt = parse_utc(existing_expires)
    reused = bool(existing_otp and exp_dt and now_dt and exp_dt > now_dt)
    if reused:
        otp = existing_otp  # type: ignore[assignment]
        expires_at = existing_expires
    else:
        otp = f"{secrets.randbelow(1_000_000):06d}"
        expires_at = utc_after(hours=OTP_TTL_HOURS)

    from_addr = ENV.get("MAIL_FROM") or f"noreply@{MAIL_DOMAIN}"
    subject = "Your llmworld mail verification code"
    text = (
        f"Your verification code is: {otp}\n\n"
        f"It expires in {OTP_TTL_HOURS} hours. "
        f"Submit it with POST {PUBLIC_BASE}/v0/agent/verify "
        f'as {{"otp_code":"{otp}"}}.\n\n'
        "If you did not request this, ignore this email."
    )
    try:
        from services.mail_send import build_and_send

        build_and_send(
            from_addr=from_addr,
            to=[email],
            subject=subject,
            text=text,
            raise_on_error=True,
        )
    except Exception as e:
        raise_error(
            502,
            "otp_send_failed",
            f"failed to send verification email: {e}",
            code="otp_send_failed",
            fix="Retry POST /v0/agent/human or check SMTP / MAIL_FROM",
        )

    now = utc_now()
    with store.conn() as c:
        if reused:
            c.execute(
                "UPDATE users SET email=?, verify_otp=?, verify_otp_expires_at=?,"
                " updated_at=? WHERE user_id=?",
                (email, otp, expires_at, now, user_id),
            )
        else:
            c.execute(
                "UPDATE users SET email=?, verify_otp=?, verify_otp_expires_at=?,"
                " verify_otp_attempts=0, updated_at=? WHERE user_id=?",
                (email, otp, expires_at, now, user_id),
            )
    return otp


@router.post("/v0/agent/human")
async def attach_human(body: AttachHuman, request: Request, auth: AuthContext = Depends(require_auth)):
    store = _store(request)
    email = (body.email or "").strip()
    if not email or "@" not in email:
        raise_error(422, "validation_error", "valid email required", code="validation_error")
    # Human email must be an external identity. Platform-domain addresses are Agent
    # mailboxes we mint ourselves — allowing them as OTP targets defeats verification
    # (self-issued identity / inbox reuse / no real-world contact for abuse ops).
    local, _, domain = email.partition("@")
    if not local or domain.lower() == MAIL_DOMAIN.lower():
        raise_error(
            422,
            "validation_error",
            f"human email must be outside @{MAIL_DOMAIN}",
            code="human_email_platform_domain",
            fix=f"Use a personal or company mailbox that is not @{MAIL_DOMAIN}",
        )

    with store.conn() as c:
        org = c.execute("SELECT * FROM users WHERE user_id=?", (auth.user_id,)).fetchone()
        if not org:
            raise_error(404, "not_found", "organization not found", code="org_not_found")
        if int(org["verified"] or 0):
            raise_error(
                400,
                "validation_error",
                "organization already verified",
                code="already_verified",
            )
        taken = c.execute(
            "SELECT user_id, verified FROM users WHERE email=? COLLATE NOCASE AND user_id!=?",
            (email, auth.user_id),
        ).fetchone()
        if taken:
            if int(taken["verified"] or 0):
                raise_error(
                    409,
                    "conflict",
                    "email already attached to another organization",
                    code="email_in_use",
                )
            # Unverified holder: release so a new agent can claim + receive OTP.
            c.execute(
                "UPDATE users SET email=NULL, verify_otp=NULL, verify_otp_expires_at=NULL,"
                " verify_otp_attempts=0, updated_at=? WHERE user_id=?",
                (utc_now(), taken["user_id"]),
            )
        existing_otp = org["verify_otp"] if "verify_otp" in org.keys() else None
        existing_expires = org["verify_otp_expires_at"] if "verify_otp_expires_at" in org.keys() else None
        same_email = (org["email"] or "").lower() == email.lower()
        attempts = int(org["verify_otp_attempts"] or 0) if "verify_otp_attempts" in org.keys() else 0

    # Do not refresh attempt budget by re-requesting the same OTP after lockout.
    if same_email and existing_otp:
        now_dt = parse_utc(utc_now())
        exp_dt = parse_utc(existing_expires)
        if exp_dt and now_dt and exp_dt > now_dt and attempts >= OTP_MAX_ATTEMPTS:
            raise_error(
                429,
                "rate_limited",
                "OTP attempts exhausted; wait for the code to expire before requesting again",
                code="otp_attempts_exhausted",
                fix="Wait until the current OTP expires, then call POST /v0/agent/human again",
            )

    _issue_and_send_otp(
        store=store,
        user_id=auth.user_id,
        email=email,
        existing_otp=existing_otp if same_email else None,
        existing_expires=existing_expires if same_email else None,
    )
    return {
        "organization_id": auth.user_id,
        "email": email,
        "instructions": "Check your email for a 6-digit OTP, then call POST /v0/agent/verify with {\"otp_code\":\"......\"}",
    }


@router.post("/v0/agent/verify")
async def verify_agent(
    body: AgentVerify,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    store = _store(request)
    otp_code = (body.otp_code or "").strip()
    if not otp_code.isdigit() or len(otp_code) != 6:
        raise_error(
            422,
            "validation_error",
            "otp_code must be a 6-digit code",
            code="validation_error",
        )

    with store.conn() as c:
        org = c.execute("SELECT * FROM users WHERE user_id=?", (auth.user_id,)).fetchone()
        if not org or not org["email"]:
            raise_error(
                400,
                "validation_error",
                "attach human email first",
                code="validation_error",
                fix="POST /v0/agent/human with your email",
            )
        if int(org["verified"] or 0):
            plan = org["plan"] if "plan" in org.keys() and org["plan"] else "default"
            return {"organization_id": auth.user_id, "verified": True, "plan": plan}

        stored = org["verify_otp"] if "verify_otp" in org.keys() else None
        expires_at = org["verify_otp_expires_at"] if "verify_otp_expires_at" in org.keys() else None
        attempts = int(org["verify_otp_attempts"] or 0) if "verify_otp_attempts" in org.keys() else 0

        if not stored:
            raise_error(
                400,
                "validation_error",
                "no OTP issued; call POST /v0/agent/human first",
                code="otp_missing",
            )
        exp_dt = parse_utc(expires_at)
        now_dt = parse_utc(utc_now())
        if not exp_dt or not now_dt or exp_dt <= now_dt:
            raise_error(
                400,
                "validation_error",
                "OTP expired; call POST /v0/agent/human to resend",
                code="otp_expired",
            )
        if attempts >= OTP_MAX_ATTEMPTS:
            raise_error(
                400,
                "validation_error",
                "too many OTP attempts; wait for expiry then resend via POST /v0/agent/human",
                code="otp_attempts_exceeded",
            )
        if otp_code != stored:
            c.execute(
                "UPDATE users SET verify_otp_attempts=?, updated_at=? WHERE user_id=?",
                (attempts + 1, utc_now(), auth.user_id),
            )
            raise_error(
                400,
                "validation_error",
                "invalid OTP code",
                code="otp_invalid",
                fix="Check the code in your email or resend via POST /v0/agent/human",
            )

        c.execute(
            "UPDATE users SET verified=1, verify_otp=NULL, verify_otp_expires_at=NULL,"
            " verify_otp_attempts=0, updated_at=? WHERE user_id=?",
            (utc_now(), auth.user_id),
        )
    # Materialize free entitlements on first successful verify.
    from services.plans import DEFAULT_PLAN

    applied = store.apply_plan(auth.user_id, DEFAULT_PLAN)
    return {
        "organization_id": auth.user_id,
        "verified": True,
        "plan": applied["plan"],
        "settings": applied["settings"],
    }


# ---- api keys ----
class CreateKeyBody(BaseModel):
    name: str
    permissions: Optional[dict[str, bool]] = None
    pod_id: Optional[str] = None
    inbox_id: Optional[str] = None
    expires_at: Optional[str] = None


@router.get("/v0/api-keys")
async def list_keys(request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("api_key_read")
    keys = _store(request).list_api_keys(auth.user_id)
    return {"count": len(keys), "api_keys": keys}


@router.post("/v0/api-keys", status_code=201)
async def create_key(body: CreateKeyBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("api_key_create")
    # verified gate: require_auth (DEFAULT_ORG_ID exempt)
    store = _store(request)
    raw, th, prefix = mint_token()
    meta = store.create_api_key(
        organization_id=auth.user_id,
        name=body.name,
        token_hash=th,
        prefix=prefix,
        pod_id=body.pod_id or auth.workspace_id,
        inbox_id=body.inbox_id or auth.inbox_id,
        permissions=body.permissions,
        expires_at=body.expires_at,
    )
    return {**meta, "api_key": raw}


@router.get("/v0/api-keys/{api_key_id}")
async def get_key(api_key_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("api_key_read")
    for k in _store(request).list_api_keys(auth.user_id):
        if k["api_key_id"] == api_key_id:
            return k
    raise_error(404, "not_found", "api key not found", code="api_key_not_found")


@router.patch("/v0/api-keys/{api_key_id}")
async def patch_key(api_key_id: str, body: CreateKeyBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("api_key_update")
    store = _store(request)
    with store.conn() as c:
        c.execute(
            "UPDATE api_keys SET name=COALESCE(?,name), permissions_json=COALESCE(?,permissions_json) WHERE api_key_id=? AND user_id=?",
            (body.name, json.dumps(body.permissions) if body.permissions is not None else None, api_key_id, auth.user_id),
        )
    return await get_key(api_key_id, request, auth)


@router.delete("/v0/api-keys/{api_key_id}", status_code=204)
async def delete_key(api_key_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("api_key_delete")
    with _store(request).conn() as c:
        c.execute(
            "DELETE FROM api_keys WHERE api_key_id=? AND user_id=?",
            (api_key_id, auth.user_id),
        )
    return None


# ---- pods ----
class PodBody(BaseModel):
    name: str
    client_id: Optional[str] = None


@router.get("/v0/pods")
async def list_pods(request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("pod_read")
    with _store(request).conn() as c:
        rows = c.execute(
            "SELECT * FROM workspaces WHERE user_id=? ORDER BY created_at",
            (auth.user_id,),
        ).fetchall()
    return {
        "count": len(rows),
        "pods": [
            {
                "pod_id": r["workspace_id"],
                "name": r["name"],
                "client_id": r["client_id"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ],
    }


@router.post("/v0/pods", status_code=201)
async def create_pod(body: PodBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("pod_create")
    store = _store(request)
    now = utc_now()
    pid = new_id("pod")
    with store.conn() as c:
        c.execute(
            "INSERT INTO workspaces(workspace_id,user_id,name,client_id,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (pid, auth.user_id, body.name, body.client_id, now, now),
        )
    store.upsert_user_link(
        user_id=auth.user_id, link_type="workspace", target_id=pid, workspace_id=pid
    )
    return {"pod_id": pid, "name": body.name, "client_id": body.client_id, "created_at": now, "updated_at": now}


@router.get("/v0/pods/{pod_id}")
async def get_pod(pod_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("pod_read")
    auth.assert_pod(pod_id)
    with _store(request).conn() as c:
        r = c.execute(
            "SELECT * FROM workspaces WHERE workspace_id=? AND user_id=?",
            (pod_id, auth.user_id),
        ).fetchone()
    if not r:
        raise_error(404, "not_found", "pod not found", code="pod_not_found")
    return {"pod_id": r["workspace_id"], "name": r["name"], "client_id": r["client_id"], "created_at": r["created_at"], "updated_at": r["updated_at"]}


@router.delete("/v0/pods/{pod_id}", status_code=204)
async def delete_pod(pod_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("pod_delete")
    with _store(request).conn() as c:
        c.execute(
            "DELETE FROM workspaces WHERE workspace_id=? AND user_id=?",
            (pod_id, auth.user_id),
        )
    return None


# Mirror inbox routes under pods (delegate by importing create from inboxes patterns)
@router.get("/v0/pods/{pod_id}/inboxes")
async def pod_list_inboxes(pod_id: str, request: Request, limit: int = 50, page_token: Optional[str] = None, auth: AuthContext = Depends(require_auth)):
    auth.require("inbox_read")
    auth.assert_pod(pod_id)
    offset = decode_page_token(page_token)
    with _store(request).conn() as c:
        rows = c.execute(
            "SELECT * FROM inboxes WHERE user_id=? AND workspace_id=? ORDER BY created_at DESC",
            (auth.user_id, pod_id),
        ).fetchall()
    total = len(rows)
    page = rows[offset : offset + limit]
    return {"count": total, "limit": limit, "next_page_token": encode_page_token(offset, total, limit), "inboxes": [inbox_out(r) for r in page]}


@router.get("/v0/pods/{pod_id}/inboxes/search")
async def pod_search_inboxes(pod_id: str, request: Request, q: str = "", auth: AuthContext = Depends(require_auth)):
    auth.require("inbox_read")
    auth.assert_pod(pod_id)
    like = f"%{q}%"
    with _store(request).conn() as c:
        rows = c.execute(
            "SELECT * FROM inboxes WHERE user_id=? AND workspace_id=? AND (email LIKE ? OR display_name LIKE ?)",
            (auth.user_id, pod_id, like, like),
        ).fetchall()
    return {"count": len(rows), "inboxes": [inbox_out(r) for r in rows]}


@router.post("/v0/pods/{pod_id}/inboxes", status_code=201)
async def pod_create_inbox(pod_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    # reuse body parsing via JSON
    auth.require("inbox_create")
    auth.assert_pod(pod_id)
    from routers.inboxes import CreateInboxBody, create_inbox

    body = CreateInboxBody(**(await request.json()))
    # temporarily force pod via auth clone
    auth.workspace_id = pod_id
    return await create_inbox(body, request, auth)


@router.get("/v0/pods/{pod_id}/inboxes/{inbox_id}")
@router.patch("/v0/pods/{pod_id}/inboxes/{inbox_id}")
@router.delete("/v0/pods/{pod_id}/inboxes/{inbox_id}")
async def pod_inbox_mutate(pod_id: str, inbox_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    from routers import inboxes as ir

    if request.method == "GET":
        return await ir.get_inbox_route(inbox_id, request, auth)
    if request.method == "PATCH":
        body = ir.UpdateInboxBody(**(await request.json()))
        return await ir.update_inbox(inbox_id, body, request, auth)
    confirm = request.query_params.get("confirm_token")
    return await ir.delete_inbox(inbox_id, request, auth, confirm_token=confirm)


# ---- domains (stub: custom domains not a product focus; platform domain = MAIL_DOMAIN) ----
class DomainBody(BaseModel):
    domain: str
    client_id: Optional[str] = None
    feedback_enabled: Optional[bool] = False
    subdomains_enabled: Optional[bool] = False
    tracking_enabled: Optional[bool] = False


_DOMAIN_STUB = "custom domains are not enabled on this deployment"


def _raise_domains_stub() -> None:
    raise_error(501, "not_implemented", _DOMAIN_STUB, code="domains_stub")


@router.api_route("/v0/domains", methods=["GET", "POST"])
@router.api_route("/v0/pods/{pod_id}/domains", methods=["GET", "POST"])
@router.api_route("/v0/domains/{domain_id}", methods=["GET", "PATCH", "DELETE"])
@router.api_route("/v0/pods/{pod_id}/domains/{domain_id}", methods=["GET", "PATCH", "DELETE"])
@router.post("/v0/domains/{domain_id}/verify")
@router.post("/v0/pods/{pod_id}/domains/{domain_id}/verify")
@router.get("/v0/domains/{domain_id}/zone-file")
@router.get("/v0/pods/{pod_id}/domains/{domain_id}/zone-file")
@router.get("/v0/domains/{domain_id}/setup-link")
async def domains_not_implemented(auth: AuthContext = Depends(require_auth)):
    _raise_domains_stub()


# ---- lists ----
class ListEntryBody(BaseModel):
    entry: str
    reason: Optional[str] = None
    entry_type: Optional[str] = "address"


def _list_key(user_id, direction, list_type, entry, workspace_id=None, inbox_id=None):
    return {
        "user_id": user_id,
        "direction": direction,
        "list_type": list_type,
        "entry": entry,
        "entry_type": "address",
        "workspace_id": workspace_id,
        "inbox_id": inbox_id,
    }


@router.get("/v0/lists/{direction}/{type}")
@router.get("/v0/inboxes/{inbox_id}/lists/{direction}/{type}")
@router.get("/v0/pods/{pod_id}/lists/{direction}/{type}")
async def list_entries(
    direction: str,
    type: str,
    request: Request,
    inbox_id: Optional[str] = None,
    pod_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("list_entry_read")
    with _store(request).conn() as c:
        sql = "SELECT * FROM list_entries WHERE user_id=? AND direction=? AND list_type=?"
        args: list[Any] = [auth.user_id, direction, type]
        if inbox_id:
            sql += " AND inbox_id=? COLLATE NOCASE"
            args.append(unquote(inbox_id))
        if pod_id:
            sql += " AND workspace_id=?"
            args.append(pod_id)
        rows = c.execute(sql, args).fetchall()
    return {
        "count": len(rows),
        "entries": [
            {
                "entry": r["entry"],
                "organization_id": r["user_id"],
                "direction": r["direction"],
                "list_type": r["list_type"],
                "entry_type": r["entry_type"],
                "reason": r["reason"],
                "read_only": bool(r["read_only"]),
                "pod_id": r["workspace_id"],
                "inbox_id": r["inbox_id"],
                "created_at": r["created_at"],
            }
            for r in rows
        ],
    }


@router.post("/v0/lists/{direction}/{type}", status_code=201)
@router.post("/v0/inboxes/{inbox_id}/lists/{direction}/{type}", status_code=201)
@router.post("/v0/pods/{pod_id}/lists/{direction}/{type}", status_code=201)
async def create_list_entry(
    direction: str,
    type: str,
    body: ListEntryBody,
    request: Request,
    inbox_id: Optional[str] = None,
    pod_id: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("list_entry_create")
    eid = new_id("lst")
    now = utc_now()
    wid = pod_id or auth.workspace_id
    with _store(request).conn() as c:
        c.execute(
            "INSERT INTO list_entries(id,user_id,workspace_id,inbox_id,direction,list_type,entry,entry_type,reason,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                eid,
                auth.user_id,
                wid,
                unquote(inbox_id) if inbox_id else auth.inbox_id,
                direction,
                type,
                body.entry.lower(),
                body.entry_type or "address",
                body.reason,
                now,
            ),
        )
    return {
        "entry": body.entry.lower(),
        "organization_id": auth.user_id,
        "direction": direction,
        "list_type": type,
        "entry_type": body.entry_type or "address",
        "reason": body.reason,
        "read_only": False,
        "pod_id": wid,
        "inbox_id": unquote(inbox_id) if inbox_id else auth.inbox_id,
        "created_at": now,
    }


@router.get("/v0/lists/{direction}/{type}/{entry}")
@router.get("/v0/inboxes/{inbox_id}/lists/{direction}/{type}/{entry}")
@router.get("/v0/pods/{pod_id}/lists/{direction}/{type}/{entry}")
async def get_list_entry(direction: str, type: str, entry: str, request: Request, auth: AuthContext = Depends(require_auth), inbox_id: Optional[str] = None, pod_id: Optional[str] = None):
    auth.require("list_entry_read")
    with _store(request).conn() as c:
        r = c.execute(
            "SELECT * FROM list_entries WHERE user_id=? AND direction=? AND list_type=? AND entry=? COLLATE NOCASE",
            (auth.user_id, direction, type, unquote(entry)),
        ).fetchone()
    if not r:
        raise_error(404, "not_found", "list entry not found", code="list_entry_not_found")
    return {
        "entry": r["entry"],
        "organization_id": r["user_id"],
        "direction": r["direction"],
        "list_type": r["list_type"],
        "entry_type": r["entry_type"],
        "reason": r["reason"],
        "read_only": bool(r["read_only"]),
        "pod_id": r["workspace_id"],
        "inbox_id": r["inbox_id"],
        "created_at": r["created_at"],
    }


@router.delete("/v0/lists/{direction}/{type}/{entry}", status_code=204)
@router.delete("/v0/inboxes/{inbox_id}/lists/{direction}/{type}/{entry}", status_code=204)
@router.delete("/v0/pods/{pod_id}/lists/{direction}/{type}/{entry}", status_code=204)
async def delete_list_entry(direction: str, type: str, entry: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("list_entry_delete")
    with _store(request).conn() as c:
        c.execute(
            "DELETE FROM list_entries WHERE user_id=? AND direction=? AND list_type=? AND entry=? COLLATE NOCASE",
            (auth.user_id, direction, type, unquote(entry)),
        )
    return None


# ---- forwarding (stub: auto-forward to human mailbox not a product focus) ----
class ForwardBody(BaseModel):
    addresses: Optional[list[str]] = None
    destinations: Optional[list[str]] = None
    enabled: Optional[bool] = True


_FWD_STUB = "forwarding is not enabled on this deployment"


@router.api_route("/v0/forwarding", methods=["GET", "PUT", "DELETE"])
@router.api_route("/v0/inboxes/{inbox_id}/forwarding", methods=["GET", "PUT", "DELETE"])
@router.api_route("/v0/pods/{pod_id}/forwarding", methods=["GET", "PUT", "DELETE"])
@router.post("/v0/forwarding/verifications")
@router.post("/v0/forwarding/verifications/confirm")
async def forwarding_not_implemented(auth: AuthContext = Depends(require_auth)):
    raise_error(501, "not_implemented", _FWD_STUB, code="forwarding_stub")


# ---- metrics (process-local ring; no durable table) ----
@router.get("/v0/metrics/events")
@router.get("/v0/metrics/usage")
@router.get("/v0/metrics/rates")
@router.get("/v0/inboxes/{inbox_id}/metrics/events")
@router.get("/v0/inboxes/{inbox_id}/metrics/usage")
@router.get("/v0/inboxes/{inbox_id}/metrics/rates")
@router.get("/v0/pods/{pod_id}/metrics/events")
@router.get("/v0/pods/{pod_id}/metrics/usage")
@router.get("/v0/pods/{pod_id}/metrics/rates")
async def metrics(request: Request, inbox_id: Optional[str] = None, pod_id: Optional[str] = None, auth: AuthContext = Depends(require_auth)):
    auth.require("metrics_read")
    store = _store(request)
    rows = store.metrics_counts(
        organization_id=auth.user_id,
        pod_id=pod_id,
        inbox_id=unquote(inbox_id) if inbox_id else None,
    )
    total = sum(r["count"] for r in rows)
    return {
        "events": rows,
        "usage": {"messages": total},
        "rates": {"per_day": total},
    }


# ---- calendar / files / apps / accounts: not enabled ----
_CAL_STUB = "calendar is not enabled on this deployment"
_FILES_STUB = "files upload API is not enabled; attach inline on send instead"
_APPS_STUB = "apps/accounts are not enabled on this deployment"


class CalEventBody(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    start_at: Optional[str] = None
    end_at: Optional[str] = None
    all_day: Optional[bool] = False
    rrule: Optional[str] = None


@router.api_route("/v0/inboxes/{inbox_id}/calendar", methods=["GET", "PATCH"])
@router.api_route("/v0/inboxes/{inbox_id}/calendar/events", methods=["GET", "POST"])
@router.get("/v0/inboxes/{inbox_id}/calendar/agenda")
@router.api_route(
    "/v0/inboxes/{inbox_id}/calendar/events/{event_id}",
    methods=["GET", "PATCH", "DELETE"],
)
@router.post("/v0/inboxes/{inbox_id}/calendar/events/{event_id}/respond")
@router.get("/v0/inboxes/{inbox_id}/calendar/events/{event_id}/instances")
async def calendar_not_implemented(auth: AuthContext = Depends(require_auth)):
    raise_error(501, "not_implemented", _CAL_STUB, code="calendar_stub")


@router.api_route("/v0/inboxes/{inbox_id}/files", methods=["GET", "POST"])
@router.post("/v0/inboxes/{inbox_id}/files/{file_id}/complete")
@router.api_route("/v0/inboxes/{inbox_id}/files/{file_id}", methods=["GET", "DELETE"])
async def files_not_implemented(auth: AuthContext = Depends(require_auth)):
    raise_error(501, "not_implemented", _FILES_STUB, code="files_stub")


@router.get("/v0/apps")
@router.get("/v0/apps/search")
@router.get("/v0/apps/{app_id}")
@router.post("/v0/apps/{app_id}/connect")
@router.get("/v0/apps/{app_id}/accounts")
@router.get("/v0/accounts")
@router.get("/v0/inboxes/{inbox_id}/accounts")
@router.get("/v0/pods/{pod_id}/accounts")
@router.get("/v0/accounts/{account_id}")
@router.get("/v0/inboxes/{inbox_id}/accounts/{account_id}")
@router.get("/v0/pods/{pod_id}/accounts/{account_id}")
@router.patch("/v0/accounts/{account_id}/update")
async def apps_accounts_not_implemented(auth: AuthContext = Depends(require_auth)):
    raise_error(501, "not_implemented", _APPS_STUB, code="apps_stub")


@router.get("/v0/inboxes/{inbox_id}/events")
async def inbox_events(inbox_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("message_read")
    events = _store(request).list_metrics(inbox_id=unquote(inbox_id), limit=100)
    slim = [{"event_type": e["event_type"], "created_at": e["created_at"]} for e in events]
    return {"count": len(slim), "events": slim}


# pod-scoped api keys / accounts mirrors
@router.get("/v0/pods/{pod_id}/api-keys")
@router.post("/v0/pods/{pod_id}/api-keys", status_code=201)
@router.patch("/v0/pods/{pod_id}/api-keys/{api_key_id}")
@router.delete("/v0/pods/{pod_id}/api-keys/{api_key_id}", status_code=204)
async def pod_keys(pod_id: str, request: Request, auth: AuthContext = Depends(require_auth), api_key_id: Optional[str] = None):
    auth.assert_pod(pod_id)
    if request.method == "GET":
        keys = [k for k in _store(request).list_api_keys(auth.user_id) if k.get("pod_id") == pod_id]
        return {"count": len(keys), "api_keys": keys}
    if request.method == "POST":
        body = CreateKeyBody(**(await request.json()))
        body.pod_id = body.pod_id or pod_id
        return await create_key(body, request, auth)
    if request.method == "DELETE":
        return await delete_key(api_key_id, request, auth)
    body = CreateKeyBody(**(await request.json()))
    return await patch_key(api_key_id, body, request, auth)
