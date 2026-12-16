"""HTTP proxy from MCP tools → mail-api /v0 (same wire as CLI)."""

from __future__ import annotations

import json
import uuid
from typing import Any
from urllib.parse import quote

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


def _q(value: str, *, extra_safe: str = "@.") -> str:
    return quote(str(value), safe=extra_safe)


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


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x) for x in value]
    return [str(value)]


def _inbox_params(args: dict[str, Any]) -> dict[str, Any] | None:
    if args.get("inbox_id"):
        return {"inbox_id": args["inbox_id"]}
    return None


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
            "STOP: full api_key is in the email body sent to human_email "
            "(not this response, not a claim link). "
            "Ask the human to copy the key from that email, then save it."
        )
        return tool_result_text({"provision": data, "next": note})

    if name == "list_capabilities":
        data = await mail_request(
            "GET",
            "/v0/extensions/llmworld/agent/capabilities",
        )
        return tool_result_text(data)

    if not api_key:
        raise MailProxyError(
            401,
            {
                "code": "missing_api_key",
                "message": "Pass Authorization: Bearer <api_key> or x-api-key on the MCP connection",
                "fix": "After the owner copies the api_key from the email body, configure MCP headers.",
            },
        )

    if name == "whoami":
        return tool_result_text(await mail_request("GET", "/v0/auth/me", api_key=api_key))

    if name == "list_inboxes":
        return tool_result_text(await mail_request("GET", "/v0/inboxes", api_key=api_key))

    if name == "create_inbox":
        payload = {"username": args["username"]}
        if args.get("display_name"):
            payload["display_name"] = args["display_name"]
        data = await mail_request(
            "POST",
            "/v0/inboxes",
            api_key=api_key,
            json_body=payload,
        )
        return tool_result_text(data)

    if name == "update_inbox":
        inbox_id = args["inbox_id"]
        payload = {
            k: args[k]
            for k in (
                "display_name",
                "bio",
                "daily_send_limit",
                "storage_quota_bytes",
            )
            if args.get(k) is not None
        }
        data = await mail_request(
            "PATCH",
            f"/v0/extensions/llmworld/inboxes/{_q(inbox_id)}",
            api_key=api_key,
            json_body=payload,
        )
        return tool_result_text(data)

    if name == "delete_inbox":
        inbox_id = args["inbox_id"]
        params: dict[str, Any] = {}
        if args.get("confirm_token"):
            params["confirm_token"] = args["confirm_token"]
        data = await mail_request(
            "DELETE",
            f"/v0/inboxes/{_q(inbox_id)}",
            api_key=api_key,
            params=params or None,
        )
        if not data:
            data = {"ok": True, "deleted": True}
        return tool_result_text(data)

    if name == "send_message":
        inbox_id = args["inbox_id"]
        body: dict[str, Any] = {
            "to": _as_list(args["to"]),
            "subject": args["subject"],
        }
        if args.get("text") is not None:
            body["text"] = args["text"]
        if args.get("html") is not None:
            body["html"] = args["html"]
        idem = args.get("idempotency_key") or str(uuid.uuid4())
        data = await mail_request(
            "POST",
            f"/v0/inboxes/{_q(inbox_id)}/messages/send",
            api_key=api_key,
            json_body=body,
            extra_headers={"Idempotency-Key": idem},
        )
        return tool_result_text(data)

    if name == "list_messages":
        inbox_id = args["inbox_id"]
        params = {}
        if args.get("limit") is not None:
            params["limit"] = args["limit"]
        if args.get("unread"):
            params["labels"] = "unread"
        data = await mail_request(
            "GET",
            f"/v0/inboxes/{_q(inbox_id)}/messages",
            api_key=api_key,
            params=params or None,
        )
        return tool_result_text(data)

    if name == "get_message":
        inbox_id = args["inbox_id"]
        message_id = args["message_id"]
        data = await mail_request(
            "GET",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_q(message_id, extra_safe='')}",
            api_key=api_key,
        )
        return tool_result_text(data)

    if name == "reply_message":
        inbox_id = args["inbox_id"]
        message_id = args["message_id"]
        body = {}
        if args.get("text") is not None:
            body["text"] = args["text"]
        if args.get("html") is not None:
            body["html"] = args["html"]
        data = await mail_request(
            "POST",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_q(message_id, extra_safe='')}/reply",
            api_key=api_key,
            json_body=body,
        )
        return tool_result_text(data)

    if name == "reply_all_message":
        inbox_id = args["inbox_id"]
        message_id = args["message_id"]
        body = {"reply_all": True}
        if args.get("text") is not None:
            body["text"] = args["text"]
        if args.get("html") is not None:
            body["html"] = args["html"]
        data = await mail_request(
            "POST",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_q(message_id, extra_safe='')}/reply-all",
            api_key=api_key,
            json_body=body,
        )
        return tool_result_text(data)

    if name == "forward_message":
        inbox_id = args["inbox_id"]
        message_id = args["message_id"]
        body = {"to": _as_list(args["to"])}
        if args.get("subject") is not None:
            body["subject"] = args["subject"]
        if args.get("text") is not None:
            body["text"] = args["text"]
        if args.get("html") is not None:
            body["html"] = args["html"]
        data = await mail_request(
            "POST",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_q(message_id, extra_safe='')}/forward",
            api_key=api_key,
            json_body=body,
        )
        return tool_result_text(data)

    if name == "update_message_labels":
        inbox_id = args["inbox_id"]
        message_id = args["message_id"]
        body = {}
        if args.get("add_labels") is not None:
            body["add_labels"] = _as_list(args["add_labels"])
        if args.get("remove_labels") is not None:
            body["remove_labels"] = _as_list(args["remove_labels"])
        data = await mail_request(
            "PATCH",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_q(message_id, extra_safe='')}",
            api_key=api_key,
            json_body=body,
        )
        return tool_result_text(data)

    if name == "get_attachment":
        inbox_id = args["inbox_id"]
        message_id = args["message_id"]
        attachment_id = args["attachment_id"]
        data = await mail_request(
            "GET",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_q(message_id, extra_safe='')}"
            f"/attachments/{_q(attachment_id, extra_safe='')}",
            api_key=api_key,
        )
        return tool_result_text(data)

    if name == "list_threads":
        inbox_id = args["inbox_id"]
        params = {}
        if args.get("limit") is not None:
            params["limit"] = args["limit"]
        data = await mail_request(
            "GET",
            f"/v0/inboxes/{_q(inbox_id)}/threads",
            api_key=api_key,
            params=params or None,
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

    if name == "list_contact_groups":
        data = await mail_request(
            "GET",
            "/v0/extensions/llmworld/contacts/groups",
            api_key=api_key,
            params=_inbox_params(args),
        )
        return tool_result_text(data)

    if name == "list_contacts":
        params = dict(_inbox_params(args) or {})
        if args.get("group"):
            params["group"] = args["group"]
        if args.get("group_id"):
            params["group_id"] = args["group_id"]
        if args.get("ungrouped"):
            params["ungrouped"] = "true"
        if args.get("q"):
            params["q"] = args["q"]
        data = await mail_request(
            "GET",
            "/v0/extensions/llmworld/contacts",
            api_key=api_key,
            params=params or None,
        )
        return tool_result_text(data)

    if name == "get_contact":
        params = _inbox_params(args)
        if args.get("contact_id"):
            path = f"/v0/extensions/llmworld/contacts/{_q(args['contact_id'], extra_safe='')}"
        elif args.get("email"):
            path = (
                "/v0/extensions/llmworld/contacts/by-email/"
                f"{_q(args['email'], extra_safe='')}"
            )
        else:
            raise MailProxyError(
                400,
                {"code": "validation_error", "message": "email or contact_id required"},
            )
        data = await mail_request("GET", path, api_key=api_key, params=params)
        return tool_result_text(data)

    if name == "create_contact":
        payload = {"email": args["email"]}
        for k in (
            "inbox_id",
            "display_name",
            "note",
            "organization",
            "relation",
            "do_not_contact",
        ):
            if args.get(k) is not None:
                payload[k] = args[k]
        params = _inbox_params(args)
        data = await mail_request(
            "POST",
            "/v0/extensions/llmworld/contacts",
            api_key=api_key,
            json_body=payload,
            params=params,
        )
        return tool_result_text(data)

    if name == "update_contact":
        contact_id = args["contact_id"]
        payload = {}
        for k in (
            "inbox_id",
            "email",
            "display_name",
            "note",
            "organization",
            "relation",
            "do_not_contact",
        ):
            if args.get(k) is not None:
                payload[k] = args[k]
        data = await mail_request(
            "PATCH",
            f"/v0/extensions/llmworld/contacts/{_q(contact_id, extra_safe='')}",
            api_key=api_key,
            json_body=payload,
            params=_inbox_params(args),
        )
        return tool_result_text(data)

    if name == "delete_contact":
        contact_id = args["contact_id"]
        data = await mail_request(
            "DELETE",
            f"/v0/extensions/llmworld/contacts/{_q(contact_id, extra_safe='')}",
            api_key=api_key,
            params=_inbox_params(args),
        )
        return tool_result_text(data or {"ok": True, "hidden": True})

    if name == "list_webhooks":
        data = await mail_request("GET", "/v0/webhooks", api_key=api_key)
        return tool_result_text(data)

    if name == "create_webhook":
        payload: dict[str, Any] = {"url": args["url"]}
        if args.get("event_types") is not None:
            payload["event_types"] = _as_list(args["event_types"])
        if args.get("inbox_ids") is not None:
            payload["inbox_ids"] = _as_list(args["inbox_ids"])
        data = await mail_request(
            "POST",
            "/v0/webhooks",
            api_key=api_key,
            json_body=payload,
        )
        return tool_result_text(data)

    if name == "delete_webhook":
        webhook_id = args["webhook_id"]
        data = await mail_request(
            "DELETE",
            f"/v0/webhooks/{_q(webhook_id, extra_safe='')}",
            api_key=api_key,
        )
        return tool_result_text(data or {"ok": True, "deleted": True})

    if name == "rotate_api_key":
        inbox_id = args["inbox_id"]
        payload = {}
        if args.get("confirm_token"):
            payload["confirm_token"] = args["confirm_token"]
        data = await mail_request(
            "POST",
            f"/v0/extensions/llmworld/inboxes/{_q(inbox_id)}/rotate-key",
            api_key=api_key,
            json_body=payload,
        )
        return tool_result_text(data)

    raise MailProxyError(400, {"code": "unknown_tool", "message": f"Unknown tool: {name}"})


_STR = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}
_INBOX = {**_STR, "description": "inbox id or email"}
_TO = {
    "oneOf": [
        {"type": "string"},
        {"type": "array", "items": {"type": "string"}},
    ]
}


TOOLS: list[dict[str, Any]] = [
    {
        "name": "provision_inbox",
        "description": (
            "Create an @llmworld.net inbox for an agent. Sends email to human_email "
            "with the full api_key in the message body. Does NOT return the key — "
            "stop and wait for the human to copy it from that email."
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
        "name": "list_capabilities",
        "description": "List agent capabilities (CLI / MCP / HTTP catalog).",
        "inputSchema": {"type": "object", "properties": {}},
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
        "name": "create_inbox",
        "description": "Create another inbox under this organization (org-scoped key).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "username": _STR,
                "display_name": _STR,
            },
            "required": ["username"],
        },
    },
    {
        "name": "update_inbox",
        "description": "Update display_name/bio (inbox_update) or per-inbox quota (quota_update).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "display_name": _STR,
                "bio": _STR,
                "daily_send_limit": _INT,
                "storage_quota_bytes": _INT,
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "delete_inbox",
        "description": (
            "Two-step delete. First call returns confirm_token; call again with "
            "confirm_token to permanently retire the address."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "confirm_token": _STR,
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "send_message",
        "description": "Send an email from an inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "to": _TO,
                "subject": _STR,
                "text": _STR,
                "html": _STR,
                "idempotency_key": _STR,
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
                "inbox_id": _INBOX,
                "limit": _INT,
                "unread": _BOOL,
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "get_message",
        "description": "Get one message by id.",
        "inputSchema": {
            "type": "object",
            "properties": {"inbox_id": _INBOX, "message_id": _STR},
            "required": ["inbox_id", "message_id"],
        },
    },
    {
        "name": "reply_message",
        "description": "Reply to a message.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "message_id": _STR,
                "text": _STR,
                "html": _STR,
            },
            "required": ["inbox_id", "message_id"],
        },
    },
    {
        "name": "reply_all_message",
        "description": "Reply-all to a message (others on the thread go to cc).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "message_id": _STR,
                "text": _STR,
                "html": _STR,
            },
            "required": ["inbox_id", "message_id"],
        },
    },
    {
        "name": "forward_message",
        "description": "Forward a message.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "message_id": _STR,
                "to": _TO,
                "subject": _STR,
                "text": _STR,
                "html": _STR,
            },
            "required": ["inbox_id", "message_id", "to"],
        },
    },
    {
        "name": "update_message_labels",
        "description": "Add/remove labels (e.g. mark read: add read, remove unread).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "message_id": _STR,
                "add_labels": {"type": "array", "items": {"type": "string"}},
                "remove_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["inbox_id", "message_id"],
        },
    },
    {
        "name": "get_attachment",
        "description": "Get attachment metadata for a message.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "message_id": _STR,
                "attachment_id": _STR,
            },
            "required": ["inbox_id", "message_id", "attachment_id"],
        },
    },
    {
        "name": "list_threads",
        "description": "List threads in an inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {"inbox_id": _INBOX, "limit": _INT},
            "required": ["inbox_id"],
        },
    },
    {
        "name": "send_quota",
        "description": "Query send quota for an inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {"inbox_id": _INBOX},
            "required": ["inbox_id"],
        },
    },
    {
        "name": "list_contact_groups",
        "description": "List contact groups. Org keys must pass inbox_id.",
        "inputSchema": {
            "type": "object",
            "properties": {"inbox_id": _INBOX},
        },
    },
    {
        "name": "list_contacts",
        "description": "List / search contacts. Org keys must pass inbox_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "group": _STR,
                "group_id": _STR,
                "ungrouped": _BOOL,
                "q": _STR,
            },
        },
    },
    {
        "name": "get_contact",
        "description": "Get a contact by email or contact_id. Org keys must pass inbox_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "email": _STR,
                "contact_id": _STR,
            },
        },
    },
    {
        "name": "create_contact",
        "description": "Create a contact. Org keys must pass inbox_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "email": _STR,
                "display_name": _STR,
                "note": _STR,
                "organization": _STR,
                "relation": _STR,
                "do_not_contact": _BOOL,
            },
            "required": ["email"],
        },
    },
    {
        "name": "update_contact",
        "description": "Update a contact. Org keys must pass inbox_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "contact_id": _STR,
                "email": _STR,
                "display_name": _STR,
                "note": _STR,
                "organization": _STR,
                "relation": _STR,
                "do_not_contact": _BOOL,
            },
            "required": ["contact_id"],
        },
    },
    {
        "name": "delete_contact",
        "description": "Hide/delete a contact. Org keys must pass inbox_id.",
        "inputSchema": {
            "type": "object",
            "properties": {"inbox_id": _INBOX, "contact_id": _STR},
            "required": ["contact_id"],
        },
    },
    {
        "name": "list_webhooks",
        "description": "List HTTPS webhooks.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "create_webhook",
        "description": "Create an HTTPS webhook (url must be https://).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": _STR,
                "event_types": {"type": "array", "items": {"type": "string"}},
                "inbox_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["url"],
        },
    },
    {
        "name": "delete_webhook",
        "description": "Delete a webhook.",
        "inputSchema": {
            "type": "object",
            "properties": {"webhook_id": _STR},
            "required": ["webhook_id"],
        },
    },
    {
        "name": "rotate_api_key",
        "description": (
            "Two-step rotate. First call returns confirm_token (rk_ prefix); "
            "confirm emails a new api_key to the owner and disables previous inbox keys."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": _INBOX,
                "confirm_token": _STR,
            },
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
