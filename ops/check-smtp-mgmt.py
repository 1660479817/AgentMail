#!/usr/bin/env python3
"""Smoke-check SMTP quota management path (AUTH check + policy + system/agent send)."""

from __future__ import annotations

import json
import socket
import smtplib
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from email.message import EmailMessage
from pathlib import Path

ENV_PATH = Path("/opt/mail-api/.env")
DB_PATH = Path("/opt/mail-api/mail_api.db")
BASE = "http://127.0.0.1:8091"
RESULTS: list[tuple[str, bool, str]] = []


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text().splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k] = v.strip().strip("\"'")
    return env


def rec(name: str, ok: bool, detail: object = "") -> None:
    status = "PASS" if ok else "FAIL"
    text = "" if detail in ("", None) else f" — {detail}"
    print(f"{status:4} {name}{text}")
    RESULTS.append((name, ok, str(detail)))


def http(
    method: str,
    path: str,
    body: object | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
):
    data = None if body is None else json.dumps(body).encode()
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(BASE + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode() or "{}"
            return resp.status, json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        return e.code, payload


def main() -> int:
    env = load_env()
    secret = env.get("INTERNAL_AUTH_SECRET", "")

    st, health = http("GET", "/health")
    rec("mail-api /health", st == 200 and health.get("ok") is True, health)

    sock = socket.socket()
    sock.settimeout(3)
    try:
        sock.connect(("127.0.0.1", int(env.get("SMTP_POLICY_PORT", "10031"))))
        rec("smtp_policy :10031 listening", True)
    except OSError as e:
        rec("smtp_policy :10031 listening", False, e)
    finally:
        sock.close()

    st, body = http(
        "POST",
        "/internal/smtp/check",
        {"username": "admin@llmworld.net", "recipients": []},
        {"X-Internal-Secret": secret},
    )
    rec("smtp/check admin@ skipped", st == 200 and body.get("skipped") is True, body)

    st, body = http(
        "POST",
        "/internal/smtp/check",
        {"username": "no-such-agent-xyz@llmworld.net", "recipients": []},
        {"X-Internal-Secret": secret},
    )
    rec(
        "smtp/check unknown address skipped",
        st == 200 and body.get("skipped") is True,
        body,
    )

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    inbox = conn.execute(
        "SELECT inbox_id,email,password,daily_send_limit,status FROM inboxes "
        "WHERE status='active' AND password IS NOT NULL AND password!='' "
        "ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    if not inbox:
        rec("pick agent inbox", False, "no active inbox with password")
    else:
        email = inbox["email"]
        pwd = inbox["password"]
        iid = inbox["inbox_id"]
        rec("pick agent inbox", True, f"{email} limit={inbox['daily_send_limit']}")

        st, body = http(
            "POST",
            "/internal/smtp/check",
            {"username": email, "recipients": ["someone@example.com"]},
            {"X-Internal-Secret": secret},
        )
        rec("smtp/check agent inbox", st == 200 and body.get("ok") is True, body)
        before_sent = body.get("sent")

        try:
            t0 = time.time()
            msg = EmailMessage()
            msg["From"] = env["MAIL_FROM"]
            msg["To"] = email
            msg["Subject"] = f"[smtp-mgmt-check] system {int(time.time())}"
            msg.set_content("system smtp path check")
            with smtplib.SMTP(
                env.get("SMTP_HOST", "agentmail.llmworld.net"),
                int(env.get("SMTP_PORT", "587")),
                timeout=30,
            ) as s:
                s.ehlo()
                s.starttls()
                s.ehlo()
                s.login(env["SMTP_USER"], env["SMTP_PASS"])
                s.send_message(msg)
            rec("system SMTP admin@ send", True, f"{time.time() - t0:.2f}s")
        except Exception as e:
            rec("system SMTP admin@ send", False, f"{type(e).__name__}: {e}")

        try:
            t0 = time.time()
            msg = EmailMessage()
            msg["From"] = email
            msg["To"] = email
            msg["Subject"] = f"[smtp-mgmt-check] agent-smtp {int(time.time())}"
            msg.set_content("agent smtp path under quota gate")
            with smtplib.SMTP(
                env.get("SMTP_HOST", "agentmail.llmworld.net"), 587, timeout=45
            ) as s:
                s.ehlo()
                s.starttls()
                s.ehlo()
                s.login(email, pwd)
                s.send_message(msg)
            rec("agent SMTP 587 AUTH+send", True, f"{time.time() - t0:.2f}s")
        except Exception as e:
            rec("agent SMTP 587 AUTH+send", False, f"{type(e).__name__}: {e}")

        token = (
            pwd
            if pwd.startswith(("am_", "ak_", "llm_", "sk-", "sk_"))
            else None
        )
        if not token:
            rec(
                "API messages/send",
                False,
                "no recoverable API key (inbox password not key-shaped); skipped",
            )
        else:
            st, body = http(
                "POST",
                f"/v0/inboxes/{iid}/messages/send",
                {
                    "to": [email],
                    "subject": f"[smtp-mgmt-check] api {int(time.time())}",
                    "text": "api send under smtp gate",
                },
                {"Authorization": f"Bearer {token}"},
                timeout=60,
            )
            rec(
                "API messages/send",
                st in (200, 201),
                f"status={st} body={str(body)[:180]}",
            )

        st, body = http(
            "POST",
            "/internal/smtp/check",
            {"username": email, "recipients": []},
            {"X-Internal-Secret": secret},
        )
        rec("smtp/check after sends", st == 200, f"before={before_sent} after={body}")

    r = subprocess.run(
        [
            "docker",
            "exec",
            "mailu-smtp-1",
            "sh",
            "-c",
            "nc -z -w2 192.168.3.22 10031 && echo OK || echo FAIL",
        ],
        capture_output=True,
        text=True,
    )
    rec(
        "Mailu smtp → NAS :10031",
        "OK" in (r.stdout or ""),
        (r.stdout or r.stderr or "").strip(),
    )

    pf = Path("/mailu/overrides/postfix/postfix.cf")
    txt = pf.read_text() if pf.exists() else ""
    rec(
        "postfix check_policy_service configured",
        "10031" in txt and "check_policy_service" in txt,
        "found" if "10031" in txt else "missing",
    )

    # Confirm live admin override skips system accounts.
    ng = Path("/mailu/overrides/admin/nginx.py")
    ng_txt = ng.read_text() if ng.exists() else ""
    rec(
        "admin nginx skips system SMTP quota HTTP",
        'local in ("admin", "noreply"' in ng_txt,
        "present" if "admin" in ng_txt else "missing",
    )

    print("\n=== SUMMARY ===")
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"total={len(RESULTS)} pass={len(RESULTS) - len(fails)} fail={len(fails)}")
    if fails:
        print("FAILED:", ", ".join(fails))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
