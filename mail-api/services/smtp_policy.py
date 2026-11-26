"""Postfix check_policy_service bridge → mail-api /internal/smtp/check.

Listens on SMTP_POLICY_PORT (default 10031). Postfix speaks the policy
delegation protocol; we answer OK / REJECT based on daily send quota.
"""

from __future__ import annotations

import json
import logging
import socket
import threading
import urllib.error
import urllib.request
from typing import Optional

from config import ENV, INTERNAL_AUTH_SECRET

log = logging.getLogger("smtp_policy")

_stop = threading.Event()
_thread: Optional[threading.Thread] = None


def _enabled() -> bool:
    return ENV.get("SMTP_POLICY_ENABLED", "1") not in ("0", "false", "False")


def _port() -> int:
    try:
        return int(ENV.get("SMTP_POLICY_PORT", "10031"))
    except ValueError:
        return 10031


def _bind_host() -> str:
    return ENV.get("SMTP_POLICY_BIND", "0.0.0.0")


def _api_url() -> str:
    return ENV.get(
        "SMTP_POLICY_CHECK_URL",
        "http://127.0.0.1:8091/internal/smtp/check",
    ).rstrip("/")


def _check_quota(username: str, recipients: list[str]) -> tuple[bool, str]:
    """Return (allow, action_text)."""
    if not username:
        return True, "DUNNO"
    payload = json.dumps(
        {"username": username, "recipients": recipients}
    ).encode("utf-8")
    req = urllib.request.Request(
        _api_url(),
        data=payload,
        headers={
            "Content-Type": "application/json",
            "X-Internal-Secret": INTERNAL_AUTH_SECRET or "",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if 200 <= resp.status < 300:
                return True, "OK"
            return False, "REJECT 450 temporary quota check failure"
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        code = "rate_limited"
        try:
            data = json.loads(body)
            code = (data.get("error") or {}).get("code") or data.get("code") or code
        except Exception:
            pass
        if e.code == 429:
            if code == "new_recipients_limited":
                return False, "REJECT 550 5.7.1 daily new recipients limit exceeded"
            return False, "REJECT 550 5.7.1 daily send limit exceeded"
        if e.code in (401, 403):
            return False, "REJECT 550 5.7.1 mailbox not allowed to send"
        log.warning("smtp policy HTTP %s: %s", e.code, body[:200])
        return False, "REJECT 450 temporary quota check failure"
    except Exception as e:
        log.warning("smtp policy check failed: %s", e)
        # Fail open on transport errors so Mailu stays usable if API is down.
        return True, "DUNNO"


def _local_mailbox(addr: str) -> str:
    a = (addr or "").strip().lower()
    if a.startswith("<") and a.endswith(">"):
        a = a[1:-1]
    domain = (ENV.get("MAIL_DOMAIN") or "llmworld.net").lower()
    if "@" in a and a.endswith("@" + domain):
        return a
    return ""


def _handle_attrs(attrs: dict[str, str]) -> str:
    state = (attrs.get("protocol_state") or "").upper()
    if state not in ("RCPT", "DATA", "END-OF-MESSAGE"):
        return "DUNNO"
    # Prefer SASL user; Mailu front→smtp may omit it — fall back to local-domain sender.
    mailbox = _local_mailbox(attrs.get("sasl_username") or "") or _local_mailbox(
        attrs.get("sender") or ""
    )
    if not mailbox:
        return "DUNNO"
    recipients: list[str] = []
    rcpt = (attrs.get("recipient") or "").strip().lower()
    if rcpt:
        if rcpt.startswith("<") and rcpt.endswith(">"):
            rcpt = rcpt[1:-1]
        # Ignore +sent BCC copies used for Sent-folder archiving.
        if "+sent@" in rcpt:
            return "DUNNO"
        recipients.append(rcpt)
    allow, action = _check_quota(mailbox, recipients)
    return action if not allow else "DUNNO"


def _read_request(conn: socket.socket) -> dict[str, str]:
    buf = b""
    conn.settimeout(30)
    while b"\n\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            break
        buf += chunk
        if len(buf) > 65536:
            break
    text = buf.decode("utf-8", errors="replace")
    attrs: dict[str, str] = {}
    for line in text.splitlines():
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        attrs[k.strip()] = v.strip()
    return attrs


def _serve_client(conn: socket.socket) -> None:
    try:
        attrs = _read_request(conn)
        action = _handle_attrs(attrs)
        conn.sendall(f"action={action}\n\n".encode("utf-8"))
    except Exception as e:
        log.warning("smtp policy client error: %s", e)
        try:
            conn.sendall(b"action=DUNNO\n\n")
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _loop() -> None:
    host, port = _bind_host(), _port()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(64)
    sock.settimeout(1.0)
    log.info("smtp policy listening on %s:%s → %s", host, port, _api_url())
    while not _stop.is_set():
        try:
            conn, _addr = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            if _stop.is_set():
                break
            continue
        t = threading.Thread(target=_serve_client, args=(conn,), daemon=True)
        t.start()
    try:
        sock.close()
    except Exception:
        pass


def start_smtp_policy() -> None:
    global _thread
    if not _enabled():
        log.info("smtp policy disabled")
        return
    if not INTERNAL_AUTH_SECRET:
        log.warning("smtp policy disabled: INTERNAL_AUTH_SECRET empty")
        return
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="smtp-policy", daemon=True)
    _thread.start()


def stop_smtp_policy() -> None:
    _stop.set()
