from __future__ import annotations

import asyncio
import json
from typing import Any, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from access import require_owned_inbox
from auth import AuthContext, require_auth
from db import QuotaError, Store
from errors import raise_error
from idempotency import get_idempotency_key, guard, hash_body, lookup, remember
from serializers import (
    as_list,
    get_inbox,
    message_out,
    slice_by_page_token,
    thread_out,
)
from services.armor import scan_message
from services.events import enqueue_and_deliver
from services.extract import extracted_text, preview
from services.mail_policy import (
    MAX_RECIPIENTS,
    auth_results_failed,
    attachment_size,
    normalize_recipient,
    validate_outbound_attachments,
    validate_recipients,
)
from services.mail_send import build_and_send
from services.at_rest import seal_body_fields, seal_bytes, unseal_row
from services.retention import (
    ensure_storage_room,
    retention_cutoff_for_user,
    within_retention,
)
from timeutil import new_id, parse_utc, quota_day, utc_now

router = APIRouter(tags=["messages"])


class SendBody(BaseModel):
    to: Any
    subject: Optional[str] = None
    text: Optional[str] = None
    html: Optional[str] = None
    cc: Optional[Any] = None
    bcc: Optional[Any] = None
    reply_to: Optional[Any] = None
    labels: Optional[list[str]] = None
    attachments: Optional[list[dict[str, Any]]] = None
    headers: Optional[dict[str, str]] = None
    track_opens: Optional[bool] = None
    # vendor extension hooks (ignored by strict clients)
    cold_outreach: Optional[bool] = None
    list_unsubscribe: Optional[str] = None
    # plain (default) = server may at-rest seal; e2e = client-sealed enc:v2 only
    crypto_mode: Optional[str] = None


class ReplyBody(BaseModel):
    text: Optional[str] = None
    html: Optional[str] = None
    attachments: Optional[list[dict[str, Any]]] = None
    reply_all: Optional[bool] = None
    labels: Optional[list[str]] = None


class ForwardBody(BaseModel):
    to: Any
    subject: Optional[str] = None
    text: Optional[str] = None
    html: Optional[str] = None


class UpdateMessageBody(BaseModel):
    add_labels: Optional[list[str]] = None
    remove_labels: Optional[list[str]] = None


class BatchGetBody(BaseModel):
    message_ids: list[str]


class BatchUpdateBody(BaseModel):
    message_ids: list[str]
    add_labels: Optional[list[str]] = None
    remove_labels: Optional[list[str]] = None


def _store(request: Request) -> Store:
    return request.app.state.store


def _require_active_inbox(store: Store, auth: AuthContext, inbox_id: str):
    """Owned inbox that may still send (not deactivated)."""
    return require_owned_inbox(store, auth, inbox_id, require_active=True)


def _require_readable_inbox(store: Store, auth: AuthContext, inbox_id: str):
    """Owned inbox for read/update/delete (deactivated still readable)."""
    return require_owned_inbox(store, auth, inbox_id, require_active=False)


def _send_limits(store: Store, user_id: str, inbox_row=None) -> dict:
    from services.inbox_quota import account_limits, inbox_send_limit

    acct = account_limits(store, user_id)
    send_cap = (
        inbox_send_limit(inbox_row, store, user_id)
        if inbox_row is not None
        else acct["daily_send_limit"]
    )
    return {
        "daily_send_limit": send_cap,
        "daily_new_recipients": acct["daily_new_recipients_limit"],
    }


def _label_visible(auth: AuthContext, labels: list[str]) -> bool:
    mapping = {
        "spam": "label_spam_read",
        "trash": "label_trash_read",
        "blocked": "label_blocked_read",
        "unauthenticated": "label_unauthenticated_read",
    }
    from permissions import has_perm

    for lab, perm in mapping.items():
        if lab in labels and not has_perm(auth.permissions, perm):
            return False
    return True


def _assert_attachments(attachments) -> None:
    err = validate_outbound_attachments(attachments)
    if err:
        raise_error(422, "validation_error", err[1], code=err[0])


def _persist_outbound(
    store: Store,
    *,
    inbox,
    to: list[str],
    subject: str,
    text: Optional[str],
    html: Optional[str],
    cc=None,
    bcc=None,
    reply_to=None,
    labels=None,
    attachments=None,
    in_reply_to=None,
    references=None,
    thread_id: Optional[str] = None,
    track_opens: bool = False,
    extra_headers: Optional[dict[str, str]] = None,
    e2e: bool = False,
) -> dict:
    _assert_attachments(attachments)
    now = utc_now()
    mid = new_id("msg")
    tid = thread_id or new_id("thd")
    body_text = text or ""
    att_meta = []
    att_total = 0
    for a in attachments or []:
        sz = attachment_size(a) if isinstance(a, dict) else 0
        att_total += sz
        att_meta.append(
            {
                "attachment_id": new_id("att"),
                "filename": a.get("filename") or "attachment",
                "content_type": a.get("content_type") or "application/octet-stream",
                "size": sz,
            }
        )
    size = len((text or "").encode()) + len((html or "").encode()) + att_total
    # Keep newest: evict oldest projection mail until this send fits quota.
    ensure_storage_room(
        store, inbox["user_id"], size, inbox_id=inbox["inbox_id"], inbox_row=inbox
    )
    labs = list(labels or [])
    if "sent" not in labs:
        labs.append("sent")

    # open-tracking pixel (before send so remote clients load it)
    if track_opens:
        from config import PUBLIC_BASE

        pixel = f'<img src="{PUBLIC_BASE}/t/{mid}.gif" width="1" height="1" alt="" />'
        if html:
            if "</body>" in html.lower():
                idx = html.lower().rfind("</body>")
                html = html[:idx] + pixel + html[idx:]
            else:
                html = f"{html}{pixel}"
        else:
            html = f"<html><body><pre>{text or ''}</pre>{pixel}</body></html>"

    # Authenticate as this mailbox — Mailu rejects From≠SASL user (admin cannot send as inbox).
    smtp_pass = store.get_inbox_secret(inbox["inbox_id"]) or store.get_inbox_secret(inbox["email"])
    if not smtp_pass:
        raise_error(
            503,
            "smtp_unconfigured",
            "inbox has no SMTP credentials; recreate inbox or set mailbox password",
            code="smtp_unconfigured",
        )
    # Reserve quota before SMTP so concurrent sends cannot overshoot the daily cap.
    all_rcpt = list(to) + list(cc or []) + list(bcc or [])
    limits = _send_limits(store, inbox["user_id"], inbox)
    try:
        store.consume_send_quota(
            inbox["inbox_id"],
            [r.lower() for r in all_rcpt],
            limits["daily_send_limit"],
            limits["daily_new_recipients"],
        )
    except QuotaError as e:
        raise_error(429, e.code, e.message, code=e.code)
    try:
        send_mid = build_and_send(
            from_addr=inbox["email"],
            to=to,
            subject=subject or "",
            text=text,
            html=html,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to,
            in_reply_to=in_reply_to,
            references=references,
            attachments=attachments,
            message_id=mid,
            extra_headers=extra_headers,
            smtp_user=inbox["email"],
            smtp_password=smtp_pass,
            raise_on_error=True,
        )
    except Exception as e:
        try:
            store.refund_send_quota(inbox["inbox_id"], [r.lower() for r in all_rcpt])
        except Exception:
            pass
        raise_error(
            502,
            "smtp_error",
            f"SMTP submit failed: {e}",
            code="smtp_error",
            fix="Retry later; if it persists, check mailbox status or contact support",
        )
    message_id = send_mid or mid
    ext_mid = message_id if str(message_id).startswith("<") else f"<{message_id}>"
    prev = preview(text, html)
    if e2e:
        sealed = seal_body_fields(
            text=text,
            html=html,
            extracted_text=None,
            extracted_html=None,
            prefix="msg",
        )
    else:
        sealed = seal_body_fields(
            text=text,
            html=html,
            extracted_text=extracted_text(text),
            extracted_html=html,
            prefix="msg",
        )

    with store.conn() as c:
        if not thread_id:
            c.execute(
                "INSERT INTO threads(thread_id,inbox_id,labels_json,subject,preview,senders_json,recipients_json,"
                "last_message_id,message_count,size,timestamp,sent_timestamp,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    tid,
                    inbox["inbox_id"],
                    json.dumps([]),
                    subject,
                    prev,
                    json.dumps([inbox["email"]]),
                    json.dumps(to + (cc or [])),
                    message_id,
                    1,
                    size,
                    now,
                    now,
                    now,
                    now,
                ),
            )
        else:
            c.execute(
                "UPDATE threads SET last_message_id=?, message_count=message_count+1, size=size+?, "
                "timestamp=?, sent_timestamp=?, updated_at=?, preview=? WHERE thread_id=?",
                (message_id, size, now, now, now, prev, tid),
            )
        c.execute(
            "INSERT INTO messages(message_id,inbox_id,thread_id,labels_json,timestamp,from_addr,reply_to_json,"
            "to_json,cc_json,bcc_json,subject,preview,text,html,extracted_text,extracted_html,attachments_json,"
            "in_reply_to,references_json,track_opens,size,external_message_id,delivery_status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                message_id,
                inbox["inbox_id"],
                tid,
                json.dumps(labs),
                now,
                inbox["email"],
                json.dumps(reply_to) if reply_to else None,
                json.dumps(to),
                json.dumps(cc) if cc else None,
                json.dumps(bcc) if bcc else None,
                subject,
                prev,
                sealed["text"],
                sealed["html"],
                sealed["extracted_text"],
                sealed["extracted_html"],
                json.dumps(att_meta),
                in_reply_to,
                json.dumps(references) if references else None,
                1 if track_opens else 0,
                size,
                ext_mid,
                "accepted",
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchone()

    out = message_out(row)
    # Only "sent" = accepted by our MTA for relay. True delivery/bounce come from
    # /internal/delivery (DSN) — do NOT emit message.delivered here.
    accepted = dict(out)
    accepted["delivery"] = {"event": "accepted", "status": "accepted"}
    enqueue_and_deliver(
        store,
        user_id=inbox["user_id"],
        event_type="message.sent",
        payload=accepted,
        inbox_id=inbox["inbox_id"],
        workspace_id=inbox["workspace_id"],
    )
    # Local-domain recipients: project inbound immediately (IMAP dedupes via external_message_id).
    _project_local_recipients(
        store,
        from_inbox=inbox,
        to=to + (cc or []) + (bcc or []),
        subject=subject or "",
        text=text or "",
        html=html,
        external_message_id=ext_mid,
        in_reply_to=in_reply_to,
        references=references,
        attachments=attachments,
    )
    return out


def _project_local_recipients(
    store: Store,
    *,
    from_inbox,
    to: list[str],
    subject: str,
    text: str,
    html: Optional[str],
    external_message_id: str,
    in_reply_to=None,
    references=None,
    attachments=None,
) -> None:
    from config import MAIL_DOMAIN

    domain = MAIL_DOMAIN.lower()
    seen: set[str] = set()
    for addr in to:
        a = (addr or "").strip().lower()
        if not a or "@" not in a or a in seen:
            continue
        seen.add(a)
        if not a.endswith(f"@{domain}"):
            continue
        dest = get_inbox(store, a)
        if not dest or dest["status"] != "active":
            continue
        # Same-mailbox self-send still needs an unread inbound copy (SMTP+IMAP does this;
        # outbound "sent" row alone is not enough for Agents watching message.received).
        try:
            ingest_inbound(
                store,
                dest,
                from_addr=from_inbox["email"],
                to=[a],
                subject=subject,
                text=text,
                html=html,
                headers={"Message-ID": external_message_id},
                external_message_id=external_message_id,
                in_reply_to=in_reply_to,
                references=references,
                attachments=attachments,
                authentication_results={"spf": "pass", "dkim": "pass", "dmarc": "pass"},
                emit_webhook=True,
                backfill=False,
            )
        except Exception as e:
            import logging

            logging.getLogger("mail_api.local_project").warning(
                "local project failed dest=%s mid=%s: %s", a, external_message_id, e
            )


@router.post("/v0/inboxes/{inbox_id}/messages/send", status_code=201)
async def send_message(
    inbox_id: str,
    body: SendBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_send")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    # Auth + ownership before idempotency cache lookup (prevents cross-tenant cache reads).
    inbox = _require_active_inbox(store, auth, inbox_id)
    idem = get_idempotency_key(request)
    scope = f"send:{auth.user_id}:{inbox['inbox_id']}"
    req_hash = hash_body(body.model_dump(mode="json"))

    async def _do_send():
        if idem:
            cached = lookup(store, scope, idem, body_hash=req_hash)
            if cached:
                return cached

        to = [normalize_recipient(x) for x in as_list(body.to)]
        cc = [normalize_recipient(x) for x in (as_list(body.cc) if body.cc is not None else [])]
        bcc = [normalize_recipient(x) for x in (as_list(body.bcc) if body.bcc is not None else [])]
        all_rcpt = to + cc + bcc
        if not to:
            raise_error(422, "validation_error", "to is required", code="validation_error")
        for path_name, addrs in (("to", to), ("cc", cc), ("bcc", bcc)):
            bad = validate_recipients(
                addrs, path=path_name, check_deliverability=True
            )
            if bad:
                code, msg, errors = bad
                raise_error(
                    422,
                    "validation_error",
                    msg,
                    code=code,
                    fix="Use a real deliverable address (not example.com / .invalid)",
                    extra={"errors": errors},
                )
        if len(all_rcpt) > MAX_RECIPIENTS:
            raise_error(
                422,
                "validation_error",
                f"max {MAX_RECIPIENTS} recipients",
                code="too_many_recipients",
            )
        _assert_attachments(body.attachments)
        crypto_mode = (body.crypto_mode or "plain").strip().lower()
        if crypto_mode not in ("plain", "e2e"):
            raise_error(
                422,
                "validation_error",
                "crypto_mode must be plain|e2e",
                code="validation_error",
            )
        if crypto_mode == "e2e":
            from services.crypto_keys import assert_e2e_send

            assert_e2e_send(
                store,
                text=body.text,
                html=body.html,
                to=to,
                cc=cc,
                bcc=bcc,
            )
        extra_headers: dict[str, str] = {}
        if body.cold_outreach:
            if len(to) != 1 or cc or bcc:
                raise_error(
                    422,
                    "validation_error",
                    "cold_outreach requires exactly one recipient",
                    code="cold_outreach_one_to_one",
                )
            if not body.list_unsubscribe:
                raise_error(
                    422,
                    "validation_error",
                    "list_unsubscribe required for cold_outreach",
                    code="validation_error",
                )
            extra_headers["List-Unsubscribe"] = body.list_unsubscribe
            if body.list_unsubscribe.startswith("http"):
                extra_headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

        # list allow/block (org+inbox) — apply to to/cc/bcc
        with store.conn() as c:
            blocked = {
                r["entry"].lower()
                for r in c.execute(
                    "SELECT entry FROM list_entries WHERE list_type='block' AND direction='outbound' "
                    "AND user_id=? AND (inbox_id IS NULL OR inbox_id=? COLLATE NOCASE)",
                    (auth.user_id, inbox["inbox_id"]),
                ).fetchall()
            }
        to = [r for r in to if r.lower() not in blocked]
        cc = [r for r in cc if r.lower() not in blocked]
        bcc = [r for r in bcc if r.lower() not in blocked]
        if not to and not cc and not bcc:
            raise_error(403, "forbidden", "all recipients blocked", code="all_recipients_suppressed")
        if not to:
            raise_error(403, "forbidden", "all To recipients blocked", code="all_recipients_suppressed")

        sig = json.loads(inbox["signature_json"] or "null") if inbox["signature_json"] else None
        text = body.text or ""
        html = body.html
        # Never mutate client-sealed e2e ciphertext (signature / open-tracking would break it).
        if crypto_mode != "e2e" and sig and isinstance(sig, dict):
            if sig.get("text") and (sig["text"] not in text):
                text = f"{text}\n\n{sig['text']}"
            if html and sig.get("html") and sig["html"] not in html:
                html = f"{html}<br/><br/>{sig['html']}"

        # SMTP AUTH callbacks hit /internal/smtp/check on this same process — must not
        # block the event loop or AUTH deadlocks into 454 Temporary authentication failure.
        out = await asyncio.to_thread(
            _persist_outbound,
            store,
            inbox=inbox,
            to=to,
            subject=body.subject or "",
            text=text,
            html=html,
            cc=cc,
            bcc=bcc,
            reply_to=as_list(body.reply_to) if body.reply_to is not None else None,
            labels=body.labels,
            attachments=body.attachments,
            track_opens=bool(body.track_opens) if crypto_mode != "e2e" else False,
            extra_headers=extra_headers or None,
            e2e=(crypto_mode == "e2e"),
        )
        if idem:
            remember(store, scope, idem, 201, out, body_hash=req_hash)
        return out

    if idem:
        lock = await guard(scope, idem)
        async with lock:
            return await _do_send()
    return await _do_send()


def _get_msg(store, inbox_id, message_id):
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
            (inbox_id, message_id),
        ).fetchone()
    return unseal_row(row) if row else None


def _require_retained_msg(store, inbox, row):
    if not row:
        return None
    cutoff = retention_cutoff_for_user(store, inbox["user_id"])
    if not within_retention(row["timestamp"], cutoff):
        return None
    return row


@router.get("/v0/inboxes/{inbox_id}/messages")
async def list_messages(
    inbox_id: str,
    request: Request,
    limit: int = 50,
    page_token: Optional[str] = None,
    labels: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    # deactivated still allows read of existing mail
    inbox = _require_readable_inbox(store, auth, inbox_id)
    limit = max(1, min(limit, 100))
    want = [x for x in (labels.split(",") if labels else []) if x]
    cutoff = retention_cutoff_for_user(store, inbox["user_id"])
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE AND timestamp>=? "
            "ORDER BY timestamp DESC, message_id DESC",
            (inbox["inbox_id"], cutoff),
        ).fetchall()
    filtered = []
    for r in rows:
        labs = json.loads(r["labels_json"] or "[]")
        if not _label_visible(auth, labs):
            continue
        if want and not all(w in labs for w in want):
            continue
        filtered.append(r)
    page, nxt, total = slice_by_page_token(
        filtered, limit=limit, page_token=page_token, ts_key="timestamp", id_key="message_id"
    )
    return {
        "count": total,
        "limit": limit,
        "next_page_token": nxt,
        "messages": [message_out(r) for r in page],
    }


@router.get("/v0/inboxes/{inbox_id}/messages/search")
async def search_messages(
    inbox_id: str,
    request: Request,
    q: str = "",
    limit: int = 50,
    page_token: Optional[str] = None,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, inbox_id)
    like = f"%{q}%"
    q_lower = (q or "").lower()
    cutoff = retention_cutoff_for_user(store, inbox["user_id"])
    with store.conn() as c:
        # Body is at-rest encrypted — SQL LIKE only on plaintext metadata;
        # plaintext body match is done after unseal below.
        rows = c.execute(
            "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE AND timestamp>=? AND ("
            "subject LIKE ? OR from_addr LIKE ? OR to_json LIKE ?) "
            "ORDER BY timestamp DESC, message_id DESC LIMIT 500",
            (inbox["inbox_id"], cutoff, like, like, like),
        ).fetchall()
        if q_lower:
            more = c.execute(
                "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE AND timestamp>=? "
                "ORDER BY timestamp DESC, message_id DESC LIMIT 500",
                (inbox["inbox_id"], cutoff),
            ).fetchall()
            seen = {r["message_id"] for r in rows}
            for r in more:
                if r["message_id"] in seen:
                    continue
                body = unseal_row(r)
                blob = f"{body.get('text') or ''} {body.get('html') or ''}".lower()
                if q_lower in blob:
                    rows.append(r)
                    seen.add(r["message_id"])
    visible = [r for r in rows if _label_visible(auth, json.loads(r["labels_json"] or "[]"))]
    # Keep DESC order after possible append from body search.
    visible.sort(key=lambda r: (str(r["timestamp"] or ""), str(r["message_id"] or "")), reverse=True)
    page, nxt, total = slice_by_page_token(
        visible, limit=limit, page_token=page_token, ts_key="timestamp", id_key="message_id"
    )
    out_msgs = []
    for r in page:
        m = message_out(r)
        m["highlights"] = {"subject": q} if q and q.lower() in (r["subject"] or "").lower() else {}
        out_msgs.append(m)
    return {
        "count": total,
        "limit": limit,
        "next_page_token": nxt,
        "messages": out_msgs,
    }


@router.get("/v0/inboxes/{inbox_id}/messages/{message_id}")
async def get_message(
    inbox_id: str,
    message_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, inbox_id)
    row = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], message_id))
    if not row or not _label_visible(auth, json.loads(row["labels_json"] or "[]")):
        raise_error(404, "not_found", "message not found", code="message_not_found")
    return message_out(row)


@router.patch("/v0/inboxes/{inbox_id}/messages/{message_id}")
async def update_message(
    inbox_id: str,
    message_id: str,
    body: UpdateMessageBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_update")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, inbox_id)
    row = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], message_id))
    if not row:
        raise_error(404, "not_found", "message not found", code="message_not_found")
    labs = set(json.loads(row["labels_json"] or "[]"))
    for x in body.add_labels or []:
        labs.add(x)
    for x in body.remove_labels or []:
        labs.discard(x)
    now = utc_now()
    with store.conn() as c:
        c.execute(
            "UPDATE messages SET labels_json=?, updated_at=? WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
            (json.dumps(sorted(labs)), now, inbox["inbox_id"], message_id),
        )
        row = c.execute(
            "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
            (inbox["inbox_id"], message_id),
        ).fetchone()
    return message_out(row)


@router.delete("/v0/inboxes/{inbox_id}/messages/{message_id}", status_code=204)
async def delete_message(
    inbox_id: str,
    message_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_delete")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, inbox_id)
    with store.conn() as c:
        c.execute(
            "DELETE FROM messages WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
            (inbox["inbox_id"], message_id),
        )
    return None


@router.post("/v0/inboxes/{inbox_id}/messages/{message_id}/reply", status_code=201)
@router.post("/v0/inboxes/{inbox_id}/messages/{message_id}/reply-all", status_code=201)
async def reply_message(
    inbox_id: str,
    message_id: str,
    body: ReplyBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_send")
    if not auth.unrestricted:
        # bearer keys reply with message_send; message_reply is for pubkey mode
        pass
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = _require_active_inbox(store, auth, inbox_id)
    src = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], message_id))
    if not src:
        raise_error(404, "not_found", "message not found", code="message_not_found")
    to = [src["from_addr"]]
    cc = []
    if request.url.path.endswith("reply-all") or body.reply_all:
        cc = [x for x in (json.loads(src["to_json"] or "[]") + json.loads(src["cc_json"] or "[]")) if x.lower() != inbox["email"].lower()]
    subject = src["subject"] or ""
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"
    refs = json.loads(src["references_json"] or "[]") or []
    refs = list(refs) + [src["message_id"]]
    limits = _send_limits(store, auth.user_id, inbox)
    try:
        store.check_send_quota(
            inbox["inbox_id"],
            [t.lower() for t in to + cc],
            limits["daily_send_limit"],
            limits["daily_new_recipients"],
        )
    except QuotaError as e:
        raise_error(429, e.code, e.message, code=e.code)
    return await asyncio.to_thread(
        _persist_outbound,
        store,
        inbox=inbox,
        to=to,
        subject=subject,
        text=body.text,
        html=body.html,
        cc=cc,
        labels=body.labels,
        attachments=body.attachments,
        in_reply_to=src["message_id"],
        references=refs,
        thread_id=src["thread_id"],
    )


@router.post("/v0/inboxes/{inbox_id}/messages/{message_id}/forward", status_code=201)
async def forward_message(
    inbox_id: str,
    message_id: str,
    body: ForwardBody,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_send")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = _require_active_inbox(store, auth, inbox_id)
    src = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], message_id))
    if not src:
        raise_error(404, "not_found", "message not found", code="message_not_found")
    to = [normalize_recipient(x) for x in as_list(body.to)]
    if not to:
        raise_error(422, "validation_error", "to is required", code="validation_error")
    bad = validate_recipients(to, path="to", check_deliverability=True)
    if bad:
        code, msg, errors = bad
        raise_error(
            422,
            "validation_error",
            msg,
            code=code,
            fix="Use a real deliverable address (not example.com / .invalid)",
            extra={"errors": errors},
        )
    if len(to) > MAX_RECIPIENTS:
        raise_error(
            422,
            "validation_error",
            f"max {MAX_RECIPIENTS} recipients",
            code="too_many_recipients",
        )
    subject = body.subject or (f"Fwd: {src['subject']}" if src["subject"] else "Fwd:")
    text = body.text or f"\n\n---------- Forwarded message ----------\n{src['text'] or ''}"
    html = body.html or src["html"]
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
    return await asyncio.to_thread(
        _persist_outbound,
        store,
        inbox=inbox,
        to=to,
        subject=subject,
        text=text,
        html=html,
        thread_id=None,
    )


@router.get("/v0/inboxes/{inbox_id}/messages/{message_id}/raw")
async def get_raw(
    inbox_id: str,
    message_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    inbox_id = unquote(inbox_id)
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, inbox_id)
    row = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], message_id))
    if not row:
        raise_error(404, "not_found", "message not found", code="message_not_found")
    raw = (
        f"Message-ID: <{row['message_id']}>\r\nFrom: {row['from_addr']}\r\n"
        f"To: {', '.join(json.loads(row['to_json'] or '[]'))}\r\nSubject: {row['subject'] or ''}\r\n\r\n"
        f"{row['text'] or ''}"
    )
    return {
        "message_id": row["message_id"],
        "size": len(raw.encode()),
        "download_url": f"{request.app.state.public_base}/v0/inboxes/{inbox['inbox_id']}/messages/{message_id}/raw",
        "expires_at": None,
        "raw": raw,
    }


@router.get("/v0/inboxes/{inbox_id}/messages/{message_id}/attachments/{attachment_id}")
async def get_attachment(
    inbox_id: str,
    message_id: str,
    attachment_id: str,
    request: Request,
    auth: AuthContext = Depends(require_auth),
):
    auth.require("message_read")
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, unquote(inbox_id))
    row = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], message_id))
    if not row:
        raise_error(404, "not_found", "message not found", code="message_not_found")
    for att in json.loads(row["attachments_json"] or "[]"):
        if att.get("attachment_id") == attachment_id:
            return _attachment_out(att, request, inbox_id=inbox["inbox_id"], message_id=message_id)
    raise_error(404, "not_found", "attachment not found", code="attachment_not_found")


def _attachment_out(att: dict, request: Request, *, inbox_id: str, message_id: str | None = None) -> dict:
    aid = att.get("attachment_id") or "att"
    base = request.app.state.public_base.rstrip("/")
    path = f"/v0/inboxes/{inbox_id}/messages/{message_id}/attachments/{aid}" if message_id else f"/v0/inboxes/{inbox_id}/attachments/{aid}"
    return {
        "attachment_id": aid,
        "filename": att.get("filename") or "attachment",
        "content_type": att.get("content_type") or "application/octet-stream",
        "size": int(att.get("size") or 0),
        "download_url": f"{base}{path}",
        "expires_at": None,
    }


@router.post("/v0/inboxes/{inbox_id}/messages/batch-get")
async def batch_get(inbox_id: str, body: BatchGetBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("message_read")
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, unquote(inbox_id))
    msgs = []
    for mid in body.message_ids:
        row = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], mid))
        if row and _label_visible(auth, json.loads(row["labels_json"] or "[]")):
            msgs.append(message_out(row))
    return {"count": len(msgs), "limit": max(len(msgs), 100), "next_page_token": None, "messages": msgs}


@router.post("/v0/inboxes/{inbox_id}/messages/batch-update")
async def batch_update(inbox_id: str, body: BatchUpdateBody, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("message_update")
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, unquote(inbox_id))
    out = []
    updates = []
    for mid in body.message_ids:
        row = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], mid))
        if not row:
            continue
        labs = set(json.loads(row["labels_json"] or "[]"))
        for x in body.add_labels or []:
            labs.add(x)
        for x in body.remove_labels or []:
            labs.discard(x)
        with store.conn() as c:
            c.execute(
                "UPDATE messages SET labels_json=?, updated_at=? "
                "WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
                (json.dumps(sorted(labs)), utc_now(), inbox["inbox_id"], mid),
            )
            row = c.execute(
                "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
                (inbox["inbox_id"], mid),
            ).fetchone()
        msg = message_out(row)
        out.append(msg)
        updates.append({"message_id": mid, "message": msg, "status": "updated"})
    return {
        "count": len(out),
        "limit": max(len(out), 100),
        "next_page_token": None,
        "messages": out,
        "updates": updates,
    }


@router.post("/v0/inboxes/{inbox_id}/messages/{message_id}/agent-armor/feedback", status_code=201)
async def armor_feedback(inbox_id: str, message_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("message_read")
    _require_readable_inbox(_store(request), auth, unquote(inbox_id))
    from timeutil import new_id, utc_now as _now

    body = {}
    try:
        body = await request.json()
    except Exception:
        body = {}
    fid = new_id("fb")
    return {
        "feedback_id": fid,
        "feedback": body.get("feedback") or body.get("verdict") or "unspecified",
        "actor": {"api_key_id": auth.api_key_id, "user_id": auth.user_id},
        "original_verdict": body.get("original_verdict") or "unknown",
        "model": body.get("model") or "llmworld",
        "created_at": _now(),
        "ok": True,
        "message_id": message_id,
    }


@router.post("/v0/inboxes/{inbox_id}/messages/{message_id}/agent-armor/release")
async def armor_release(inbox_id: str, message_id: str, request: Request, auth: AuthContext = Depends(require_auth)):
    auth.require("agent_armor_release")
    store = _store(request)
    inbox = _require_readable_inbox(store, auth, unquote(inbox_id))
    row = _require_retained_msg(store, inbox, _get_msg(store, inbox["inbox_id"], message_id))
    if not row:
        raise_error(404, "not_found", "message not found", code="message_not_found")
    armor = json.loads(row["agent_armor_json"] or "{}")
    original = armor.get("verdict") or armor.get("status") or "held"
    armor["status"] = "released"
    armor["held"] = False
    with store.conn() as c:
        c.execute(
            "UPDATE messages SET agent_armor_json=?, updated_at=? "
            "WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
            (json.dumps(armor), utc_now(), inbox["inbox_id"], message_id),
        )
        row = c.execute(
            "SELECT * FROM messages WHERE inbox_id=? COLLATE NOCASE AND message_id=?",
            (inbox["inbox_id"], message_id),
        ).fetchone()
    out = message_out(row)
    out["manual_override"] = {
        "override_id": new_id("ovr"),
        "actor": {"api_key_id": auth.api_key_id},
        "reason": "api_release",
        "original_verdict": original,
        "released_at": utc_now(),
    }
    enqueue_and_deliver(
        store,
        user_id=auth.user_id,
        event_type="message.security.override",
        payload=out,
        inbox_id=inbox["inbox_id"],
    )
    return out


def _save_inbound_attachments(store: Store, inbox_id: str, message_id: str, attachments: Optional[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    from pathlib import Path

    from config import ATTACH_DIR

    meta: list[dict[str, Any]] = []
    if not attachments:
        return meta
    base = (Path(ATTACH_DIR) / inbox_id / message_id).resolve()
    base.mkdir(parents=True, exist_ok=True)
    max_total = 25 * 1024 * 1024  # 25 MiB per message
    max_files = 20
    running = 0
    for i, att in enumerate(attachments):
        if i >= max_files:
            break
        raw = att.get("content") or b""
        if isinstance(raw, str):
            import base64

            raw = base64.b64decode(raw)
        if running + len(raw) > max_total:
            break
        running += len(raw)
        filename = Path(att.get("filename") or f"part-{i}").name or f"part-{i}"
        path = (base / f"{i}_{filename}").resolve()
        if not str(path).startswith(str(base)):
            filename = f"part-{i}"
            path = base / f"{i}_{filename}"
        path.write_bytes(seal_bytes(raw, context=f"att:{message_id}:{i}"))
        meta.append(
            {
                "attachment_id": f"{message_id}:{i}",
                "filename": filename,
                "content_type": att.get("content_type") or "application/octet-stream",
                "size": len(raw),
                "path": str(path),
            }
        )
    return meta


# Internal helper used by inbound ingest / extensions / IMAP sync
def project_smtp_sent(
    store: Store,
    inbox,
    *,
    to: list[str],
    subject: str,
    text: str = "",
    html: Optional[str] = None,
    cc: Optional[list[str]] = None,
    from_addr: Optional[str] = None,
    external_message_id: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[list[str]] = None,
    attachments: Optional[list[dict[str, Any]]] = None,
    timestamp: Optional[str] = None,
    imap_uid: Optional[int] = None,
    emit_webhook: bool = True,
    backfill: bool = False,
) -> Optional[dict]:
    """Project an SMTP-submitted message from IMAP Sent into the outbound store.

    Dedupes against existing sent rows (API path already persisted). Counts quota
    and emits message.sent only for non-backfill SMTP-only mail.
    """
    ext_mid = (external_message_id or "").strip() or None
    if ext_mid:
        with store.conn() as c:
            rows = c.execute(
                "SELECT message_id, labels_json FROM messages "
                "WHERE inbox_id=? COLLATE NOCASE AND external_message_id=?",
                (inbox["inbox_id"], ext_mid),
            ).fetchall()
        for r in rows:
            labs = json.loads(r["labels_json"] or "[]")
            if "sent" in labs:
                # Already projected (API send or prior Sent sync).
                with store.conn() as c:
                    row = c.execute(
                        "SELECT * FROM messages WHERE message_id=?", (r["message_id"],)
                    ).fetchone()
                return message_out(row) if row else None

    now = timestamp or utc_now()
    mid = new_id("msg")
    tid = new_id("thd")
    to_addrs = [a for a in (to or []) if a]
    cc_addrs = [a for a in (cc or []) if a]
    if not to_addrs:
        to_addrs = [inbox["email"]]
    att_meta: list[dict[str, Any]] = []
    att_total = 0
    for a in attachments or []:
        sz = attachment_size(a) if isinstance(a, dict) else 0
        att_total += sz
        att_meta.append(
            {
                "attachment_id": new_id("att"),
                "filename": (a.get("filename") if isinstance(a, dict) else None) or "attachment",
                "content_type": (
                    (a.get("content_type") if isinstance(a, dict) else None)
                    or "application/octet-stream"
                ),
                "size": sz,
            }
        )
    size = len((text or "").encode()) + len((html or "").encode()) + att_total
    ensure_storage_room(
        store, inbox["user_id"], size, inbox_id=inbox["inbox_id"], inbox_row=inbox
    )
    sealed = seal_body_fields(
        text=text,
        html=html,
        extracted_text=extracted_text(text),
        extracted_html=html,
        prefix="msg",
    )
    sender = (from_addr or inbox["email"]).strip() or inbox["email"]
    with store.conn() as c:
        c.execute(
            "INSERT INTO threads(thread_id,inbox_id,labels_json,subject,preview,senders_json,recipients_json,"
            "last_message_id,message_count,size,timestamp,sent_timestamp,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                tid,
                inbox["inbox_id"],
                json.dumps([]),
                subject,
                preview(text, html),
                json.dumps([sender]),
                json.dumps(to_addrs + cc_addrs),
                mid,
                1,
                size,
                now,
                now,
                now,
                now,
            ),
        )
        c.execute(
            "INSERT INTO messages(message_id,inbox_id,thread_id,labels_json,timestamp,from_addr,reply_to_json,"
            "to_json,cc_json,bcc_json,subject,preview,text,html,extracted_text,extracted_html,attachments_json,"
            "in_reply_to,references_json,track_opens,size,external_message_id,imap_uid,delivery_status,"
            "created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                mid,
                inbox["inbox_id"],
                tid,
                json.dumps(["sent"]),
                now,
                sender,
                None,
                json.dumps(to_addrs),
                json.dumps(cc_addrs) if cc_addrs else None,
                None,
                subject,
                preview(text, html),
                sealed["text"],
                sealed["html"],
                sealed["extracted_text"],
                sealed["extracted_html"],
                json.dumps(att_meta),
                in_reply_to,
                json.dumps(references) if references else None,
                0,
                size,
                ext_mid,
                imap_uid,
                "accepted",
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM messages WHERE message_id=?", (mid,)).fetchone()

    # Count Beijing-today mail even on first Sent backfill (older history still skipped).
    # Webhooks stay off for backfill to avoid flooding.
    msg_dt = parse_utc(timestamp or now) or parse_utc(utc_now())
    should_count = (not backfill) or (quota_day(msg_dt) == quota_day())
    if should_count:
        limits = _send_limits(store, inbox["user_id"], inbox)
        try:
            store.consume_send_quota(
                inbox["inbox_id"],
                [r.lower() for r in to_addrs + cc_addrs],
                limits["daily_send_limit"],
                limits["daily_new_recipients"],
            )
        except QuotaError:
            pass
    if emit_webhook and not backfill:
        out = message_out(row)
        accepted = dict(out)
        accepted["delivery"] = {"event": "accepted", "status": "accepted"}
        enqueue_and_deliver(
            store,
            user_id=inbox["user_id"],
            event_type="message.sent",
            payload=accepted,
            inbox_id=inbox["inbox_id"],
            workspace_id=inbox["workspace_id"],
        )

    return message_out(row)


def ingest_inbound(
    store: Store,
    inbox,
    *,
    from_addr: str,
    to: list[str],
    subject: str,
    text: str = "",
    html: str = None,
    headers=None,
    external_message_id: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[list[str]] = None,
    attachments: Optional[list[dict[str, Any]]] = None,
    authentication_results: Optional[dict] = None,
    timestamp: Optional[str] = None,
    imap_uid: Optional[int] = None,
    emit_webhook: bool = True,
    backfill: bool = False,
    cc: Optional[list[str]] = None,
    bcc: Optional[list[str]] = None,
):
    now = timestamp or utc_now()
    mid = new_id("msg")
    auth_results = authentication_results or {"spf": "none", "dkim": "none", "dmarc": "none"}
    auth_fail = auth_results_failed(auth_results)
    # Auth fail: shell only — drop body/attachments (Grok Bot–style downgrade).
    store_text, store_html = text, html
    store_attachments = attachments
    if auth_fail:
        store_text = ""
        store_html = None
        store_attachments = None
    armor = scan_message(store_text, store_html)
    if auth_fail:
        armor = {
            **armor,
            "status": "unauthenticated",
            "held": True,
            "reasons": list(dict.fromkeys((armor.get("reasons") or []) + ["auth_failed"])),
            "body_stripped": True,
        }
    labels = ["unread"]
    if armor.get("held"):
        labels.append("security_review")
    if auth_fail:
        labels.append("unauthenticated")

    if external_message_id:
        with store.conn() as c:
            # Dedup inbound only against existing *inbound* rows. An outbound/sent
            # copy with the same Message-ID must not block unread projection
            # (API self-send / same-domain delivery).
            candidates = c.execute(
                "SELECT message_id, labels_json FROM messages "
                "WHERE inbox_id=? COLLATE NOCASE AND external_message_id=?",
                (inbox["inbox_id"], external_message_id),
            ).fetchall()
            for ex in candidates:
                labs = json.loads(ex["labels_json"] or "[]")
                if "sent" in labs and "unread" not in labs:
                    continue
                row = c.execute(
                    "SELECT * FROM messages WHERE message_id=?", (ex["message_id"],)
                ).fetchone()
                return message_out(row)

    tid = new_id("thd")
    # Persist attachments first so size is known, then evict oldest if needed (keep newest).
    att_meta = _save_inbound_attachments(store, inbox["inbox_id"], mid, store_attachments)
    size = len((store_text or "").encode()) + sum(a.get("size") or 0 for a in att_meta)
    ensure_storage_room(
        store, inbox["user_id"], size, inbox_id=inbox["inbox_id"], inbox_row=inbox
    )
    pv = preview(store_text, store_html) if not auth_fail else "[unauthenticated: body stripped]"
    sealed = seal_body_fields(
        text=store_text,
        html=store_html,
        extracted_text=extracted_text(store_text),
        extracted_html=store_html,
        prefix="msg",
    )

    with store.conn() as c:
        if in_reply_to:
            parent = c.execute(
                "SELECT thread_id FROM messages WHERE inbox_id=? COLLATE NOCASE "
                "AND (external_message_id=? OR message_id=? OR headers_json LIKE ?) LIMIT 1",
                (inbox["inbox_id"], in_reply_to, in_reply_to.strip("<>"), f"%{in_reply_to}%"),
            ).fetchone()
            if parent:
                tid = parent["thread_id"]

        existing_thread = c.execute(
            "SELECT thread_id FROM threads WHERE thread_id=?", (tid,)
        ).fetchone()
        if not existing_thread:
            c.execute(
                "INSERT INTO threads(thread_id,inbox_id,labels_json,subject,preview,senders_json,recipients_json,"
                "last_message_id,message_count,size,timestamp,received_timestamp,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    tid,
                    inbox["inbox_id"],
                    json.dumps([]),
                    subject,
                    pv,
                    json.dumps([from_addr]),
                    json.dumps(list(to) + [a for a in (cc or []) if a]),
                    mid,
                    1,
                    size,
                    now,
                    now,
                    now,
                    now,
                ),
            )
        else:
            c.execute(
                "UPDATE threads SET last_message_id=?, message_count=message_count+1, size=size+?, "
                "timestamp=?, received_timestamp=?, updated_at=?, preview=? WHERE thread_id=?",
                (mid, size, now, now, now, pv, tid),
            )

        cc_addrs = [a for a in (cc or []) if a]
        bcc_addrs = [a for a in (bcc or []) if a]
        c.execute(
            "INSERT INTO messages(message_id,inbox_id,thread_id,labels_json,timestamp,from_addr,to_json,cc_json,bcc_json,"
            "subject,preview,text,html,extracted_text,extracted_html,attachments_json,in_reply_to,references_json,"
            "headers_json,authentication_results_json,agent_armor_json,size,external_message_id,imap_uid,"
            "created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                mid,
                inbox["inbox_id"],
                tid,
                json.dumps(labels),
                now,
                from_addr,
                json.dumps(to),
                json.dumps(cc_addrs) if cc_addrs else None,
                json.dumps(bcc_addrs) if bcc_addrs else None,
                subject,
                pv,
                sealed["text"],
                sealed["html"],
                sealed["extracted_text"],
                sealed["extracted_html"],
                json.dumps(att_meta),
                in_reply_to,
                json.dumps(references) if references else None,
                json.dumps(headers or {}),
                json.dumps(auth_results),
                json.dumps(armor),
                size,
                external_message_id,
                imap_uid,
                utc_now(),
                utc_now(),
            ),
        )
        row = c.execute("SELECT * FROM messages WHERE message_id=?", (mid,)).fetchone()
    try:
        from services.contacts import upsert_seen

        upsert_seen(
            store,
            inbox["user_id"],
            from_addr,
            inbox_id=inbox["inbox_id"],
            when=now,
        )
    except Exception:
        pass
    # Backfill / silent ingest: persist only — no webhook storm.
    if not emit_webhook or backfill:
        return message_out(row)
    # Auth-failed / held mail: do not fire normal message.received (no agent auto-wake).
    if auth_fail or armor.get("held"):
        evt = "message.security.review"
    else:
        evt = "message.received"
    payload = message_out(row)
    if backfill:
        payload["backfill"] = True
    enqueue_and_deliver(
        store,
        user_id=inbox["user_id"],
        event_type=evt,
        payload=payload,
        inbox_id=inbox["inbox_id"],
        workspace_id=inbox["workspace_id"],
    )
    return message_out(row)
