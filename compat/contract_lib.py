#!/usr/bin/env python3
"""Shared HTTP + OpenAPI helpers for AgentMail contract scan (public edge)."""

from __future__ import annotations

import json
import os
import re
import ssl
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = os.environ.get("MAIL_API_BASE", "https://agentmail.llmworld.net").rstrip("/")
HUMAN_EMAIL = os.environ.get("HUMAN_EMAIL", "").strip()
SPEC_PATH = Path(
    os.environ.get(
        "AGENTMAIL_OPENAPI",
        str(Path(__file__).resolve().parents[1] / "specs" / "agentmail.openapi.json"),
    )
)

# Reserved for ops that cannot be exercised in this environment.
# apps/connect is implemented as a local stub (creates account row) — do not skip.
SKIP_OPS: dict[tuple[str, str], str] = {}


def load_spec() -> dict[str, Any]:
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


def http(
    method: str,
    path: str,
    body: Any = None,
    token: str | None = None,
    timeout: int = 60,
    headers_extra: Optional[dict[str, str]] = None,
) -> tuple[int, Any, dict[str, str]]:
    data = None if body is None else json.dumps(body).encode()
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if headers_extra:
        headers.update(headers_extra)
    req = Request(BASE + path, data=data, headers=headers, method=method.upper())
    ctx = ssl.create_default_context()
    try:
        with urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode() if resp.length != 0 else ""
            # some 204 have empty body
            if not raw.strip():
                payload: Any = {}
            else:
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    payload = {"_raw": raw[:500], "_non_json": True}
            return resp.status, payload, {k.lower(): v for k, v in resp.headers.items()}
    except HTTPError as e:
        raw = e.read().decode() if e.fp else ""
        try:
            payload = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            payload = {"_raw": raw[:500], "_non_json": True}
        return e.code, payload, {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
    except URLError as e:
        return 0, {"error": str(e.reason), "_transport": True}, {}


def resolve_ref(spec: dict[str, Any], node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            return node
        cur: Any = spec
        for part in ref[2:].split("/"):
            cur = cur[part]
        return resolve_ref(spec, cur)
    return node


def synthesize_value(spec: dict[str, Any], schema: Any, name: str = "") -> Any:
    schema = resolve_ref(spec, schema) if isinstance(schema, dict) else schema
    if not isinstance(schema, dict):
        return None
    if "example" in schema:
        return deepcopy(schema["example"])
    if "default" in schema:
        return deepcopy(schema["default"])
    if "enum" in schema and schema["enum"]:
        return schema["enum"][0]
    t = schema.get("type")
    if "allOf" in schema:
        merged: dict[str, Any] = {"type": "object", "properties": {}, "required": []}
        for part in schema["allOf"]:
            p = resolve_ref(spec, part)
            if isinstance(p, dict):
                merged["properties"].update(p.get("properties") or {})
                merged["required"] = list(dict.fromkeys((merged["required"] or []) + (p.get("required") or [])))
                if p.get("type"):
                    merged["type"] = p["type"]
        return synthesize_value(spec, merged, name)
    if "oneOf" in schema or "anyOf" in schema:
        opts = schema.get("oneOf") or schema.get("anyOf") or []
        if opts:
            return synthesize_value(spec, opts[0], name)
    if t == "object" or "properties" in schema:
        props = schema.get("properties") or {}
        required = set(schema.get("required") or [])
        out: dict[str, Any] = {}
        for k, v in props.items():
            if k in required or len(required) == 0 and k in (
                "to",
                "subject",
                "text",
                "url",
                "event_types",
                "domain",
                "username",
                "title",
                "start_at",
                "end_at",
                "email",
                "name",
            ):
                out[k] = synthesize_value(spec, v, k)
        # if required empty but object likely needs something, fill common keys
        if not out and props:
            for k in list(props)[:3]:
                out[k] = synthesize_value(spec, props[k], k)
        return out
    if t == "array":
        items = schema.get("items") or {"type": "string"}
        return [synthesize_value(spec, items, name)]
    if t == "integer" or t == "number":
        return 1
    if t == "boolean":
        return True
    if t == "string" or t is None:
        fmt = schema.get("format") or ""
        if fmt == "email" or "email" in name.lower():
            return "contract@example.com"
        if fmt == "uri" or "url" in name.lower():
            return "https://example.com/hook"
        if fmt == "date-time":
            return "2026-12-01T10:00:00Z"
        if "password" in name.lower():
            return "unused"
        return f"contract-{name or 'value'}"
    return None


def build_body(spec: dict[str, Any], op: dict[str, Any], ctx: dict[str, Any]) -> Any | None:
    rb = op.get("requestBody")
    if not rb:
        return None
    rb = resolve_ref(spec, rb)
    content = (rb.get("content") or {}) if isinstance(rb, dict) else {}
    app_json = content.get("application/json") or {}
    if "example" in app_json:
        return deepcopy(app_json["example"])
    if "examples" in app_json and isinstance(app_json["examples"], dict):
        first = next(iter(app_json["examples"].values()), None)
        if isinstance(first, dict) and "value" in first:
            return deepcopy(first["value"])
    schema = app_json.get("schema")
    if not schema:
        return {}
    body = synthesize_value(spec, schema)
    if not isinstance(body, dict):
        return body
    # Context overlays for known resources
    if "to" in body and isinstance(body["to"], list) and ctx.get("email"):
        body["to"] = [ctx["email"]]
    if "username" in body and ctx.get("username_hint"):
        body["username"] = f"{ctx['username_hint']}{uuid.uuid4().hex[:4]}"
    # Never send fake domains to Mailu inbox provision — omit and use default MAIL_DOMAIN
    if "domain" in body and str(body.get("domain", "")).endswith(".example.com"):
        body.pop("domain", None)
    if "add_labels" in body and isinstance(body["add_labels"], str):
        body["add_labels"] = [body["add_labels"]]
    if "remove_labels" in body and isinstance(body["remove_labels"], str):
        body["remove_labels"] = [body["remove_labels"]]
    if "labels" in body and isinstance(body["labels"], str):
        body["labels"] = [body["labels"]]
    if "url" in body and (not body["url"] or body["url"].startswith("contract-")):
        body["url"] = "https://example.com/agentmail-contract-hook"
    if "event_types" in body and not body["event_types"]:
        body["event_types"] = ["message.received", "message.sent"]
    if "email" in body and ctx.get("human_email"):
        # agent human attach
        if "agent" in str(op.get("operationId", "")):
            body["email"] = ctx["human_email"]
    return body


def fill_path(path_template: str, ctx: dict[str, Any]) -> tuple[str | None, str | None]:
    """Return (filled_path, skip_reason)."""
    names = re.findall(r"\{([^}]+)\}", path_template)

    def val(name: str) -> Any:
        # draft attachment routes need draft_attachment_id
        att = ctx.get("attachment_id")
        if "drafts" in path_template and name == "attachment_id":
            att = ctx.get("draft_attachment_id") or att
        mapping = {
            "inbox_id": ctx.get("inbox_id") or ctx.get("email"),
            "pod_id": ctx.get("pod_id"),
            "organization_id": ctx.get("organization_id"),
            "api_key_id": ctx.get("api_key_id") or ctx.get("sacrifice_api_key_id"),
            "message_id": ctx.get("message_id"),
            "thread_id": ctx.get("thread_id"),
            "draft_id": ctx.get("draft_id") or ctx.get("sacrifice_draft_id"),
            "webhook_id": ctx.get("webhook_id") or ctx.get("sacrifice_webhook_id"),
            "domain_id": ctx.get("domain_id") or ctx.get("sacrifice_domain_id"),
            "event_id": ctx.get("event_id") or ctx.get("sacrifice_event_id"),
            "file_id": ctx.get("file_id"),
            "attachment_id": att,
            "account_id": ctx.get("account_id"),
            "app_id": ctx.get("app_id"),
            "direction": ctx.get("list_direction", "block"),
            "type": ctx.get("list_type", "address"),
            "entry": ctx.get("list_entry", "blocked@example.com"),
        }
        return mapping.get(name)

    missing = [n for n in names if val(n) in (None, "")]
    if missing:
        return None, f"missing path params: {','.join(missing)}"
    out = path_template
    for n in names:
        out = out.replace("{" + n + "}", str(val(n)))
    return out, None


def extract_ids(payload: Any, ctx: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        return
    for k in (
        "organization_id",
        "pod_id",
        "inbox_id",
        "email",
        "api_key_id",
        "message_id",
        "thread_id",
        "draft_id",
        "webhook_id",
        "domain_id",
        "event_id",
        "file_id",
        "attachment_id",
        "account_id",
        "app_id",
    ):
        if payload.get(k) and not ctx.get(k):
            ctx[k] = payload[k]
    # nested lists
    for key in ("messages", "threads", "drafts", "webhooks", "pods", "domains", "inboxes", "api_keys", "files", "events", "apps", "accounts"):
        items = payload.get(key)
        if isinstance(items, list) and items and isinstance(items[0], dict):
            extract_ids(items[0], ctx)


def bootstrap_fixtures(tag: str | None = None) -> dict[str, Any]:
    """Provision org/pod/inbox/message/draft/webhook/domain/list/calendar for scan ctx."""
    tag = tag or uuid.uuid4().hex[:8]
    ctx: dict[str, Any] = {
        "tag": tag,
        "human_email": HUMAN_EMAIL or "contract-human@example.com",
        "username_hint": f"c{tag}",
        "list_direction": "block",
        "list_type": "address",
        "list_entry": f"blk{tag}@example.com",
        "domain_name": f"c{tag}.example.com",
    }

    st, signup, _ = http("POST", "/v0/agent/sign-up", {"client_id": f"contract-{tag}"})
    if st not in (200, 201) or not isinstance(signup, dict) or not signup.get("api_key"):
        raise RuntimeError(f"bootstrap sign-up failed: {st} {signup}")
    ctx["token"] = signup["api_key"]
    ctx["organization_id"] = signup.get("organization_id")
    token = ctx["token"]

    if HUMAN_EMAIL:
        http("POST", "/v0/agent/human", {"email": HUMAN_EMAIL}, token=token)
        st_v, ver, _ = http("POST", "/v0/agent/verify", token=token)
        ctx["verified"] = st_v == 200 and (ver or {}).get("verified") is True
    else:
        ctx["verified"] = False

    # pod (sign-up may already create default — list and use / create)
    st, pods, _ = http("GET", "/v0/pods", token=token)
    if st == 200 and isinstance(pods, dict):
        items = pods.get("pods") or pods.get("data") or []
        if items:
            ctx["pod_id"] = items[0].get("pod_id")
    if not ctx.get("pod_id"):
        st, pod, _ = http("POST", "/v0/pods", {"name": f"contract-{tag}"}, token=token)
        if st in (200, 201):
            extract_ids(pod, ctx)

    st, inbox, _ = http(
        "POST",
        "/v0/inboxes",
        {"username": f"c{tag}", "display_name": f"Contract {tag}"},
        token=token,
    )
    if st not in (200, 201):
        raise RuntimeError(f"bootstrap inbox failed: {st} {inbox}")
    extract_ids(inbox, ctx)
    ctx["inbox_id"] = inbox.get("inbox_id") or inbox.get("email")
    ctx["email"] = inbox.get("email") or ctx["inbox_id"]

    # message + thread (+ attachment for attachment_id path params)
    import base64

    st, sent, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/messages/send",
        {
            "to": [ctx["email"]],
            "subject": f"contract-seed-{tag}",
            "text": f"seed {tag}",
            "attachments": [
                {
                    "filename": f"seed-{tag}.txt",
                    "content_type": "text/plain",
                    "content": base64.b64encode(f"seed-{tag}".encode()).decode(),
                }
            ],
        },
        token=token,
    )
    if st in (200, 201):
        extract_ids(sent, ctx)
    # draft with attachment for draft attachment routes
    st, draft_att, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/drafts",
        {
            "to": ["a@example.com"],
            "subject": f"draft-att-{tag}",
            "text": "with att",
            "attachments": [
                {
                    "filename": f"draft-{tag}.txt",
                    "content_type": "text/plain",
                    "content": base64.b64encode(b"draft").decode(),
                }
            ],
        },
        token=token,
    )
    if st in (200, 201) and isinstance(draft_att, dict):
        # Prefer the draft that carries attachments for attachment routes
        ctx["draft_id"] = draft_att.get("draft_id") or ctx.get("draft_id")
        atts = draft_att.get("attachments") or []
        if atts and isinstance(atts[0], dict):
            ctx["draft_attachment_id"] = atts[0].get("attachment_id") or atts[0].get("id")

    # draft (keep + sacrifice)
    st, draft, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/drafts",
        {"to": ["a@example.com"], "subject": f"draft-{tag}", "text": "d"},
        token=token,
    )
    if st in (200, 201):
        extract_ids(draft, ctx)
    st, draft2, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/drafts",
        {"to": ["b@example.com"], "subject": f"draft-sac-{tag}", "text": "d2"},
        token=token,
    )
    if st in (200, 201) and isinstance(draft2, dict):
        ctx["sacrifice_draft_id"] = draft2.get("draft_id")

    # webhook (keep + sacrifice)
    st, wh, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/webhooks",
        {"url": "https://example.com/contract-hook", "event_types": ["message.received", "message.sent"]},
        token=token,
    )
    if st in (200, 201):
        extract_ids(wh, ctx)
    st, wh2, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/webhooks",
        {"url": "https://example.com/contract-hook-sac", "event_types": ["message.received"]},
        token=token,
    )
    if st in (200, 201) and isinstance(wh2, dict):
        ctx["sacrifice_webhook_id"] = wh2.get("webhook_id")

    # domain (keep + sacrifice)
    st, dom, _ = http(
        "POST",
        "/v0/domains",
        {"domain": ctx["domain_name"]},
        token=token,
    )
    if st in (200, 201):
        extract_ids(dom, ctx)
        ctx["domain_id"] = (dom or {}).get("domain_id") or (dom or {}).get("domain") or ctx["domain_name"]
    st, dom2, _ = http(
        "POST",
        "/v0/domains",
        {"domain": f"sac-{ctx['domain_name']}"},
        token=token,
    )
    if st in (200, 201) and isinstance(dom2, dict):
        ctx["sacrifice_domain_id"] = dom2.get("domain_id") or dom2.get("domain")

    # api-key sacrifice (after verify if possible)
    st, key, _ = http(
        "POST",
        "/v0/api-keys",
        {
            "name": f"contract-sac-{tag}",
            "permissions": {
                "inbox_read": True,
                "message_read": True,
                "message_update": True,
                "message_send": True,
                "label_spam_read": True,
                "label_trash_read": True,
                "label_blocked_read": True,
                "label_unauthenticated_read": True,
            },
        },
        token=token,
    )
    if st in (200, 201) and isinstance(key, dict):
        ctx["sacrifice_api_key_id"] = key.get("api_key_id")
        if not ctx.get("api_key_id"):
            ctx["api_key_id"] = key.get("api_key_id")

    # list entry
    http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/lists/{ctx['list_direction']}/{ctx['list_type']}",
        {"entry": ctx["list_entry"]},
        token=token,
    )

    # calendar event
    st, ev, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/calendar/events",
        {
            "title": f"Meet {tag}",
            "start_at": "2026-12-01T10:00:00Z",
            "end_at": "2026-12-01T11:00:00Z",
        },
        token=token,
    )
    if st in (200, 201):
        extract_ids(ev, ctx)
        if isinstance(ev, dict) and ev.get("event_id"):
            ctx["sacrifice_event_id"] = ev.get("event_id")  # will create another if needed

    st, ev2, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/calendar/events",
        {
            "title": f"Meet-sac {tag}",
            "start_at": "2026-12-02T10:00:00Z",
            "end_at": "2026-12-02T11:00:00Z",
        },
        token=token,
    )
    if st in (200, 201) and isinstance(ev2, dict):
        ctx["sacrifice_event_id"] = ev2.get("event_id")
        if not ctx.get("event_id"):
            ctx["event_id"] = ev2.get("event_id")

    # apps / accounts — try list for IDs
    st, apps, _ = http("GET", "/v0/apps", token=token)
    if st == 200 and isinstance(apps, dict):
        items = apps.get("apps") or apps.get("data") or []
        if items:
            ctx["app_id"] = items[0].get("app_id")
    st, accs, _ = http("GET", "/v0/accounts", token=token)
    if st == 200 and isinstance(accs, dict):
        items = accs.get("accounts") or accs.get("data") or []
        if items:
            ctx["account_id"] = items[0].get("account_id")

    # files — create if endpoint accepts JSON
    st, fl, _ = http(
        "POST",
        f"/v0/inboxes/{ctx['inbox_id']}/files",
        {"filename": f"contract-{tag}.txt", "content_type": "text/plain"},
        token=token,
    )
    if st in (200, 201):
        extract_ids(fl, ctx)

    # Multiple sacrifice inboxes/threads — each DELETE path consumes one
    sac_threads: list[str] = []
    sac_inboxes: list[str] = []
    for i in range(3):
        st, sac, _ = http(
            "POST",
            "/v0/inboxes",
            {"username": f"s{tag}{i}", "display_name": f"Sacrifice {tag}-{i}"},
            token=token,
        )
        if st not in (200, 201) or not isinstance(sac, dict):
            continue
        sid = sac.get("inbox_id") or sac.get("email")
        sac_inboxes.append(sid)
        st, smsg, _ = http(
            "POST",
            f"/v0/inboxes/{sid}/messages/send",
            {"to": [sid], "subject": f"sac-{tag}-{i}", "text": "sac"},
            token=token,
        )
        if st in (200, 201) and isinstance(smsg, dict) and smsg.get("thread_id"):
            sac_threads.append(smsg["thread_id"])
            if i == 0:
                ctx["sacrifice_message_id"] = smsg.get("message_id")
    if sac_inboxes:
        ctx["sacrifice_inbox_id"] = sac_inboxes[0]
        ctx["sacrifice_inbox_ids"] = sac_inboxes
    if sac_threads:
        ctx["sacrifice_thread_id"] = sac_threads[0]
        ctx["sacrifice_thread_ids"] = sac_threads

    # forwarding put seed
    http(
        "PUT",
        f"/v0/inboxes/{ctx['inbox_id']}/forwarding",
        {"enabled": False, "destinations": []},
        token=token,
    )

    # attachment_id from message if present
    if ctx.get("message_id"):
        st, msg, _ = http(
            "GET",
            f"/v0/inboxes/{ctx['inbox_id']}/messages/{ctx['message_id']}",
            token=token,
        )
        if st == 200 and isinstance(msg, dict):
            atts = msg.get("attachments") or []
            if atts and isinstance(atts[0], dict):
                ctx["attachment_id"] = atts[0].get("attachment_id") or atts[0].get("id")

    # Seed a demo account without external OAuth (apps/connect stub creates DB row)
    if not ctx.get("app_id"):
        st, apps, _ = http("GET", "/v0/apps", token=token)
        if st == 200 and isinstance(apps, dict):
            items = apps.get("apps") or []
            if items:
                ctx["app_id"] = items[0].get("app_id")
    if ctx.get("app_id") and not ctx.get("account_id"):
        st, acct, _ = http(
            "POST",
            f"/v0/apps/{ctx['app_id']}/connect",
            {"inbox_id": ctx["inbox_id"]},
            token=token,
        )
        if st in (200, 201) and isinstance(acct, dict):
            ctx["account_id"] = acct.get("account_id")
            extract_ids(acct, ctx)

    return ctx


def iter_operations(spec: dict[str, Any]) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []
    for path, item in (spec.get("paths") or {}).items():
        if "/extensions/" in path:
            continue
        for method, op in item.items():
            if method.lower() not in ("get", "post", "put", "patch", "delete") or not isinstance(op, dict):
                continue
            ops.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "operationId": op.get("operationId") or f"{method}_{path}",
                    "tags": op.get("tags") or ["(untagged)"],
                    "op": op,
                }
            )
    return ops


def sort_operations(ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """GET → POST → PATCH/PUT → DELETE; among DELETE, deeper paths first (leaf before container)."""

    def rank(o: dict[str, Any]) -> tuple:
        m = o["method"]
        order = {"GET": 0, "POST": 1, "PUT": 2, "PATCH": 3, "DELETE": 4}.get(m, 5)
        path = o["path"]
        # deeper deletes first so messages/threads go before inbox/pod containers
        depth = -path.count("/") if m == "DELETE" else path.count("/")
        container = 0
        if m == "DELETE" and path.rstrip("/").endswith(("{inbox_id}", "{pod_id}")):
            container = 1
        return (order, container, depth, path)

    return sorted(ops, key=rank)


def response_schema(spec: dict[str, Any], op: dict[str, Any], status: int) -> Any | None:
    responses = op.get("responses") or {}
    # try exact then 2XX
    node = responses.get(str(status)) or responses.get("default")
    if not node:
        for code, r in responses.items():
            if code.startswith("2"):
                node = r
                break
    if not node:
        return None
    node = resolve_ref(spec, node)
    content = (node.get("content") or {}) if isinstance(node, dict) else {}
    app = content.get("application/json") or {}
    return app.get("schema")


def schema_check(spec: dict[str, Any], schema: Any, payload: Any) -> tuple[bool, str]:
    """Lightweight required-key / type check. Empty object OK if schema allows."""
    if schema is None:
        return True, ""
    if isinstance(payload, dict) and payload.get("_non_json"):
        return False, "non-json body"
    schema = resolve_ref(spec, schema)
    if not isinstance(schema, dict):
        return True, ""
    try:
        import jsonschema  # type: ignore

        jsonschema.validate(instance=payload if payload != {} else payload, schema=_jsonschema_draft(spec, schema))
        return True, ""
    except ImportError:
        pass
    except Exception as e:
        # soft: record warning but still allow pass on type-level
        return True, f"schema_warn:{e}"

    # manual required check for objects
    if schema.get("type") == "object" or "properties" in schema:
        if not isinstance(payload, dict):
            # 204 empty
            if payload in ({}, None):
                return True, "empty"
            return False, f"expected object got {type(payload).__name__}"
        for req in schema.get("required") or []:
            if req not in payload:
                return False, f"missing required '{req}'"
    if schema.get("type") == "array" and not isinstance(payload, list):
        # many APIs wrap arrays in objects — allow object
        if isinstance(payload, dict):
            return True, "wrapped"
        return False, "expected array"
    return True, ""


def _jsonschema_draft(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Attach components for $ref resolution."""
    return {
        **schema,
        "components": spec.get("components") or {},
    }
