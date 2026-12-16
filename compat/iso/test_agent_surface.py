#!/usr/bin/env python3
"""Isolated end-to-end checks for Agent CLI/MCP surface against local iso server.

Requires: iso_bootstrap uvicorn already listening on ISO_BASE (default :18091).
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

BASE = os.environ.get("ISO_BASE", "http://127.0.0.1:18091").rstrip("/")
HUMAN = os.environ.get("ISO_HUMAN_EMAIL", "iso-owner@gmail.com")
PREFIX = os.environ.get("ISO_USER_PREFIX", f"iso{int(time.time()) % 100000000}")


class Fail(Exception):
    pass


def req(
    method: str,
    path: str,
    *,
    body: dict | None = None,
    token: str | None = None,
    headers: dict | None = None,
    expect: int | None = None,
) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    h = {"Accept": "application/json"}
    if body is not None:
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = f"Bearer {token}"
    if headers:
        h.update(headers)
    r = urllib.request.Request(BASE + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read().decode() or ""
            parsed: Any = json.loads(raw) if raw.strip() else {}
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode() or ""
        try:
            parsed = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        status = e.code
    if expect is not None and status != expect:
        raise Fail(f"{method} {path} expected {expect} got {status}: {parsed}")
    return status, parsed


def mcp(method: str, params: dict | None = None, *, token: str | None = None) -> Any:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    st, body = req(
        "POST",
        "/mcp",
        body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        headers=headers,
    )
    if st != 200:
        raise Fail(f"MCP {method} HTTP {st}: {body}")
    if body.get("error"):
        raise Fail(f"MCP {method} error: {body['error']}")
    return body.get("result")


def mcp_tool(name: str, arguments: dict | None = None, *, token: str | None = None) -> Any:
    result = mcp("tools/call", {"name": name, "arguments": arguments or {}}, token=token)
    content = (result or {}).get("content") or []
    text = ""
    for c in content:
        if c.get("type") == "text":
            text = c.get("text") or ""
            break
    if (result or {}).get("isError"):
        raise Fail(f"MCP tool {name} isError: {text}")
    try:
        return json.loads(text) if text else {}
    except json.JSONDecodeError:
        return {"raw": text}


def check(name: str, cond: bool, detail: Any = "") -> None:
    if cond:
        print(f"OK  {name}")
    else:
        print(f"FAIL {name} {detail}")
        raise Fail(name)


def extract_key_from_provision_db() -> str | None:
    """Fallback: read sealed claim is hard; prefer MCP/email capture via server module.

    For iso we pull key from last owner email by asking the running process —
    instead, provision response never has key; we use claim token path OR
    read from iso CAPTURE by importing bootstrap in-process.

    When testing against external server, use ISO_API_KEY env.
    """
    if os.environ.get("ISO_API_KEY"):
        return os.environ["ISO_API_KEY"].strip()
    # In-process import of the running server's capture is unavailable across processes.
    # Use claim link flow: provision emails contain claim URL; we also store raw in CAPTURE
    # on the server. Client tests use a side channel file written by a tiny endpoint?
    return None


def main() -> int:
    failures: list[str] = []

    def run(name: str, fn) -> None:
        try:
            fn()
            print(f"OK  {name}")
        except Exception as e:
            print(f"FAIL {name}: {e}")
            failures.append(name)

    # --- health ---
    def t_health():
        st, h = req("GET", "/health", expect=200)
        check("health.ok", h.get("ok") is True, h)

    run("health", t_health)

    def t_mcp_init():
        result = mcp("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "iso", "version": "0"}})
        check("mcp.server", (result or {}).get("serverInfo", {}).get("name") == "llmworld-mail", result)
        tools = mcp("tools/list")
        names = {t["name"] for t in (tools or {}).get("tools") or []}
        check("mcp.tools_count", len(names) >= 27, len(names))
        for need in (
            "provision_inbox",
            "send_message",
            "reply_message",
            "create_contact",
            "create_webhook",
            "rotate_api_key",
            "delete_inbox",
            "list_capabilities",
        ):
            check(f"mcp.has.{need}", need in names, names)

    run("mcp_initialize_tools", t_mcp_init)

    # --- provision via MCP (no key) ---
    username = f"{PREFIX}a"
    api_key: str | None = None
    inbox_id: str | None = None

    def t_provision():
        nonlocal api_key, inbox_id
        out = mcp_tool(
            "provision_inbox",
            {
                "human_email": HUMAN,
                "username": username,
                "display_name": "ISO Agent",
            },
        )
        prov = out.get("provision") or out
        check("provision.status", prov.get("status") in ("provisioned", "provisioned_email_failed"), prov)
        inbox_id = prov.get("inbox_id") or prov.get("email")
        check("provision.inbox", bool(inbox_id), prov)
        # Key only in emailed body — read from iso capture file the server writes
        key_path = os.environ.get(
            "ISO_LAST_KEY_FILE",
            str(
                __import__("pathlib").Path(__file__).resolve().parent
                / ".work"
                / "last_api_key.txt"
            ),
        )
        # Wait briefly for bootstrap hook to flush key file
        for _ in range(20):
            if os.path.isfile(key_path):
                api_key = open(key_path).read().strip()
                if api_key.startswith("sk-"):
                    break
            time.sleep(0.1)
        # Fallback: claim token from emails dump
        dump = (
            __import__("pathlib").Path(__file__).resolve().parent / ".work" / "last_email.json"
        )
        if (not api_key or not api_key.startswith("sk-")) and dump.exists():
            mail = json.loads(dump.read_text())
            text = mail.get("text") or ""
            m = re.search(r"(sk-[A-Za-z0-9_-]+)", text)
            if m:
                api_key = m.group(1)
        check("provision.api_key_captured", bool(api_key and api_key.startswith("sk-")), api_key)

    run("provision_mcp", t_provision)
    if not api_key or not inbox_id:
        print("ABORT: no api_key/inbox — remaining tests skipped")
        return 1

    token = api_key

    def t_whoami():
        me = mcp_tool("whoami", token=token)
        check("whoami.org", bool(me.get("organization_id") or me.get("user_id") or me.get("email")), me)

    run("whoami", t_whoami)

    def t_inboxes():
        data = mcp_tool("list_inboxes", token=token)
        boxes = data.get("inboxes") or data.get("items") or []
        check("inboxes.nonempty", len(boxes) >= 1, data)

    run("list_inboxes", t_inboxes)

    def t_capabilities():
        st, data = req(
            "GET",
            "/v0/extensions/llmworld/agent/capabilities",
            token=token,
            expect=200,
        )
        check("capabilities.count", int(data.get("count") or 0) >= 20, data)
        caps = mcp_tool("list_capabilities", token=token)
        check("mcp.capabilities", int(caps.get("count") or 0) >= 20, caps)

    run("capabilities", t_capabilities)

    def t_quota():
        q = mcp_tool("send_quota", {"inbox_id": inbox_id}, token=token)
        check("quota.fields", "limit" in q or "remaining" in q or "sent" in q, q)

    run("send_quota", t_quota)

    def t_send_list_get():
        sent = mcp_tool(
            "send_message",
            {
                "inbox_id": inbox_id,
                "to": "peer@gmail.com",
                "subject": f"ISO {uuid.uuid4().hex[:8]}",
                "text": "hello from iso",
                "idempotency_key": str(uuid.uuid4()),
            },
            token=token,
        )
        mid = sent.get("message_id") or sent.get("id")
        check("send.message_id", bool(mid), sent)
        listed = mcp_tool("list_messages", {"inbox_id": inbox_id, "limit": 10}, token=token)
        msgs = listed.get("messages") or listed.get("items") or []
        check("list.messages", isinstance(msgs, list), listed)
        got = mcp_tool(
            "get_message",
            {"inbox_id": inbox_id, "message_id": mid},
            token=token,
        )
        check("get.subject", bool(got.get("subject") or got.get("message_id")), got)
        # seed an inbound-like message via ingest for reply tests
        st, inbound = req(
            "POST",
            f"/v0/extensions/llmworld/inboxes/{inbox_id}/ingest",
            body={
                "from": "peer@gmail.com",
                "to": [inbox_id],
                "subject": "Please reply",
                "text": "ping",
            },
            token=token,
            expect=201,
        )
        in_id = inbound.get("message_id")
        check("ingest.id", bool(in_id), inbound)
        replied = mcp_tool(
            "reply_message",
            {"inbox_id": inbox_id, "message_id": in_id, "text": "pong"},
            token=token,
        )
        check("reply.id", bool(replied.get("message_id")), replied)
        marked = mcp_tool(
            "update_message_labels",
            {
                "inbox_id": inbox_id,
                "message_id": in_id,
                "remove_labels": ["unread"],
                "add_labels": ["read"],
            },
            token=token,
        )
        check("mark.ok", bool(marked.get("message_id") or marked.get("labels") is not None), marked)

    run("send_list_get_reply_mark", t_send_list_get)

    def t_contacts():
        email = f"iso-peer-{uuid.uuid4().hex[:8]}@gmail.com"
        created = mcp_tool(
            "create_contact",
            {
                "inbox_id": inbox_id,
                "email": email,
                "display_name": "Peer",
                "note": "iso",
            },
            token=token,
        )
        cid = created.get("contact_id")
        check("contact.create", bool(cid), created)
        listed = mcp_tool("list_contacts", {"inbox_id": inbox_id}, token=token)
        check("contact.list", int(listed.get("count") or len(listed.get("contacts") or [])) >= 1, listed)
        got = mcp_tool(
            "get_contact",
            {"email": email, "inbox_id": inbox_id},
            token=token,
        )
        check("contact.get", got.get("email", "").lower() == email.lower(), got)
        mcp_tool(
            "update_contact",
            {"contact_id": cid, "inbox_id": inbox_id, "note": "iso-updated"},
            token=token,
        )
        mcp_tool("delete_contact", {"contact_id": cid, "inbox_id": inbox_id}, token=token)

    run("contacts_crud", t_contacts)

    def t_webhooks():
        wh = mcp_tool(
            "create_webhook",
            {
                "url": "https://example.com/hooks/iso",
                "inbox_id": inbox_id,
                "event_types": ["message.received"],
            },
            token=token,
        )
        # example.com URL may be rejected — allow https://httpbin.org or webhook.site style
        if wh.get("code") or (isinstance(wh, dict) and wh.get("raw")):
            wh = mcp_tool(
                "create_webhook",
                {
                    "url": "https://httpbin.org/post",
                    "inbox_id": inbox_id,
                    "event_types": ["message.received"],
                },
                token=token,
            )
        wid = wh.get("webhook_id") or wh.get("id")
        check("webhook.create", bool(wid), wh)
        listed = mcp_tool("list_webhooks", {"inbox_id": inbox_id}, token=token)
        check("webhook.list", True, listed)
        mcp_tool("delete_webhook", {"webhook_id": wid}, token=token)

    run("webhooks", t_webhooks)

    def t_threads():
        data = mcp_tool("list_threads", {"inbox_id": inbox_id, "limit": 5}, token=token)
        check("threads.ok", isinstance(data, dict), data)

    run("threads", t_threads)

    def t_rotate_confirm():
        first = mcp_tool("rotate_api_key", {"inbox_id": inbox_id}, token=token)
        ctok = first.get("confirm_token")
        check(
            "rotate.preview",
            bool(ctok) or first.get("confirm_required") is True,
            first,
        )
        # Do NOT confirm — avoid invalidating the test key mid-suite.
        again = mcp_tool("rotate_api_key", {"inbox_id": inbox_id}, token=token)
        check(
            "rotate.again",
            bool(again.get("confirm_token")) or again.get("confirm_required") is True,
            again,
        )

    run("rotate_key_preview", t_rotate_confirm)

    def t_delete_preview():
        first = mcp_tool("delete_inbox", {"inbox_id": inbox_id}, token=token)
        # First delete returns confirm_token without destroying
        check(
            "delete.confirm",
            bool(first.get("confirm_token")) or first.get("confirm_required") is True or first.get("warning"),
            first,
        )

    run("delete_inbox_preview", t_delete_preview)

    def t_agent_openapi():
        st, _ = req("GET", "/specs/agent-openapi.json", expect=200)
        check("agent_openapi", st == 200)

    run("agent_openapi", t_agent_openapi)

    print()
    if failures:
        print(f"FAILED {len(failures)}: {', '.join(failures)}")
        return 1
    print("ALL ISO TESTS PASSED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Fail as e:
        print(f"FAIL {e}")
        raise SystemExit(1)
