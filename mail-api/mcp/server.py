#!/usr/bin/env python3
"""Minimal MCP-style tool bridge pointing at llmworld mail-api (/v0).

This is a thin HTTP tool server description for Cursor/Claude-compatible agents.
It does not re-implement AgentMail's hosted MCP; it documents tools that call
the same wire paths so an MCP host can proxy to llmworld.

Usage:
  export MAIL_API_BASE=https://mail.llmworld.net
  export AGENTMAIL_API_KEY=am_...
  python server.py   # prints tool catalog JSON
"""

from __future__ import annotations

import json
import os
import urllib.request

BASE = os.environ.get("MAIL_API_BASE", "https://mail.llmworld.net").rstrip("/")
KEY = os.environ.get("AGENTMAIL_API_KEY", "")

TOOLS = [
    {
        "name": "list_inboxes",
        "description": "List AgentMail-compatible inboxes",
        "path": "/v0/inboxes",
        "method": "GET",
    },
    {
        "name": "create_inbox",
        "description": "Create an inbox",
        "path": "/v0/inboxes",
        "method": "POST",
        "body": {"username": "string?", "display_name": "string?"},
    },
    {
        "name": "send_message",
        "description": "Send a message from an inbox",
        "path": "/v0/inboxes/{inbox_id}/messages/send",
        "method": "POST",
        "body": {"to": ["email"], "subject": "string", "text": "string"},
    },
    {
        "name": "list_messages",
        "description": "List messages in an inbox",
        "path": "/v0/inboxes/{inbox_id}/messages",
        "method": "GET",
    },
    {
        "name": "reply_message",
        "description": "Reply to a message",
        "path": "/v0/inboxes/{inbox_id}/messages/{message_id}/reply",
        "method": "POST",
        "body": {"text": "string"},
    },
    {
        "name": "list_threads",
        "description": "List threads",
        "path": "/v0/inboxes/{inbox_id}/threads",
        "method": "GET",
    },
]


def call(method: str, path: str, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        BASE + path,
        data=data,
        headers={
            "Authorization": f"Bearer {KEY}",
            "Content-Type": "application/json",
        },
        method=method,
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode() or "{}")


if __name__ == "__main__":
    print(json.dumps({"base": BASE, "tools": TOOLS}, indent=2))
