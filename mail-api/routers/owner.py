"""Owner console HTTP API — /v0/extensions/llmworld/owner/*"""

from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, File, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from errors import raise_error
from serializers import page_envelope, webhook_out
from services import contacts as contacts_svc
from services import owner_auth, owner_console
from services.agent_provision import claim_credentials
from services import owner_profile
from timeutil import new_id, utc_now

router = APIRouter(tags=["llmworld-owner"], prefix="/v0/extensions/llmworld/owner")


def _store(request: Request):
    return request.app.state.store


def _bearer(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise_error(401, "unauthorized", "Missing or invalid Authorization header", code="unauthorized")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise_error(401, "unauthorized", "Empty bearer token", code="unauthorized")
    return token


async def require_owner(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    token = _bearer(authorization)
    ctx = owner_auth.resolve_owner_session(_store(request), token)
    ctx["token"] = token
    return ctx


class LoginRequestBody(BaseModel):
    email: str


class LoginVerifyBody(BaseModel):
    email: str
    otp_code: str


class LoginDeviceBody(BaseModel):
    device_token: str


class WebhookCreateBody(BaseModel):
    url: str
    event_types: Optional[list[str]] = None
    inbox_ids: Optional[list[str]] = None
    enabled: Optional[bool] = True


class UpdateInboxBody(BaseModel):
    display_name: Optional[str] = None
    bio: Optional[str] = None
    daily_send_limit: Optional[int] = None
    storage_quota_bytes: Optional[int] = None


class CreateInboxBody(BaseModel):
    username: str
    display_name: Optional[str] = None
    bio: Optional[str] = None


class UpdateProfileBody(BaseModel):
    nickname: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    company: Optional[str] = None


class ContactEmailItem(BaseModel):
    value: str
    label: Optional[str] = "work"
    is_primary: Optional[bool] = False


class ContactCreateBody(BaseModel):
    email: Optional[str] = None
    emails: Optional[list[ContactEmailItem]] = None
    display_name: Optional[str] = None
    given_name: Optional[str] = None
    family_name: Optional[str] = None
    middle_name: Optional[str] = None
    nickname: Optional[str] = None
    organization: Optional[str] = None
    department: Optional[str] = None
    job_title: Optional[str] = None
    relation: Optional[str] = None
    note: Optional[str] = None
    agent_context: Optional[str] = None
    preferred_locale: Optional[str] = None
    timezone: Optional[str] = None
    formality: Optional[str] = None
    starred: Optional[bool] = None
    do_not_contact: Optional[bool] = None
    group_ids: Optional[list[str]] = None
    tag_ids: Optional[list[str]] = None


class ContactUpdateBody(BaseModel):
    email: Optional[str] = None
    emails: Optional[list[ContactEmailItem]] = None
    display_name: Optional[str] = None
    given_name: Optional[str] = None
    family_name: Optional[str] = None
    middle_name: Optional[str] = None
    nickname: Optional[str] = None
    organization: Optional[str] = None
    department: Optional[str] = None
    job_title: Optional[str] = None
    relation: Optional[str] = None
    note: Optional[str] = None
    agent_context: Optional[str] = None
    preferred_locale: Optional[str] = None
    timezone: Optional[str] = None
    formality: Optional[str] = None
    starred: Optional[bool] = None
    do_not_contact: Optional[bool] = None
    group_ids: Optional[list[str]] = None
    tag_ids: Optional[list[str]] = None


class ContactMergeBody(BaseModel):
    keep_id: str
    merge_id: str


class ContactGroupCreateBody(BaseModel):
    name: str


class ContactGroupUpdateBody(BaseModel):
    name: Optional[str] = None
    sort_order: Optional[int] = None


class ContactTagCreateBody(BaseModel):
    name: str
    color: Optional[str] = None


@router.post("/login/request")
async def login_request(body: LoginRequestBody, request: Request):
    # OTP SMTP must not block the event loop (AUTH → /internal/smtp/check deadlock).
    return await asyncio.to_thread(
        owner_auth.request_login_otp, _store(request), body.email
    )


@router.post("/login/verify")
async def login_verify(body: LoginVerifyBody, request: Request):
    return owner_auth.verify_login_otp(_store(request), body.email, body.otp_code)


@router.post("/login/device")
async def login_device(body: LoginDeviceBody, request: Request):
    return owner_auth.login_with_device(_store(request), body.device_token)


@router.post("/login/device/revoke")
async def login_device_revoke(body: LoginDeviceBody, request: Request):
    owner_auth.revoke_device(_store(request), body.device_token)
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, authorization: Optional[str] = Header(default=None)):
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        owner_auth.logout_session(_store(request), token)
    return {"ok": True}


@router.get("/claim/{token}")
async def owner_claim(token: str, request: Request):
    """SPA-friendly claim (same one-time consume as GET /v0/agent/claim/{token})."""
    return claim_credentials(_store(request), token)


@router.get("/me")
async def me(request: Request, owner: dict = Depends(require_owner)):
    return owner_console.me_payload(_store(request), owner["user_id"], owner.get("email"))


@router.patch("/me")
async def update_me(
    body: UpdateProfileBody,
    request: Request,
    owner: dict = Depends(require_owner),
):
    return owner_profile.update_profile(
        _store(request),
        owner["user_id"],
        nickname=body.nickname,
        phone=body.phone,
        address=body.address,
        company=body.company,
    )


@router.get("/me/avatar")
async def get_avatar(request: Request, owner: dict = Depends(require_owner)):
    path, ctype = owner_profile.load_avatar(_store(request), owner["user_id"])
    return FileResponse(path, media_type=ctype, headers={"Cache-Control": "private, max-age=3600"})


@router.post("/me/avatar")
async def upload_avatar(
    request: Request,
    owner: dict = Depends(require_owner),
    file: UploadFile = File(...),
):
    raw = await file.read()
    return owner_profile.save_avatar(
        _store(request),
        owner["user_id"],
        content=raw,
        content_type=file.content_type,
    )


@router.delete("/me/avatar")
async def delete_avatar(request: Request, owner: dict = Depends(require_owner)):
    return owner_profile.clear_avatar(_store(request), owner["user_id"])


@router.post("/upgrade")
async def upgrade_plan(request: Request, owner: dict = Depends(require_owner)):
    # Multi-tier plans removed; all accounts share one quota template.
    raise_error(
        410,
        "gone",
        "Plan upgrades are not available; all accounts share the same limits",
        code="upgrade_disabled",
    )


@router.get("/overview")
async def overview(request: Request, owner: dict = Depends(require_owner)):
    return owner_console.overview(_store(request), owner["user_id"], owner.get("email"))


@router.get("/inboxes")
async def inboxes(request: Request, owner: dict = Depends(require_owner)):
    return owner_console.list_inboxes(_store(request), owner["user_id"])


@router.post("/inboxes", status_code=201)
async def create_inbox(
    body: CreateInboxBody,
    request: Request,
    owner: dict = Depends(require_owner),
):
    # provision + SMTP are sync/blocking — keep the event loop free.
    return await asyncio.to_thread(
        owner_console.create_inbox,
        _store(request),
        owner["user_id"],
        owner.get("email") or "",
        username=body.username,
        display_name=body.display_name,
        bio=body.bio,
    )


@router.get("/inboxes/{inbox_id}")
async def inbox_detail(
    inbox_id: str, request: Request, owner: dict = Depends(require_owner)
):
    return owner_console.get_inbox(_store(request), owner["user_id"], unquote(inbox_id))


@router.patch("/inboxes/{inbox_id}")
async def patch_inbox(
    inbox_id: str,
    body: UpdateInboxBody,
    request: Request,
    owner: dict = Depends(require_owner),
):
    if (
        body.display_name is None
        and body.bio is None
        and body.daily_send_limit is None
        and body.storage_quota_bytes is None
    ):
        raise_error(
            400,
            "validation_error",
            "at least one of display_name, bio, daily_send_limit, storage_quota_bytes required",
            code="validation_error",
        )
    return await asyncio.to_thread(
        owner_console.update_inbox,
        _store(request),
        owner["user_id"],
        unquote(inbox_id),
        display_name=body.display_name,
        bio=body.bio,
        daily_send_limit=body.daily_send_limit,
        storage_quota_bytes=body.storage_quota_bytes,
    )


@router.delete("/inboxes/{inbox_id}")
async def delete_inbox(
    inbox_id: str,
    request: Request,
    owner: dict = Depends(require_owner),
    confirm_token: Optional[str] = Query(default=None),
):
    result = owner_console.delete_inbox(
        _store(request),
        owner["user_id"],
        unquote(inbox_id),
        confirm_token=confirm_token,
    )
    if result is None:
        return {"ok": True, "deleted": True}
    return result


@router.get("/inboxes/{inbox_id}/messages")
async def inbox_messages(
    inbox_id: str,
    request: Request,
    owner: dict = Depends(require_owner),
    direction: str = "inbound",
    limit: int = 20,
    offset: int = 0,
    q: Optional[str] = Query(default=None),
):
    return owner_console.list_messages(
        _store(request),
        owner["user_id"],
        unquote(inbox_id),
        direction=direction,
        limit=limit,
        offset=offset,
        q=q,
    )


@router.get("/inboxes/{inbox_id}/messages/{message_id}")
async def inbox_message_detail(
    inbox_id: str,
    message_id: str,
    request: Request,
    owner: dict = Depends(require_owner),
):
    return owner_console.get_message(
        _store(request),
        owner["user_id"],
        unquote(inbox_id),
        unquote(message_id),
    )


class OwnerUpdateMessageBody(BaseModel):
    add_labels: Optional[list[str]] = None
    remove_labels: Optional[list[str]] = None


@router.patch("/inboxes/{inbox_id}/messages/{message_id}")
async def inbox_message_patch(
    inbox_id: str,
    message_id: str,
    body: OwnerUpdateMessageBody,
    request: Request,
    owner: dict = Depends(require_owner),
):
    return owner_console.update_message_labels(
        _store(request),
        owner["user_id"],
        unquote(inbox_id),
        unquote(message_id),
        add_labels=body.add_labels,
        remove_labels=body.remove_labels,
    )


@router.get("/inboxes/{inbox_id}/messages/{message_id}/attachments/{attachment_id}")
async def inbox_message_attachment(
    inbox_id: str,
    message_id: str,
    attachment_id: str,
    request: Request,
    owner: dict = Depends(require_owner),
    meta: bool = False,
):
    from routers.messages import _attachment_response

    _inbox, _row, att = owner_console.get_attachment_meta(
        _store(request),
        owner["user_id"],
        unquote(inbox_id),
        unquote(message_id),
        unquote(attachment_id),
    )
    accept = (request.headers.get("accept") or "").lower()
    as_meta = meta or (
        "application/json" in accept and "octet-stream" not in accept and "*/*" not in accept
    )
    return _attachment_response(
        att,
        message_id=unquote(message_id),
        as_meta=as_meta,
        request=request,
        inbox_id=unquote(inbox_id),
    )


@router.get("/inboxes/{inbox_id}/send-quota")
async def inbox_send_quota(
    inbox_id: str, request: Request, owner: dict = Depends(require_owner)
):
    detail = owner_console.get_inbox(_store(request), owner["user_id"], unquote(inbox_id))
    return {
        **detail["send_quota"],
        "address": detail["email"],
        "inbox_id": detail["inbox_id"],
    }


def _contact_profile_kwargs(body: Any) -> dict:
    return {
        "display_name": body.display_name,
        "given_name": body.given_name,
        "family_name": body.family_name,
        "middle_name": body.middle_name,
        "nickname": body.nickname,
        "organization": body.organization,
        "department": body.department,
        "job_title": body.job_title,
        "relation": body.relation,
        "note": body.note,
        "agent_context": body.agent_context,
        "preferred_locale": body.preferred_locale,
        "timezone": body.timezone,
        "formality": body.formality,
        "starred": body.starred,
        "do_not_contact": body.do_not_contact,
    }


@router.get("/contacts")
async def list_contacts(
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: str = Query(..., description="Mailbox scope for contacts"),
    group_id: Optional[str] = Query(default=None),
    tag_id: Optional[str] = Query(default=None),
    ungrouped: bool = Query(default=False),
    starred: bool = Query(default=False),
    do_not_contact: Optional[bool] = Query(default=None),
    q: Optional[str] = Query(default=None),
):
    return contacts_svc.list_contacts(
        _store(request),
        owner["user_id"],
        inbox_id=unquote(inbox_id),
        group_id=group_id,
        tag_id=tag_id,
        ungrouped=ungrouped,
        starred=starred,
        do_not_contact=do_not_contact,
        q=q,
        reconcile=True,
    )


@router.get("/contacts/export.csv")
async def export_contacts_csv(
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: str = Query(...),
):
    from fastapi.responses import PlainTextResponse

    text = contacts_svc.export_csv(
        _store(request), owner["user_id"], unquote(inbox_id)
    )
    return PlainTextResponse(
        text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="contacts.csv"'},
    )


@router.post("/contacts/import")
async def import_contacts_csv(
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: str = Query(...),
    file: UploadFile = File(...),
):
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        text = raw.decode("utf-8", errors="replace")
    return contacts_svc.import_csv(
        _store(request), owner["user_id"], text, inbox_id=unquote(inbox_id)
    )


@router.post("/contacts/merge")
async def merge_contacts(
    body: ContactMergeBody,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: Optional[str] = Query(default=None),
):
    return contacts_svc.merge_contacts(
        _store(request),
        owner["user_id"],
        keep_id=body.keep_id,
        merge_id=body.merge_id,
        inbox_id=unquote(inbox_id) if inbox_id else None,
    )


@router.get("/contacts/by-email/{email}")
async def get_contact_by_email(
    email: str,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: str = Query(...),
):
    return contacts_svc.get_contact_by_email(
        _store(request), owner["user_id"], unquote(email), inbox_id=unquote(inbox_id)
    )


@router.get("/contacts/{contact_id}")
async def get_contact(
    contact_id: str, request: Request, owner: dict = Depends(require_owner)
):
    return contacts_svc.get_contact(_store(request), owner["user_id"], contact_id)


@router.post("/contacts", status_code=201)
async def create_contact(
    body: ContactCreateBody,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: str = Query(...),
):
    emails = None
    if body.emails is not None:
        emails = [e.model_dump() for e in body.emails]
    return contacts_svc.create_contact(
        _store(request),
        owner["user_id"],
        inbox_id=unquote(inbox_id),
        email=body.email,
        emails=emails,
        group_ids=body.group_ids,
        tag_ids=body.tag_ids,
        **_contact_profile_kwargs(body),
    )


@router.patch("/contacts/{contact_id}")
async def patch_contact(
    contact_id: str,
    body: ContactUpdateBody,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: Optional[str] = Query(default=None),
):
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise_error(
            400,
            "validation_error",
            "at least one field required",
            code="validation_error",
        )
    emails = None
    if "emails" in data and body.emails is not None:
        emails = [e.model_dump() for e in body.emails]
    kwargs = _contact_profile_kwargs(body)
    # Only pass fields that were set
    set_keys = set(data.keys())
    profile = {k: v for k, v in kwargs.items() if k in set_keys}
    return contacts_svc.update_contact(
        _store(request),
        owner["user_id"],
        contact_id,
        inbox_id=unquote(inbox_id) if inbox_id else None,
        email=body.email if "email" in set_keys else None,
        emails=emails,
        group_ids=body.group_ids if "group_ids" in set_keys else None,
        tag_ids=body.tag_ids if "tag_ids" in set_keys else None,
        **profile,
    )


@router.delete("/contacts/{contact_id}")
async def delete_contact(
    contact_id: str,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: Optional[str] = Query(default=None),
):
    contacts_svc.hide_contact(
        _store(request),
        owner["user_id"],
        contact_id,
        inbox_id=unquote(inbox_id) if inbox_id else None,
    )
    return {"ok": True, "hidden": True}


@router.get("/contact-groups")
async def list_contact_groups(
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: str = Query(...),
):
    return {
        "groups": contacts_svc.list_groups(
            _store(request), owner["user_id"], unquote(inbox_id)
        ),
    }


@router.post("/contact-groups", status_code=201)
async def create_contact_group(
    body: ContactGroupCreateBody,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: str = Query(...),
):
    return contacts_svc.create_group(
        _store(request), owner["user_id"], unquote(inbox_id), body.name
    )


@router.patch("/contact-groups/{group_id}")
async def patch_contact_group(
    group_id: str,
    body: ContactGroupUpdateBody,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: Optional[str] = Query(default=None),
):
    if body.name is None and body.sort_order is None:
        raise_error(
            400,
            "validation_error",
            "at least one of name, sort_order required",
            code="validation_error",
        )
    return contacts_svc.update_group(
        _store(request),
        owner["user_id"],
        group_id,
        inbox_id=unquote(inbox_id) if inbox_id else None,
        name=body.name,
        sort_order=body.sort_order,
    )


@router.delete("/contact-groups/{group_id}")
async def delete_contact_group(
    group_id: str,
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: Optional[str] = Query(default=None),
):
    contacts_svc.delete_group(
        _store(request),
        owner["user_id"],
        group_id,
        inbox_id=unquote(inbox_id) if inbox_id else None,
    )
    return {"ok": True, "deleted": True}


@router.get("/contact-tags")
async def list_contact_tags(
    request: Request,
    owner: dict = Depends(require_owner),
    inbox_id: Optional[str] = Query(default=None),
):
    return {
        "tags": contacts_svc.list_tags(
            _store(request),
            owner["user_id"],
            unquote(inbox_id) if inbox_id else None,
        )
    }


@router.post("/contact-tags", status_code=201)
async def create_contact_tag(
    body: ContactTagCreateBody,
    request: Request,
    owner: dict = Depends(require_owner),
):
    return contacts_svc.create_tag(
        _store(request), owner["user_id"], body.name, color=body.color
    )


@router.delete("/contact-tags/{tag_id}")
async def delete_contact_tag(
    tag_id: str, request: Request, owner: dict = Depends(require_owner)
):
    contacts_svc.delete_tag(_store(request), owner["user_id"], tag_id)
    return {"ok": True, "deleted": True}


@router.get("/api-keys")
async def api_keys(request: Request, owner: dict = Depends(require_owner)):
    return owner_console.list_api_keys(_store(request), owner["user_id"])


@router.delete("/api-keys/{api_key_id}", status_code=204)
async def disable_api_key(
    api_key_id: str, request: Request, owner: dict = Depends(require_owner)
):
    owner_console.delete_api_key(_store(request), owner["user_id"], api_key_id)
    return None


@router.post("/api-keys/{api_key_id}/reclaim")
async def reclaim_key(
    api_key_id: str, request: Request, owner: dict = Depends(require_owner)
):
    return await asyncio.to_thread(
        owner_console.reclaim_api_key,
        _store(request),
        user_id=owner["user_id"],
        email=owner.get("email") or "",
        api_key_id=api_key_id,
    )


@router.get("/inboxes/{inbox_id}/api-key")
async def inbox_api_key(
    inbox_id: str, request: Request, owner: dict = Depends(require_owner)
):
    """Reveal the current inbox API key for copy / Agent connect prompts."""
    return owner_console.get_inbox_api_key(
        _store(request), owner["user_id"], unquote(inbox_id)
    )


@router.post("/inboxes/{inbox_id}/reclaim")
async def reclaim_inbox(
    inbox_id: str, request: Request, owner: dict = Depends(require_owner)
):
    return await asyncio.to_thread(
        owner_console.reclaim_inbox,
        _store(request),
        user_id=owner["user_id"],
        email=owner.get("email") or "",
        inbox_id=unquote(inbox_id),
    )


@router.get("/webhooks")
async def list_webhooks(request: Request, owner: dict = Depends(require_owner)):
    store = _store(request)
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM webhooks WHERE user_id=? AND is_polling=0 ORDER BY created_at DESC",
            (owner["user_id"],),
        ).fetchall()
    items = [webhook_out(r) for r in rows]
    for it in items:
        it.pop("secret", None)
    return page_envelope("webhooks", items)


@router.post("/webhooks", status_code=201)
async def create_webhook(
    body: WebhookCreateBody,
    request: Request,
    owner: dict = Depends(require_owner),
):
    url = (body.url or "").strip()
    if not url.lower().startswith("https://"):
        raise_error(
            422,
            "validation_error",
            "webhook url must use https://",
            code="insecure_webhook_url",
        )
    if body.event_types is not None and len(body.event_types) == 0:
        raise_error(
            400,
            "validation_error",
            "event_types must be non-empty when provided",
            code="empty_event_types",
        )
    store = _store(request)
    wid = new_id("wh")
    secret = secrets.token_urlsafe(24)
    now = utc_now()
    with store.conn() as c:
        c.execute(
            "INSERT INTO webhooks(webhook_id,user_id,workspace_id,inbox_id,url,secret,event_types_json,"
            "workspace_ids_json,inbox_ids_json,headers_json,enabled,client_id,is_polling,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)",
            (
                wid,
                owner["user_id"],
                None,
                None,
                url,
                secret,
                json.dumps(body.event_types),
                None,
                json.dumps(body.inbox_ids),
                "{}",
                1 if body.enabled is not False else 0,
                None,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM webhooks WHERE webhook_id=?", (wid,)).fetchone()
    out = webhook_out(row)
    out["message"] = "Store secret now; it is shown only once on create."
    return out


@router.delete("/webhooks/{webhook_id}", status_code=204)
async def delete_webhook(
    webhook_id: str, request: Request, owner: dict = Depends(require_owner)
):
    store = _store(request)
    with store.conn() as c:
        row = c.execute(
            "SELECT webhook_id FROM webhooks WHERE webhook_id=? AND user_id=?",
            (webhook_id, owner["user_id"]),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "webhook not found", code="webhook_not_found")
        c.execute(
            "DELETE FROM webhooks WHERE webhook_id=? AND user_id=?",
            (webhook_id, owner["user_id"]),
        )
    return None
