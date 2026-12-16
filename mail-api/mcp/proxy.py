"""HTTP proxy from MCP tools → mail-api /v0 (same wire as CLI)."""

from __future__ import annotations

import json
import uuid
from typing import Any

import os

import httpx

# Prefer loopback when running inside mail-api (avoid hairpin via public edge).
INTERNAL_BASE = os.environ.get("MAIL_API_INTERNAL_BASE", "http://127.0.0.1:8091").rstrip(
    "/"
)


class MailProxyError(Exception):
    def __init__(self, status: int, body: Any):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status}: {body}")


def _summarize(body: Any) -> str:
    if isinstance(body, dict):
        parts = [
            str(body.get(k))
            for k in ("code", "name", "message", "fix")
            if body.get(k)
        ]
        if parts:
            return " | ".join(parts)
    return str(body)[:500]


async def mail_request(
    method: str,
    path: str,
    *,
    api_key: str | None = None,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> Any:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if extra_headers:
        headers.update(extra_headers)
    url = INTERNAL_BASE + path
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        resp = await client.request(
            method,
            url,
            headers=headers,
            json=json_body,
            params=params,
        )
    body: Any
    try:
        body = resp.json() if resp.content else {}
    except Exception:
        body = resp.text
    if resp.status_code >= 400:
        raise MailProxyError(resp.status_code, body)
    return body


def tool_result_text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


async def call_tool(name: str, arguments: dict[str, Any], api_key: str | None) -> str:
    args = arguments or {}
    if name == "provision_inbox":
        payload = {
            "human_email": args["human_email"],
            "username": args["username"],
        }
        if args.get("display_name"):
            payload["display_name"] = args["display_name"]
        data = await mail_request(
            "POST",
            "/v0/agent/provision",
            json_body=payload,
        )
        note = (
            "STOP: full api_key is NOT in this response. "
            "Ask the human to open the claim email, then save the key."
        )
        return tool_result_text({"provision": data, "next": note})

    if not api_key:
        raise MailProxyError(
            401,
            {
                "code": "missing_api_key",
                "message": "Pass Authorization: Bearer <api_key> or x-api-key on the MCP connection",
                "fix": "After claim, configure the MCP server headers with the api_key.",
            },
        )

    if name == "whoami":
        return tool_result_text(await mail_request("GET", "/v0/auth/me", api_key=api_key))

    if name == "list_inboxes":
        return tool_result_text(await mail_request("GET", "/v0/inboxes", api_key=api_key))

    if name == "send_message":
        inbox_id = args["inbox_id"]
        body: dict[str, Any] = {
            "to": args["to"] if isinstance(args["to"], list) else [args["to"]],
            "subject": args["subject"],
        }
        if args.get("text") is not None:
            body["text"] = args["text"]
        if args.get("html") is not None:
            body["html"] = args["html"]
        idem = args.get("idempotency_key") or str(uuid.uuid4())
        data = await mail_request(
            "POST",
            f"/v0/inboxes/{inbox_id}/messages/send",
            api_key=api_key,
            json_body=body,
            extra_headers={"Idempotency-Key": idem},
        )
        return tool_result_text(data)

    if name == "list_messages":
        inbox_id = args["inbox_id"]
        params: dict[str, Any] = {}
        if args.get("limit") is not None:
            params["limit"] = args["limit"]
        if args.get("unread"):
            params["labels"] = "unread"
        data = await mail_request(
            "GET",
            f"/v0/inboxes/{inbox_id}/messages",
            api_key=api_key,
            params=params or None,
        )
        return tool_result_text(data)

    if name == "get_message":
        inbox_id = args["inbox_id"]
        message_id = args["message_id"]
        data = await mail_request(
            "GET",
            f"/v0/inboxes/{inbox_id}/messages/{message_id}",
            api_key=api_key,
        )
        return tool_result_text(data)

    if name == "send_quota":
        inbox_id = args["inbox_id"]
        data = await mail_request(
            "GET",
            "/v0/extensions/llmworld/send-quota",
            api_key=api_key,
            params={"inbox_id": inbox_id},
        )
        return tool_result_text(data)

    raise MailProxyError(400, {"code": "unknown_tool", "message": f"Unknown tool: {name}"})


TOOLS: list[dict[str, Any]] = [
    {
        "name": "provision_inbox",
        "description": (
            "Create an @llmworld.net inbox for an agent. Sends a claim email to human_email. "
            "Does NOT return the full api_key — stop and wait for the human to claim it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "human_email": {
                    "type": "string",
                    "description": "Owner email (not @llmworld.net)",
                },
                "username": {
                    "type": "string",
                    "description": "Local-part → {username}@llmworld.net",
                },
                "display_name": {"type": "string"},
            },
            "required": ["human_email", "username"],
        },
    },
    {
        "name": "whoami",
        "description": "Return the authenticated agent identity (GET /v0/auth/me).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_inboxes",
        "description": "List inboxes for the API key.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "send_message",
        "description": "Send an email from an inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {"type": "string", "description": "inbox id or email"},
                "to": {
                    "oneOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "string"}},
                    ]
                },
                "subject": {"type": "string"},
                "text": {"type": "string"},
                "html": {"type": "string"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["inbox_id", "to", "subject"],
        },
    },
    {
        "name": "list_messages",
        "description": "List messages in an inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {"type": "string"},
                "limit": {"type": "integer"},
                "unread": {"type": "boolean"},
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "get_message",
        "description": "Get one message by id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {"type": "string"},
                "message_id": {"type": "string"},
            },
            "required": ["inbox_id", "message_id"],
        },
    },
    {
        "name": "send_quota",
        "description": "Query send quota for an inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {"inbox_id": {"type": "string"}},
            "required": ["inbox_id"],
        },
    },
]


def extract_api_key(
    authorization: str | None,
    x_api_key: str | None,
) -> str | None:
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if authorization:
        parts = authorization.split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
        if authorization.strip():
            return authorization.strip()
    return None
