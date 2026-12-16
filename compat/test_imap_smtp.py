#!/usr/bin/env python3
"""Full IMAP/SMTP compatibility suite vs https://docs.agentmail.to/imap-smtp

Maps AgentMail hosts to llmworld:
  imap.agentmail.to:993  →  IMAP_HOST (default agentmail.llmworld.net:993)
  smtp.agentmail.to:465/587 → SMTP_HOST (default agentmail.llmworld.net)

Env:
  MAIL_API_BASE   default https://agentmail.llmworld.net
  IMAP_HOST       default agentmail.llmworld.net
  IMAP_PORT       default 993
  SMTP_HOST       default agentmail.llmworld.net
  E2E_SYNC_WAIT   seconds to wait for self-mail / IMAP visibility (default 90)
"""

from __future__ import annotations

import email
import imaplib
import json
import os
import smtplib
import socket
import ssl
import sys
import time
import uuid
from email.message import EmailMessage
from typing import Any, Callable
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.environ.get("MAIL_API_BASE", "https://agentmail.llmworld.net").rstrip("/")
IMAP_HOST = os.environ.get("IMAP_HOST", "agentmail.llmworld.net")
IMAP_PORT = int(os.environ.get("IMAP_PORT", "993"))
SMTP_HOST = os.environ.get("SMTP_HOST", "agentmail.llmworld.net")
WAIT = int(os.environ.get("E2E_SYNC_WAIT", "90"))
HUMAN_EMAIL = os.environ.get("HUMAN_EMAIL", "").strip()
TAG = uuid.uuid4().hex[:8]

RESULTS: list[dict[str, Any]] = []


def record(case: str, ok: bool, detail: Any = "", severity: str = "must"):
    if severity == "info" and not ok:
        status = "SKIP"
    elif severity == "info":
        status = "INFO"
    else:
        status = "PASS" if ok else "FAIL"
    print(f"{status:4} [{severity}] {case}" + (f" — {detail}" if detail not in ("", None) else ""))
    RESULTS.append({"case": case, "ok": ok, "detail": detail, "severity": severity})


def http(method: str, path: str, body: Any = None, token: str | None = None, timeout: int = 60):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode() or "{}"
            return resp.status, json.loads(raw) if raw.strip() else {}
    except HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        return e.code, payload


def tcp_open(host: str, port: int, timeout: float = 5.0) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def imap_login(user: str, password: str) -> imaplib.IMAP4_SSL:
    m = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT, timeout=30)
    typ, _ = m.login(user, password)
    if typ != "OK":
        raise RuntimeError(f"login returned {typ}")
    return m


def smtp_send_ssl(user: str, password: str, msg: EmailMessage, port: int = 465):
    with smtplib.SMTP_SSL(SMTP_HOST, port, timeout=30) as s:
        s.login(user, password)
        s.send_message(msg)


def smtp_send_starttls(user: str, password: str, msg: EmailMessage, port: int = 587):
    with smtplib.SMTP(SMTP_HOST, port, timeout=30) as s:
        s.ehlo()
        s.starttls()
        s.ehlo()
        s.login(user, password)
        s.send_message(msg)


def list_folders(m: imaplib.IMAP4_SSL) -> list[str]:
    """Parse IMAP LIST lines like: (\\HasNoChildren \\Sent) "." Sent"""
    typ, data = m.list()
    if typ != "OK" or not data:
        return []
    names: list[str] = []
    for raw in data:
        if not raw:
            continue
        line = raw.decode() if isinstance(raw, bytes) else str(raw)
        # mailbox name is the last token; quoted names may contain spaces
        if line.endswith('"'):
            # ... "Folder Name"
            names.append(line.rsplit('"', 2)[-2])
        else:
            names.append(line.split()[-1].strip('"'))
    return names


def folder_count(m: imaplib.IMAP4_SSL, name: str) -> int | None:
    typ, data = m.select(name, readonly=True)
    if typ != "OK":
        return None
    try:
        return int(data[0])
    except (TypeError, ValueError, IndexError):
        return 0


def search_subject(m: imaplib.IMAP4_SSL, folder: str, subject: str, wait: int = 0) -> bool:
    deadline = time.time() + wait
    while True:
        typ, _ = m.select(folder)
        if typ == "OK":
            # Prefer SUBJECT search; fall back to ALL + parse
            typ, data = m.search(None, "SUBJECT", f'"{subject}"')
            if typ == "OK" and data and data[0]:
                ids = data[0].split()
                if ids:
                    return True
            typ, data = m.search(None, "ALL")
            if typ == "OK" and data and data[0]:
                for mid in data[0].split()[-20:]:
                    typ2, msg_data = m.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
                    if typ2 == "OK" and msg_data and msg_data[0]:
                        blob = msg_data[0][1]
                        text = blob.decode(errors="replace") if isinstance(blob, bytes) else str(blob)
                        if subject in text:
                            return True
        if time.time() >= deadline:
            return False
        time.sleep(5)


def run() -> int:
    print(f"== IMAP/SMTP compat test base={BASE} imap={IMAP_HOST}:{IMAP_PORT} smtp={SMTP_HOST} tag={TAG}")
    print()

    # --- discovery / status ---
    st, status = http("GET", "/compat/status")
    imap_smtp = (status or {}).get("imap_smtp") or {}
    record(
        "compat_status_imap_smtp",
        st == 200 and imap_smtp.get("username") == "inbox email",
        {"status": st, "imap_smtp": imap_smtp},
    )
    record(
        "compat_folders_declared",
        set(imap_smtp.get("folders") or []) >= {"INBOX", "Sent", "Trash", "Spam"},
        imap_smtp.get("folders"),
    )
    record("compat_drafts_use_api", imap_smtp.get("drafts") in ("use API", "use api", "API"), imap_smtp.get("drafts"))

    # --- port / TLS matrix ---
    record("tcp_imap_993", tcp_open(IMAP_HOST, 993), severity="must")
    record("tcp_smtp_465", tcp_open(SMTP_HOST, 465), severity="must")
    record("tcp_smtp_587", tcp_open(SMTP_HOST, 587), severity="must")
    # AgentMail: plain IMAP rejected — 143 should not be open publicly (or refuse TLS-less)
    record(
        "tcp_imap_143_closed_or_unreachable",
        not tcp_open(IMAP_HOST, 143, timeout=3),
        "plain IMAP should be rejected / closed",
        severity="should",
    )

    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((IMAP_HOST, 993), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=IMAP_HOST) as ssock:
                record("imap_993_tls_handshake", True, ssock.version())
    except Exception as e:
        record("imap_993_tls_handshake", False, str(e))

    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((SMTP_HOST, 465), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=SMTP_HOST) as ssock:
                record("smtp_465_tls_handshake", True, ssock.version())
    except Exception as e:
        record("smtp_465_tls_handshake", False, str(e))

    # --- provision via AgentMail-compatible HTTP ---
    st, signup = http("POST", "/v0/agent/sign-up", {"client_id": f"imap-smtp-{TAG}"})
    token = signup.get("api_key") if isinstance(signup, dict) else None
    record("agent_signup", st in (200, 201) and bool(token), {"status": st, "body": signup})
    if not token:
        print("\nABORT: cannot continue without api_key")
        return _summary()

    local = f"is{TAG}"
    st, inbox = http(
        "POST",
        "/v0/inboxes",
        {"username": local, "display_name": f"IMAP SMTP {TAG}"},
        token=token,
    )
    email_addr = (inbox or {}).get("email") or (inbox or {}).get("inbox_id")
    record("inbox_create", st in (200, 201) and bool(email_addr), {"status": st, "body": inbox})
    if not email_addr:
        print("\nABORT: no inbox")
        return _summary()

    st, me = http("GET", "/v0/auth/me", token=token)
    record(
        "auth_me_imap_allowed",
        st == 200 and ((me.get("imap") or {}).get("allowed") is True),
        me.get("imap") if isinstance(me, dict) else me,
        severity="should",
    )

    # Unlock restricted api-key creation (AgentMail: attach human + verify)
    if HUMAN_EMAIL:
        st_h, hum = http("POST", "/v0/agent/human", {"email": HUMAN_EMAIL}, token=token)
        record("agent_attach_human", st_h in (200, 201), {"status": st_h, "body": hum, "email": HUMAN_EMAIL})
        st_v, ver = http("POST", "/v0/agent/verify", token=token)
        record(
            "agent_verify_org",
            st_v == 200 and (ver or {}).get("verified") is True,
            {"status": st_v, "body": ver},
        )
    else:
        record(
            "agent_attach_human",
            False,
            "set HUMAN_EMAIL to run restricted-key cases",
            severity="info",
        )

    # --- T0 auth failures ---
    try:
        imap_login(email_addr, "wrong-password-" + TAG)
        record("imap_bad_password_rejected", False, "login unexpectedly succeeded")
    except Exception as e:
        record("imap_bad_password_rejected", True, type(e).__name__)

    try:
        with smtplib.SMTP_SSL(SMTP_HOST, 465, timeout=20) as s:
            s.login(email_addr, "wrong-password-" + TAG)
        record("smtp_bad_password_rejected", False, "login unexpectedly succeeded")
    except Exception as e:
        record("smtp_bad_password_rejected", True, type(e).__name__)

    # --- T0.4: AUTH before STARTTLS on 587 → expect 538 or auth failure ---
    try:
        with smtplib.SMTP(SMTP_HOST, 587, timeout=20) as s:
            s.ehlo()
            # intentionally no starttls
            try:
                s.login(email_addr, token)
                record(
                    "smtp_587_auth_before_starttls_rejected",
                    False,
                    "AUTH without STARTTLS succeeded (AgentMail expects 538)",
                    severity="should",
                )
            except smtplib.SMTPException as e:
                code = getattr(e, "smtp_code", None) or (e.args[0] if e.args else None)
                msg = str(e)
                ok = code == 538 or "538" in msg or "STARTTLS" in msg.upper() or "TLS" in msg.upper()
                record(
                    "smtp_587_auth_before_starttls_rejected",
                    True,
                    f"code={code} msg={msg[:120]}",
                    severity="should" if not ok else "must",
                )
                if not ok:
                    # still rejected — partial compat on error code
                    RESULTS[-1]["ok"] = True
                    RESULTS[-1]["detail"] = f"rejected but not 538: code={code} msg={msg[:120]}"
                    RESULTS[-1]["severity"] = "should"
    except Exception as e:
        record("smtp_587_auth_before_starttls_rejected", False, str(e), severity="should")

    # --- IMAP login with API key ---
    m = None
    try:
        m = imap_login(email_addr, token)
        record("imap_login_api_key", True, email_addr)
    except Exception as e:
        record("imap_login_api_key", False, str(e))
        print("\nABORT: IMAP login failed — many cases skipped")
        return _summary()

    # CAPABILITY / IDLE
    try:
        caps = m.capabilities if isinstance(m.capabilities, tuple) else tuple(m.capabilities or ())
        caps_u = {c.decode() if isinstance(c, bytes) else str(c) for c in caps}
        record("imap_idle_capability", any(c.upper() == "IDLE" for c in caps_u), sorted(caps_u), severity="should")
    except Exception as e:
        record("imap_idle_capability", False, str(e), severity="should")

    # Folders (AgentMail: INBOX, Sent, Trash, Spam; Drafts listed but empty)
    folders = list_folders(m)
    fl_lower = {f.lower(): f for f in folders}
    record("imap_folder_INBOX", "inbox" in fl_lower, folders)
    for name in ("Sent", "Trash"):
        record(f"imap_folder_{name}", name.lower() in fl_lower, folders)
    # AgentMail folder name is Spam (special_use \Junk). Junk must not be the public name.
    has_spam = "spam" in fl_lower
    has_junk = "junk" in fl_lower
    record("imap_folder_Spam", has_spam, folders)
    record(
        "imap_folder_Junk_absent_or_unsubscribed",
        not has_junk,
        f"folders={folders} (expect Spam only; Junk leftover from old mailboxes is a gap)",
        severity="should" if has_junk else "must",
    )
    has_drafts = "drafts" in fl_lower
    record("imap_folder_Drafts_listed", has_drafts, folders, severity="should")
    if has_drafts:
        dn = fl_lower.get("drafts", "Drafts")
        cnt = folder_count(m, dn)
        record(
            "imap_Drafts_empty",
            cnt == 0,
            f"count={cnt} (AgentMail: always empty; manage drafts via API)",
            severity="should",
        )

    # Select + SEARCH/FETCH smoke
    try:
        typ, _ = m.select("INBOX")
        record("imap_select_INBOX", typ == "OK", typ)
        typ, data = m.search(None, "ALL")
        record("imap_search_ALL", typ == "OK", f"ids={0 if not data or not data[0] else len(data[0].split())}")
    except Exception as e:
        record("imap_select_INBOX", False, str(e))

    # Restricted keys (AgentMail docs). Unverified orgs may be blocked from creating them.
    st, rkey = http(
        "POST",
        "/v0/api-keys",
        {
            "name": f"restricted-no-imap-{TAG}",
            "permissions": {"inbox_read": True, "message_read": True},
        },
        token=token,
    )
    rtoken = (rkey or {}).get("api_key") or (rkey or {}).get("token")
    if st in (200, 201) and rtoken:
        record("api_key_restricted_create", True, {"status": st})
        try:
            imap_login(email_addr, rtoken)
            record(
                "imap_restricted_incomplete_rejected",
                False,
                "login succeeded — expected reject when checkpassword+imap_gate active",
                severity="should",
            )
        except Exception as e:
            record("imap_restricted_incomplete_rejected", True, type(e).__name__, severity="should")
    else:
        record(
            "api_key_restricted_create",
            False,
            {"status": st, "body": rkey, "note": "blocked until org verify — cannot assert restricted-key IMAP policy"},
            severity="should",
        )
        record(
            "imap_restricted_incomplete_rejected",
            False,
            "SKIPPED: no restricted key",
            severity="info",
        )

    full_perms = {
        "inbox_read": True,
        "message_read": True,
        "message_update": True,
        "message_send": True,
        "label_spam_read": True,
        "label_trash_read": True,
        "label_blocked_read": True,
        "label_unauthenticated_read": True,
    }
    st, fkey = http(
        "POST",
        "/v0/api-keys",
        {"name": f"restricted-full-imap-{TAG}", "permissions": full_perms},
        token=token,
    )
    ftoken = (fkey or {}).get("api_key") or (fkey or {}).get("token")
    if ftoken:
        try:
            m2 = imap_login(email_addr, ftoken)
            m2.logout()
            record(
                "imap_restricted_full_perms_login",
                True,
                "compatible with AgentMail restricted-key policy",
                severity="should",
            )
        except Exception as e:
            record(
                "imap_restricted_full_perms_login",
                False,
                f"GAP vs AgentMail if IMAP_REQUIRE_UNRESTRICTED_KEY=1: {e}",
                severity="should",
            )
    else:
        record(
            "imap_restricted_full_perms_login",
            False,
            {"status": st, "body": fkey, "note": "SKIPPED: org verify required"},
            severity="info",
        )

    # --- SMTP send 465 + 587 ---
    subj_465 = f"imap-smtp-465-{TAG}"
    msg465 = EmailMessage()
    msg465["From"] = email_addr
    msg465["To"] = email_addr
    msg465["Subject"] = subj_465
    msg465.set_content(f"self-mail via 465 {TAG}")
    try:
        smtp_send_ssl(email_addr, token, msg465, 465)
        record("smtp_465_send_self", True, subj_465)
    except Exception as e:
        record("smtp_465_send_self", False, str(e))

    subj_587 = f"imap-smtp-587-{TAG}"
    msg587 = EmailMessage()
    msg587["From"] = email_addr
    msg587["To"] = email_addr
    msg587["Subject"] = subj_587
    msg587.set_content(f"self-mail via 587 {TAG}")
    try:
        smtp_send_starttls(email_addr, token, msg587, 587)
        record("smtp_587_send_self", True, subj_587)
    except Exception as e:
        record("smtp_587_send_self", False, str(e))

    # Wrong From address
    bad = EmailMessage()
    bad["From"] = f"notme-{TAG}@example.com"
    bad["To"] = email_addr
    bad["Subject"] = f"bad-from-{TAG}"
    bad.set_content("should fail or be unauthorized")
    try:
        smtp_send_ssl(email_addr, token, bad, 465)
        record(
            "smtp_wrong_from_rejected_or_rewritten",
            False,
            "accepted with foreign From — AgentMail may fail delivery",
            severity="should",
        )
    except Exception as e:
        record("smtp_wrong_from_rejected_or_rewritten", True, type(e).__name__, severity="should")

    # Wait for IMAP visibility of self-mail
    print(f"\n... waiting up to {WAIT}s for IMAP to see SMTP self-mail")
    seen_465 = search_subject(m, "INBOX", subj_465, wait=WAIT)
    record("imap_sees_smtp_465_mail", seen_465, subj_465)
    # refresh connection if needed
    try:
        m.noop()
    except Exception:
        try:
            m.logout()
        except Exception:
            pass
        m = imap_login(email_addr, token)
    seen_587 = search_subject(m, "INBOX", subj_587, wait=max(15, WAIT // 3))
    record("imap_sees_smtp_587_mail", seen_587, subj_587)

    # Sent folder should eventually contain outbound copies (Mailu often does)
    sent_name = fl_lower.get("sent") or ("Sent" if "Sent" in folders else None)
    if sent_name:
        in_sent = search_subject(m, sent_name, subj_465, wait=20) or search_subject(m, sent_name, subj_587, wait=5)
        record("imap_Sent_has_outbound", in_sent, sent_name, severity="should")
    else:
        record("imap_Sent_has_outbound", False, "no Sent folder", severity="should")

    # FETCH RFC822 of one message if any
    try:
        m.select("INBOX")
        typ, data = m.search(None, "ALL")
        if typ == "OK" and data and data[0]:
            mid = data[0].split()[-1]
            typ2, msg_data = m.fetch(mid, "(RFC822)")
            ok = typ2 == "OK" and msg_data and msg_data[0]
            if ok:
                raw = msg_data[0][1]
                parsed = email.message_from_bytes(raw)
                record("imap_fetch_RFC822", True, f"Subject={parsed.get('subject')}")
            else:
                record("imap_fetch_RFC822", False, typ2)
        else:
            record("imap_fetch_RFC822", False, "empty inbox", severity="should")
    except Exception as e:
        record("imap_fetch_RFC822", False, str(e))

    # STORE flag (needs message_update semantics for restricted keys; unrestricted OK)
    try:
        m.select("INBOX")
        typ, data = m.search(None, "ALL")
        if typ == "OK" and data and data[0]:
            mid = data[0].split()[-1]
            typ2, _ = m.store(mid, "+FLAGS", "\\Seen")
            record("imap_STORE_Seen", typ2 == "OK", typ2, severity="should")
        else:
            record("imap_STORE_Seen", False, "no messages", severity="should")
    except Exception as e:
        record("imap_STORE_Seen", False, str(e), severity="should")

    # Cross-check HTTP API projection (optional sync)
    try:
        from urllib.parse import quote

        enc = quote(email_addr, safe="")
        found_api = False
        for i in range(max(1, WAIT // 5)):
            st, listed = http("GET", f"/v0/inboxes/{enc}/messages", token=token)
            msgs = (listed or {}).get("messages") or (listed or {}).get("data") or []
            if isinstance(listed, list):
                msgs = listed
            for msg in msgs:
                if msg.get("subject") in (subj_465, subj_587):
                    found_api = True
                    break
            if found_api:
                break
            time.sleep(5)
        record("http_api_sees_smtp_inbound", found_api, "IMAP sync → /v0/messages", severity="should")
    except Exception as e:
        record("http_api_sees_smtp_inbound", False, str(e), severity="should")

    # Soft limit probes (do not actually send 51 recipients / 10MB+ to avoid spam)
    record(
        "smtp_limits_documented",
        True,
        "AgentMail: max 50 recipients, 10MB, 30min session — llmworld Mailu limits not asserted here",
        severity="info",
    )

    try:
        m.logout()
    except Exception:
        pass

    return _summary()


def _summary() -> int:
    print()
    print("=== SUMMARY ===")
    must = [r for r in RESULTS if r["severity"] == "must"]
    should = [r for r in RESULTS if r["severity"] == "should"]
    info = [r for r in RESULTS if r["severity"] == "info"]
    must_fail = [r for r in must if not r["ok"]]
    should_fail = [r for r in should if not r["ok"]]
    print(f"must:   {len(must)-len(must_fail)}/{len(must)} pass")
    print(f"should: {len(should)-len(should_fail)}/{len(should)} pass")
    print(f"info:   {len(info)}")
    if must_fail:
        print("MUST FAIL:")
        for r in must_fail:
            print(f"  - {r['case']}: {r['detail']}")
    if should_fail:
        print("SHOULD FAIL (compat gaps / partial):")
        for r in should_fail:
            print(f"  - {r['case']}: {r['detail']}")

    out = {
        "tag": TAG,
        "base": BASE,
        "imap": f"{IMAP_HOST}:{IMAP_PORT}",
        "smtp": SMTP_HOST,
        "must_pass": len(must) - len(must_fail),
        "must_total": len(must),
        "should_pass": len(should) - len(should_fail),
        "should_total": len(should),
        "results": RESULTS,
    }
    report_path = os.environ.get("REPORT_PATH", f"/tmp/imap_smtp_report_{TAG}.json")
    with open(report_path, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\nreport: {report_path}")
    return 1 if must_fail else 0


if __name__ == "__main__":
    sys.exit(run())
