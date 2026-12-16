"""Hosted MCP HTTP endpoint (JSON-RPC subset for Cursor / remote MCP clients).

Public URL: https://agentmail.llmworld.net/mcp
Auth: Authorization: Bearer <api_key> or x-api-key: <api_key>
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from mcp.proxy import TOOLS, MailProxyError, call_tool, extract_api_key

router = APIRouter(tags=["mcp"])

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "llmworld-mail", "version": "0.2.0"}


def _rpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _onboarding_docs_url(accept_language: str | None) -> str:
    primary = (accept_language or "").split(",")[0].strip().split(";")[0].strip().lower()
    if primary.startswith("en"):
        return "https://agentmail.llmworld.net/en/agent-onboarding.md"
    return "https://agentmail.llmworld.net/zh/agent-onboarding.md"


async def _handle_rpc(
    msg: dict[str, Any],
    api_key: str | None,
    *,
    accept_language: str | None = None,
) -> dict[str, Any] | None:
    if msg.get("jsonrpc") != "2.0":
        return _rpc_error(msg.get("id"), -32600, "Invalid Request: jsonrpc must be 2.0")

    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id
    if req_id is None and method and str(method).startswith("notifications/"):
        return None

    if method == "initialize":
        docs = _onboarding_docs_url(accept_language)
        return _rpc_result(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": (
                    "llmworld Mail MCP. After provision_inbox, STOP — the full api_key "
                    "is in the owner email body (not a claim link). "
                    f"Docs: {docs} · MCP guide: https://agentmail.llmworld.net/en/AgentPost.md#8-mcp "
                    "(中文: https://agentmail.llmworld.net/zh/AgentPost.md#8-mcp) "
                    "· Capabilities: https://agentmail.llmworld.net/v0/extensions/llmworld/agent/capabilities"
                ),
            },
        )

    if method == "ping":
        return _rpc_result(req_id, {})

    if method == "tools/list":
        return _rpc_result(req_id, {"tools": TOOLS})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not name:
            return _rpc_error(req_id, -32602, "tools/call requires params.name")
        try:
            text = await call_tool(str(name), arguments, api_key)
            return _rpc_result(
                req_id,
                {"content": [{"type": "text", "text": text}], "isError": False},
            )
        except MailProxyError as e:
            return _rpc_result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"status": e.status, "error": e.body},
                                ensure_ascii=False,
                            ),
                        }
                    ],
                    "isError": True,
                },
            )
        except KeyError as e:
            return _rpc_error(req_id, -32602, f"Missing argument: {e}")
        except Exception as e:
            return _rpc_error(req_id, -32000, str(e))

    if method in ("resources/list", "prompts/list"):
        key = "resources" if method.startswith("resources") else "prompts"
        return _rpc_result(req_id, {key: []})

    return _rpc_error(req_id, -32601, f"Method not found: {method}")


@router.get("/mcp")
@router.get("/mcp/")
async def mcp_get():
    """Discovery / health for browsers and simple probes."""
    return {
        "name": SERVER_INFO["name"],
        "version": SERVER_INFO["version"],
        "protocolVersion": PROTOCOL_VERSION,
        "transport": "streamable-http",
        "endpoint": "https://agentmail.llmworld.net/mcp",
        "auth": "Authorization: Bearer <api_key> or x-api-key",
        "docs": "https://agentmail.llmworld.net/llms.txt",
        "tools": [t["name"] for t in TOOLS],
    }


@router.post("/mcp")
@router.post("/mcp/")
async def mcp_post(
    request: Request,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
):
    api_key = extract_api_key(authorization, x_api_key)
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse(
            _rpc_error(None, -32700, "Parse error"),
            status_code=400,
        )

    if isinstance(payload, list):
        out: list[Any] = []
        for item in payload:
            if not isinstance(item, dict):
                out.append(_rpc_error(None, -32600, "Invalid Request"))
                continue
            res = await _handle_rpc(item, api_key, accept_language=accept_language)
            if res is not None:
                out.append(res)
        return JSONResponse(out)

    if not isinstance(payload, dict):
        return JSONResponse(_rpc_error(None, -32600, "Invalid Request"), status_code=400)

    res = await _handle_rpc(payload, api_key, accept_language=accept_language)
    if res is None:
        return PlainTextResponse("", status_code=202)
    return JSONResponse(res)
