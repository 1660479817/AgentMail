#!/usr/bin/env python3
"""Minimal e2e flow: ensure local key → register → seal for recipient.

Usage:
  export MAIL_API_BASE=https://agentmail.llmworld.net
  export MAIL_API_KEY=am_...
  export MAIL_INBOX=alice@llmworld.net
  python e2e_example.py bob@llmworld.net "secret hello"
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request

from crypto_e2e import (
    default_key_path,
    fetch_recipient_key,
    generate_keypair,
    load_private_key,
    public_key_b64,
    register_public_key,
    save_private_key,
    seal_string,
)


def main() -> int:
    base = os.environ.get("MAIL_API_BASE", "https://agentmail.llmworld.net").rstrip("/")
    api_key = os.environ["MAIL_API_KEY"]
    inbox = os.environ["MAIL_INBOX"]
    if len(sys.argv) < 3:
        print("usage: e2e_example.py <to_email> <plaintext>", file=sys.stderr)
        return 2
    to_email, plaintext = sys.argv[1], sys.argv[2]

    path = default_key_path(inbox)
    if path.exists():
        sk, pk, kid = load_private_key(path)
    else:
        sk, pk, kid = generate_keypair()
        save_private_key(path, sk, public_raw=pk)
        print(f"wrote private key {path} (mode 600)", file=sys.stderr)

    reg = register_public_key(
        base_url=base, api_key=api_key, inbox_id=inbox, public_raw=pk, kid=kid
    )
    print(f"registered kid={reg.get('kid')}", file=sys.stderr)

    peer = fetch_recipient_key(base_url=base, api_key=api_key, email=to_email)
    sealed = seal_string(
        plaintext, recipient_public_b64=peer["public_key"], kid=peer["kid"]
    )
    body = json.dumps(
        {
            "to": [to_email],
            "subject": "e2e",
            "text": sealed,
            "crypto_mode": "e2e",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/v0/inboxes/{inbox}/messages/send",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req) as resp:
        out = json.loads(resp.read().decode("utf-8"))
    print(json.dumps({"message_id": out.get("message_id"), "body_crypto": out.get("body_crypto")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
