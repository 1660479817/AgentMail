"""IMAP inbound sync: Mailu → mail-api message store."""

from __future__ import annotations

import email
import email.policy
import imaplib
import json
import logging
import ssl
import threading
import time
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from typing import Any, Optional

from config import ENV
from db import Store
from timeutil import utc_now

log = logging.getLogger("inbound_sync")

_stop = threading.Event()
_thread: Optional[threading.Thread] = None


def _enabled() -> bool:
    return ENV.get("INBOUND_SYNC_ENABLED", "1") not in ("0", "false", "False")


def _interval() -> int:
    try:
        return max(15, int(ENV.get("INBOUND_SYNC_INTERVAL_SEC", "60")))
    except ValueError:
        return 60


def _imap_host() -> str:
    return ENV.get("IMAP_HOST", "agentmail.llmworld.net")


def _imap_port() -> int:
    try:
        return int(ENV.get("IMAP_PORT", "993"))
    except ValueError:
        return 993


def _decode_hdr(raw: Optional[str]) -> str:
    if not raw:
        return ""
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return raw


def _addrs(msg: email.message.Message, header: str) -> list[str]:
    from email.utils import getaddresses

    return [a for _, a in getaddresses(msg.get_all(header, [])) if a]


def _body_parts(msg: email.message.Message) -> tuple[str, Optional[str], list[dict[str, Any]]]:
    text, html = "", None
    attachments: list[dict[str, Any]] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp:
                try:
                    text = part.get_content()
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            elif ctype == "text/html" and "attachment" not in disp:
                try:
                    html = part.get_content()
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    html = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            elif "attachment" in disp or part.get_filename():
                raw = part.get_payload(decode=True) or b""
                attachments.append(
                    {
                        "filename": part.get_filename() or "attachment",
                        "content_type": ctype,
                        "content": raw,
                    }
                )
    else:
        ctype = msg.get_content_type()
        try:
            content = msg.get_content()
        except Exception:
            payload = msg.get_payload(decode=True) or b""
            content = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
        if ctype == "text/html":
            html = content
        else:
            text = content
    return text or "", html, attachments


def _auth_results(msg: email.message.Message) -> dict[str, str]:
    ar = msg.get("Authentication-Results") or ""
    out = {"spf": "none", "dkim": "none", "dmarc": "none"}
    low = ar.lower()
    for k in ("spf", "dkim", "dmarc"):
        if f"{k}=pass" in low:
            out[k] = "pass"
        elif f"{k}=fail" in low:
            out[k] = "fail"
        elif f"{k}=softfail" in low:
            out[k] = "softfail"
    return out


def _uidvalidity(M: imaplib.IMAP4_SSL, folder: str) -> int:
    import re

    typ, data = M.status(folder, "(UIDVALIDITY)")
    if typ == "OK" and data and data[0]:
        m = re.search(rb"UIDVALIDITY\s+(\d+)", data[0])
        if m:
            return int(m.group(1))
    return 0


def _parse_msg_meta(msg: email.message.Message, email_addr: str):
    text, html, atts = _body_parts(msg)
    from_addrs = _addrs(msg, "From")
    to_addrs = _addrs(msg, "To") or [email_addr]
    cc_addrs = _addrs(msg, "Cc")
    subject = _decode_hdr(msg.get("Subject"))
    in_reply_to = (msg.get("In-Reply-To") or "").strip() or None
    refs_raw = msg.get("References") or ""
    references = [r for r in refs_raw.split() if r] if refs_raw else None
    headers = {k: _decode_hdr(v) for k, v in msg.items()}
    try:
        ts = parsedate_to_datetime(msg.get("Date")).isoformat()
    except Exception:
        ts = None
    ext_id = (msg.get("Message-ID") or "").strip()
    return {
        "text": text,
        "html": html,
        "atts": atts,
        "from_addrs": from_addrs,
        "to_addrs": to_addrs,
        "cc_addrs": cc_addrs,
        "subject": subject,
        "in_reply_to": in_reply_to,
        "references": references,
        "headers": headers,
        "ts": ts,
        "ext_id": ext_id,
    }


def _sync_folder_inbound(
    store: Store,
    M: imaplib.IMAP4_SSL,
    inbox_row,
    email_addr: str,
) -> int:
    from routers.messages import ingest_inbound

    inbox_id = inbox_row["inbox_id"]
    typ, _ = M.select("INBOX")
    if typ != "OK":
        return 0
    uidvalidity = _uidvalidity(M, "INBOX")
    with store.conn() as c:
        st = c.execute(
            "SELECT uidvalidity, last_uid FROM inboxes WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()
    last_uid = 0
    if st:
        if int(st["uidvalidity"] or 0) != uidvalidity:
            last_uid = 0
        else:
            last_uid = int(st["last_uid"] or 0)
    is_backfill = last_uid == 0
    criteria = f"(UID {last_uid + 1}:*)" if last_uid > 0 else "ALL"
    typ, data = M.uid("SEARCH", None, criteria)
    if typ != "OK" or not data or not data[0]:
        return 0
    uids = [int(x) for x in data[0].split() if x.isdigit()]
    uids = [u for u in uids if u > last_uid]
    max_uid = last_uid
    imported = 0
    for uid in uids:
        typ, fetched = M.uid("FETCH", str(uid), "(RFC822)")
        if typ != "OK" or not fetched or not fetched[0]:
            continue
        raw = fetched[0][1] if isinstance(fetched[0], tuple) else None
        if not raw:
            continue
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        meta = _parse_msg_meta(msg, email_addr)
        ext_id = meta["ext_id"]
        if ext_id:
            with store.conn() as c:
                rows = c.execute(
                    "SELECT labels_json FROM messages "
                    "WHERE inbox_id=? COLLATE NOCASE AND external_message_id=?",
                    (inbox_id, ext_id),
                ).fetchall()
            already_inbound = False
            for r in rows:
                labs = json.loads(r["labels_json"] or "[]")
                if not ("sent" in labs and "unread" not in labs):
                    already_inbound = True
                    break
            if already_inbound:
                max_uid = max(max_uid, uid)
                continue
        ingest_inbound(
            store,
            inbox_row,
            from_addr=meta["from_addrs"][0] if meta["from_addrs"] else "unknown@unknown",
            to=meta["to_addrs"],
            cc=meta["cc_addrs"] or None,
            subject=meta["subject"],
            text=meta["text"],
            html=meta["html"],
            headers=meta["headers"],
            external_message_id=ext_id or None,
            in_reply_to=meta["in_reply_to"],
            references=meta["references"],
            attachments=meta["atts"],
            authentication_results=_auth_results(msg),
            timestamp=meta["ts"],
            imap_uid=uid,
            emit_webhook=not is_backfill,
            backfill=is_backfill,
        )
        imported += 1
        max_uid = max(max_uid, uid)
    with store.conn() as c:
        c.execute(
            "UPDATE inboxes SET uidvalidity=?, last_uid=?, updated_at=?"
            " WHERE inbox_id=? COLLATE NOCASE",
            (uidvalidity, max_uid, utc_now(), inbox_id),
        )
    return imported


def _sync_folder_sent(
    store: Store,
    M: imaplib.IMAP4_SSL,
    inbox_row,
    email_addr: str,
) -> int:
    from routers.messages import project_smtp_sent

    inbox_id = inbox_row["inbox_id"]
    typ, _ = M.select("Sent")
    if typ != "OK":
        # Folder may not exist yet (no SMTP sends).
        return 0
    uidvalidity = _uidvalidity(M, "Sent")
    with store.conn() as c:
        st = c.execute(
            "SELECT sent_uidvalidity, sent_last_uid FROM inboxes"
            " WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()
    last_uid = 0
    if st:
        keys = st.keys() if hasattr(st, "keys") else []
        sv = int(st["sent_uidvalidity"] or 0) if "sent_uidvalidity" in keys else 0
        su = int(st["sent_last_uid"] or 0) if "sent_last_uid" in keys else 0
        if sv != uidvalidity:
            last_uid = 0
        else:
            last_uid = su
    is_backfill = last_uid == 0
    criteria = f"(UID {last_uid + 1}:*)" if last_uid > 0 else "ALL"
    typ, data = M.uid("SEARCH", None, criteria)
    if typ != "OK" or not data or not data[0]:
        with store.conn() as c:
            c.execute(
                "UPDATE inboxes SET sent_uidvalidity=?, sent_last_uid=?,"
                " updated_at=? WHERE inbox_id=? COLLATE NOCASE",
                (uidvalidity, last_uid, utc_now(), inbox_id),
            )
        return 0
    uids = [int(x) for x in data[0].split() if x.isdigit()]
    uids = [u for u in uids if u > last_uid]
    max_uid = last_uid
    imported = 0
    for uid in uids:
        typ, fetched = M.uid("FETCH", str(uid), "(RFC822)")
        if typ != "OK" or not fetched or not fetched[0]:
            continue
        raw = fetched[0][1] if isinstance(fetched[0], tuple) else None
        if not raw:
            continue
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        meta = _parse_msg_meta(msg, email_addr)
        before = None
        if meta["ext_id"]:
            with store.conn() as c:
                before = c.execute(
                    "SELECT 1 FROM messages WHERE inbox_id=? COLLATE NOCASE"
                    " AND external_message_id=? AND labels_json LIKE '%sent%'",
                    (inbox_id, meta["ext_id"]),
                ).fetchone()
        out = project_smtp_sent(
            store,
            inbox_row,
            to=meta["to_addrs"],
            cc=meta["cc_addrs"] or None,
            subject=meta["subject"],
            text=meta["text"],
            html=meta["html"],
            from_addr=meta["from_addrs"][0] if meta["from_addrs"] else email_addr,
            external_message_id=meta["ext_id"] or None,
            in_reply_to=meta["in_reply_to"],
            references=meta["references"],
            attachments=meta["atts"],
            timestamp=meta["ts"],
            imap_uid=uid,
            emit_webhook=not is_backfill,
            backfill=is_backfill,
        )
        max_uid = max(max_uid, uid)
        # Count only newly projected SMTP sends (deduped API copies return existing).
        if out and not before and not is_backfill:
            imported += 1
        elif out and is_backfill and not before:
            imported += 1
    with store.conn() as c:
        c.execute(
            "UPDATE inboxes SET sent_uidvalidity=?, sent_last_uid=?,"
            " updated_at=? WHERE inbox_id=? COLLATE NOCASE",
            (uidvalidity, max_uid, utc_now(), inbox_id),
        )
    return imported


def sync_inbox(store: Store, inbox_id: str, email_addr: str, password: str) -> int:
    """Fetch new UIDs for INBOX + Sent. Returns number of new messages ingested."""
    host, port = _imap_host(), _imap_port()
    ctx = ssl.create_default_context()
    imported = 0
    try:
        M = imaplib.IMAP4_SSL(host, port, ssl_context=ctx)
        M.login(email_addr, password)
        with store.conn() as c:
            inbox_row = c.execute(
                "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE", (inbox_id,)
            ).fetchone()
        if not inbox_row:
            M.logout()
            return 0
        imported += _sync_folder_inbound(store, M, inbox_row, email_addr)
        imported += _sync_folder_sent(store, M, inbox_row, email_addr)
        try:
            M.logout()
        except Exception:
            pass
    except Exception as e:
        log.warning("sync failed for %s: %s", email_addr, e)
        return imported
    return imported


def sync_all(store: Store) -> int:
    total = 0
    with store.conn() as c:
        rows = c.execute(
            "SELECT inbox_id, email, password FROM inboxes "
            "WHERE status='active' AND password IS NOT NULL AND TRIM(password)!=''"
        ).fetchall()
    for r in rows:
        total += sync_inbox(store, r["inbox_id"], r["email"], r["password"])
    return total


def _loop(store: Store) -> None:
    log.info(
        "inbound sync started host=%s:%s interval=%ss",
        _imap_host(),
        _imap_port(),
        _interval(),
    )
    while not _stop.is_set():
        try:
            n = sync_all(store)
            if n:
                log.info("inbound sync imported %s messages", n)
        except Exception as e:
            log.exception("inbound sync loop error: %s", e)
        _stop.wait(_interval())


def start_inbound_sync(store: Store) -> None:
    global _thread
    if not _enabled():
        log.info("inbound sync disabled")
        return
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, args=(store,), name="inbound-sync", daemon=True)
    _thread.start()


def stop_inbound_sync() -> None:
    _stop.set()
