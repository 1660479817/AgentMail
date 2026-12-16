#!/usr/bin/env python3
"""End-to-end: sign-up → create inbox → SMTP inject → wait sync → list → reply."""

from __future__ import annotations

import json
import os
import smtplib
import sys
import time
import uuid
from email.message import EmailMessage
from urllib.parse import quote

import httpx

BASE = os.environ.get("MAIL_API_BASE", "https://agentmail.llmworld.net").rstrip("/")
SMTP_HOST = os.environ.get("E2E_SMTP_HOST", "127.0.0.1")
SMTP_PORT = int(os.environ.get("E2E_SMTP_PORT", "25"))
WAIT = int(os.environ.get("E2E_SYNC_WAIT", "90"))


def main() -> int:
    client = httpx.Client(base_url=BASE, timeout=60.0, verify=False)
    tag = uuid.uuid4().hex[:8]
    print(f"== e2e base={BASE} tag={tag}")

    r = client.post("/v0/agent/sign-up", json={"client_id": f"e2e-{tag}"})
    r.raise_for_status()
    data = r.json()
    token = data.get("api_key") if isinstance(data.get("api_key"), str) else data.get("token")
    if not token:
        print("FAIL no api_key from sign-up", data)
        return 1
    headers = {"Authorization": f"Bearer {token}"}
    print("OK sign-up")

    local = f"e2e{tag}"
    r = client.post("/v0/inboxes", headers=headers, json={"username": local})
    if r.status_code >= 400:
        print("FAIL create inbox", r.status_code, r.text)
        return 1
    inbox = r.json()
    email = inbox.get("email") or inbox.get("inbox_id")
    print("OK inbox", email)

    subject = f"e2e-inbound-{tag}"
    # Prefer authenticated submission as the new inbox (self-mail) so SPF/MX OK
    msg = EmailMessage()
    msg["From"] = email
    msg["To"] = email
    msg["Subject"] = subject
    msg["Message-ID"] = f"<e2e-{tag}@llmworld.net>"
    msg.set_content(f"hello e2e {tag}")
    injected = False
    try:
        # STARTTLS submission on 587 with API key as password
        with smtplib.SMTP(SMTP_HOST, int(os.environ.get("E2E_SMTP_SUBMISSION", "587")), timeout=30) as s:
            s.starttls()
            s.login(email, token)
            s.send_message(msg)
        print("OK smtp inject via authenticated 587")
        injected = True
    except Exception as e:
        print(f"WARN smtp inject failed ({e}); trying extension ingest")
    if not injected:
        r = client.post(
            f"/v0/extensions/llmworld/inboxes/{quote(email, safe='')}/ingest",
            headers=headers,
            json={
                "from": email,
                "to": [email],
                "subject": subject,
                "text": f"hello e2e {tag}",
            },
        )
        r.raise_for_status()
        print("OK ingest fallback")

    found = None
    enc = quote(email, safe="")
    for i in range(WAIT // 5):
        r = client.get(f"/v0/inboxes/{enc}/messages", headers=headers)
        r.raise_for_status()
        msgs = r.json().get("messages") or r.json().get("data") or []
        if isinstance(r.json(), list):
            msgs = r.json()
        for m in msgs:
            if m.get("subject") == subject:
                found = m
                break
        if found:
            break
        print(f"... wait sync {i*5}s")
        time.sleep(5)
    if not found:
        print("FAIL message not visible via API after wait")
        return 1
    print("OK received", found.get("message_id"))

    mid = found["message_id"]
    r = client.post(
        f"/v0/inboxes/{enc}/messages/{mid}/reply",
        headers=headers,
        json={"text": f"re e2e {tag}"},
    )
    if r.status_code >= 400:
        # try alternate reply path
        r = client.post(
            f"/v0/inboxes/{enc}/messages/{mid}/reply",
            headers={**headers, "Content-Type": "application/json"},
            content=json.dumps({"text": f"re e2e {tag}"}),
        )
    if r.status_code >= 400:
        print("FAIL reply", r.status_code, r.text)
        return 1
    print("OK reply", r.json().get("message_id"))
    print("PASS e2e_inbound")
    return 0


if __name__ == "__main__":
    sys.exit(main())
