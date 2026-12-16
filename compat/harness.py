#!/usr/bin/env python3
"""Smoke harness for AgentMail /v0 wire compatibility on llmworld mail-api."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("MAIL_API_BASE", "https://agentmail.llmworld.net").rstrip("/")
HUMAN_EMAIL = os.environ.get("HUMAN_EMAIL", "1660479817@qq.com")
OTP_CODE = os.environ.get("OTP_CODE", "").strip()
NAS_HOST = os.environ.get("DEPLOY_NAS_HOST", "cs-nas-knot")
NAS_DB = os.environ.get("MAIL_API_DB_REMOTE", "/opt/mail-api/mail_api.db")


def req(method: str, path: str, body=None, token: str | None = None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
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
    failures = []

    def check(name, cond, detail=""):
        if cond:
            print(f"OK  {name}")
        else:
            print(f"FAIL {name} {detail}")
            failures.append(name)

    # Public edge: GET / is Mailu admin redirect; probe mail-api via /health + /compat.
    st, health = req("GET", "/health")
    check("health", st == 200 and health.get("compat") == "agentmail-v0", health)

    st, status = req("GET", "/compat/status")
    check(
        "compat_status",
        st == 200 and status.get("compat") == "agentmail-wire" and "inboxes" in status.get("implemented", []),
        status,
    )

    st, signup = req("POST", "/v0/agent/sign-up", {"client_id": "harness"})
    check("agent_signup", st == 201 and "api_key" in signup, signup)
    token = signup.get("api_key")

    st, me = req("GET", "/v0/auth/me", token=token)
    check("auth_me", st == 200 and me.get("organization_id"), me)

    # Must verify before creating inboxes / sending (llmworld policy).
    st, blocked = req(
        "POST",
        "/v0/inboxes",
        {"username": f"preverify{os.getpid()}", "display_name": "PreVerify"},
        token=token,
    )
    check(
        "inbox_blocked_unverified",
        st == 403 and (blocked.get("code") == "org_unverified" or blocked.get("name") == "missing_permission"),
        blocked,
    )

    st, human = req("POST", "/v0/agent/human", {"email": HUMAN_EMAIL}, token=token)
    check("agent_human", st == 200 and human.get("email") == HUMAN_EMAIL, human)

    st, no_otp = req("POST", "/v0/agent/verify", {"otp_code": "000000"}, token=token)
    # wrong code → otp_invalid (or otp_send never happened → missing); expect rejection
    check(
        "agent_verify_rejects_bad_otp",
        st == 400 and no_otp.get("code") in ("otp_invalid", "otp_missing", "otp_expired", "validation_error"),
        no_otp,
    )

    otp = OTP_CODE
    if not otp:
        org_id = signup.get("organization_id") or me.get("organization_id")
        try:
            import subprocess

            script = (
                "import sqlite3\n"
                f"c=sqlite3.connect({NAS_DB!r})\n"
                f"r=c.execute('SELECT verify_otp FROM users WHERE user_id=?', ({org_id!r},)).fetchone()\n"
                "print((r or [''])[0] or '')\n"
            )
            otp = subprocess.check_output(
                [
                    "ssh",
                    "-o",
                    "BatchMode=yes",
                    NAS_HOST,
                    "/opt/mail-api/venv/bin/python",
                    "-",
                ],
                input=script,
                text=True,
                timeout=30,
            ).strip()
        except Exception as e:
            otp = ""
            check("agent_otp_fetch", False, str(e))
    check("agent_otp_present", bool(otp) and len(otp) == 6 and otp.isdigit(), otp)

    st, verified = req("POST", "/v0/agent/verify", {"otp_code": otp}, token=token)
    check("agent_verify", st == 200 and verified.get("verified") is True, verified)

    st, inbox = req(
        "POST",
        "/v0/inboxes",
        {"username": f"harness{os.getpid()}", "display_name": "Harness"},
        token=token,
    )
    check("inbox_create", st == 201 and inbox.get("inbox_id"), inbox)

    # Free plan max_inboxes=1: second create must fail.
    st, over = req(
        "POST",
        "/v0/inboxes",
        {"username": f"harness{os.getpid()}over", "display_name": "Over"},
        token=token,
    )
    check(
        "max_inboxes_enforced",
        st == 403 and over.get("code") == "max_inboxes_exceeded",
        over,
    )
    inbox_id = inbox.get("inbox_id")

    st, sent = req(
        "POST",
        f"/v0/inboxes/{inbox_id}/messages/send",
        {"to": ["someone@example.com"], "subject": "hi", "text": "hello from harness"},
        token=token,
    )
    check("message_send", st == 201 and sent.get("message_id") and sent.get("thread_id"), sent)

    st, listed = req("GET", f"/v0/inboxes/{inbox_id}/messages", token=token)
    check("message_list", st == 200 and listed.get("count", 0) >= 1, listed)

    st, threads = req("GET", f"/v0/inboxes/{inbox_id}/threads", token=token)
    check("thread_list", st == 200 and threads.get("count", 0) >= 1, threads)

    st, wh = req(
        "POST",
        f"/v0/inboxes/{inbox_id}/webhooks",
        {"url": "https://example.com/hook", "event_types": ["message.received", "message.sent"]},
        token=token,
    )
    check("webhook_create", st == 201 and wh.get("webhook_id"), wh)

    st, draft = req(
        "POST",
        f"/v0/inboxes/{inbox_id}/drafts",
        {"to": ["a@example.com"], "subject": "draft", "text": "x"},
        token=token,
    )
    check("draft_create", st == 201 and draft.get("draft_id"), draft)

    st, pods = req("GET", "/v0/pods", token=token)
    check("pods_list", st == 200 and pods.get("count", 0) >= 1, pods)

    st, domains = req("GET", "/v0/domains", token=token)
    check(
        "domains_stub",
        st == 501 and (domains.get("code") in ("domains_stub", "not_implemented") if isinstance(domains, dict) else False),
        domains,
    )

    st, cal = req(
        "POST",
        f"/v0/inboxes/{inbox_id}/calendar/events",
        {"title": "Meet", "start_at": "2026-12-01T10:00:00Z", "end_at": "2026-12-01T11:00:00Z"},
        token=token,
    )
    # Calendar is intentionally stubbed on this deployment.
    check(
        "calendar_stub",
        st == 501
        and (
            cal.get("code") in ("calendar_stub", "not_implemented")
            or cal.get("name") == "not_implemented"
        ),
        cal,
    )

    st, ingest = req(
        "POST",
        f"/v0/extensions/llmworld/inboxes/{inbox_id}/ingest",
        {"from": "user@example.com", "to": [inbox_id], "subject": "inbound", "text": "hello agent"},
        token=token,
    )
    check("extension_ingest", st == 201 and ingest.get("message_id"), ingest)

    # Idempotency
    headers_token = token
    import urllib.request

    def send_idem(key):
        data = json.dumps(
            {"to": ["idem@example.com"], "subject": "idem", "text": "one"}
        ).encode()
        r = urllib.request.Request(
            BASE + f"/v0/inboxes/{inbox_id}/messages/send",
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {headers_token}",
                "Idempotency-Key": key,
            },
            method="POST",
        )
        with urllib.request.urlopen(r, timeout=30) as resp:
            return json.loads(resp.read().decode())

    if token and inbox_id:
        try:
            a = send_idem("harness-idem-1")
            b = send_idem("harness-idem-1")
            check("idempotency", a.get("message_id") == b.get("message_id"), {"a": a, "b": b})
        except Exception as e:
            check("idempotency", False, str(e))
    else:
        check("idempotency", False, "skipped due to prior auth failure")

    print("---")
    if failures:
        print(f"{len(failures)} failed: {failures}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
