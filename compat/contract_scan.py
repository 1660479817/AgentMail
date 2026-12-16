#!/usr/bin/env python3
"""AgentMail OpenAPI contract scan (191 ops) against public MAIL_API_BASE.

Scope: upstream agentmail.openapi.json only — no llmworld extensions.
Pass: 2xx + light schema check. Skip: external OAuth. Fail: 5xx/401-with-token/missing route.

Env:
  MAIL_API_BASE   default https://agentmail.llmworld.net
  HUMAN_EMAIL     recommended for verify + restricted keys
  AGENTMAIL_OPENAPI  path to openapi json
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from collections import defaultdict
from typing import Any
from urllib.parse import quote

from contract_lib import (
    BASE,
    SKIP_OPS,
    bootstrap_fixtures,
    build_body,
    fill_path,
    http,
    extract_ids,
    iter_operations,
    load_spec,
    response_schema,
    schema_check,
    sort_operations,
)


def classify(
    method: str,
    path_tmpl: str,
    status: int,
    payload: Any,
    token_sent: bool,
    schema_ok: bool,
    schema_note: str,
) -> tuple[str, str]:
    """Return (result, detail)."""
    if status == 0:
        return "FAIL", f"transport: {payload}"
    if status >= 500:
        return "FAIL", f"status={status} body={_brief(payload)}"
    if token_sent and status == 401:
        return "FAIL", f"unauthorized with bearer: {_brief(payload)}"
    if status == 405:
        return "FAIL", "method not allowed (route mismatch)"
    # unexpected 404 on collection create/list often means missing mount
    if status == 404 and method in ("GET", "POST") and "{" not in path_tmpl:
        return "FAIL", f"route missing? 404 {_brief(payload)}"
    if 200 <= status < 300:
        thin = isinstance(payload, dict) and len(payload) <= 2 and not payload.get("_non_json")
        note = schema_note
        if thin:
            note = (note + "; thin").strip("; ")
        if not schema_ok and (
            schema_note.startswith("missing")
            or schema_note.startswith("expected")
            or schema_note.startswith("non-json")
        ):
            # 2xx but response shape ≠ OpenAPI required fields → contract gap
            return "FAIL", f"status={status} schema: {schema_note}"
        return "PASS", f"status={status}" + (f" ({note})" if note else "")
    # 4xx on valid fixture — still a contract signal; treat as FAIL unless known soft cases
    if status in (400, 403, 409, 422):
        # domain verify / connect style business rejection with valid route = PASS for contract mount
        if any(x in path_tmpl for x in ("/verify", "/connect", "/zone-file", "/setup-link")):
            return "PASS", f"status={status} (expected business reject; route live)"
        return "FAIL", f"status={status} {_brief(payload)}"
    if status == 404:
        # delete already-gone or unknown id — if path had params, may be FAIL (bad fixture)
        return "FAIL", f"status=404 {_brief(payload)}"
    if status == 204:
        return "PASS", "status=204"
    return "FAIL", f"status={status} {_brief(payload)}"


def _brief(payload: Any, n: int = 180) -> str:
    try:
        s = json.dumps(payload, ensure_ascii=False)
    except TypeError:
        s = str(payload)
    return s if len(s) <= n else s[:n] + "…"


def maybe_update_ctx_after(method: str, path_tmpl: str, path: str, status: int, payload: Any, ctx: dict[str, Any]):
    if not (200 <= status < 300):
        return
    extract_ids(payload, ctx)
    # After deletes, clear sacrifice ids
    if method != "DELETE":
        return
    if "draft" in path_tmpl and ctx.get("sacrifice_draft_id") and ctx["sacrifice_draft_id"] in path:
        ctx.pop("sacrifice_draft_id", None)
    if "webhook" in path_tmpl and ctx.get("sacrifice_webhook_id") and str(ctx.get("sacrifice_webhook_id")) in path:
        ctx.pop("sacrifice_webhook_id", None)
    if "api-key" in path_tmpl and ctx.get("sacrifice_api_key_id") and str(ctx.get("sacrifice_api_key_id")) in path:
        ctx.pop("sacrifice_api_key_id", None)
    if "domain" in path_tmpl and ctx.get("sacrifice_domain_id") and str(ctx.get("sacrifice_domain_id")) in path:
        ctx.pop("sacrifice_domain_id", None)


def _pop_sacrifice(ctx: dict[str, Any], list_key: str, single_key: str) -> str | None:
    items = list(ctx.get(list_key) or [])
    if items:
        val = items.pop(0)
        ctx[list_key] = items
        ctx[single_key] = items[0] if items else None
        return val
    return ctx.get(single_key)


def pick_path_ctx(method: str, path_tmpl: str, ctx: dict[str, Any]) -> dict[str, Any]:
    """Prefer sacrifice IDs for DELETE ops so primary fixtures survive."""
    c = dict(ctx)
    if method != "DELETE":
        return c
    if "{draft_id}" in path_tmpl and c.get("sacrifice_draft_id"):
        c["draft_id"] = c["sacrifice_draft_id"]
    if "{webhook_id}" in path_tmpl and c.get("sacrifice_webhook_id"):
        c["webhook_id"] = c["sacrifice_webhook_id"]
    if "{api_key_id}" in path_tmpl and c.get("sacrifice_api_key_id"):
        c["api_key_id"] = c["sacrifice_api_key_id"]
    if "{domain_id}" in path_tmpl and c.get("sacrifice_domain_id"):
        c["domain_id"] = c["sacrifice_domain_id"]
    if "{event_id}" in path_tmpl and c.get("sacrifice_event_id"):
        c["event_id"] = c["sacrifice_event_id"]
    # Only consume a sacrifice inbox when the op deletes the inbox itself
    if path_tmpl in ("/v0/inboxes/{inbox_id}", "/v0/pods/{pod_id}/inboxes/{inbox_id}"):
        sid = _pop_sacrifice(ctx, "sacrifice_inbox_ids", "sacrifice_inbox_id")
        if sid:
            c["inbox_id"] = sid
    # Only consume sacrifice thread when deleting a thread
    if path_tmpl in (
        "/v0/threads/{thread_id}",
        "/v0/inboxes/{inbox_id}/threads/{thread_id}",
        "/v0/pods/{pod_id}/threads/{thread_id}",
    ):
        tid = _pop_sacrifice(ctx, "sacrifice_thread_ids", "sacrifice_thread_id")
        if tid:
            c["thread_id"] = tid
    if "{message_id}" in path_tmpl and path_tmpl.endswith("/messages/{message_id}") and c.get("sacrifice_message_id"):
        c["message_id"] = c["sacrifice_message_id"]
        if c.get("sacrifice_inbox_id"):
            c["inbox_id"] = c["sacrifice_inbox_id"]
    return c


def run() -> int:
    tag = uuid.uuid4().hex[:8]
    print(f"== AgentMail contract scan base={BASE} tag={tag}")
    print(f"   spec ops from agentmail.openapi.json (extensions excluded)")
    print()

    spec = load_spec()
    ops = sort_operations(iter_operations(spec))
    print(f"operations: {len(ops)}")

    print("bootstrap fixtures…")
    try:
        ctx = bootstrap_fixtures(tag)
    except Exception as e:
        print(f"FAIL bootstrap: {e}")
        return 2
    token = ctx["token"]
    print(
        "fixtures:",
        {k: ctx.get(k) for k in ("organization_id", "pod_id", "inbox_id", "email", "message_id", "thread_id", "draft_id", "webhook_id", "domain_id", "event_id", "app_id", "account_id", "file_id", "verified")},
    )
    print()

    results: list[dict[str, Any]] = []
    by_tag: dict[str, dict[str, int]] = defaultdict(lambda: {"PASS": 0, "FAIL": 0, "SKIP": 0})

    for item in ops:
        method = item["method"]
        path_tmpl = item["path"]
        oid = item["operationId"]
        tags = item["tags"]
        op = item["op"]
        primary_tag = tags[0] if tags else "(untagged)"

        skip_reason = SKIP_OPS.get((method, path_tmpl))
        if skip_reason:
            row = {
                "method": method,
                "path": path_tmpl,
                "operationId": oid,
                "tags": tags,
                "result": "SKIP",
                "detail": skip_reason,
            }
            results.append(row)
            by_tag[primary_tag]["SKIP"] += 1
            print(f"SKIP {method:6} {path_tmpl} — {skip_reason}")
            continue

        local_ctx = pick_path_ctx(method, path_tmpl, ctx)
        # DELETE inbox/thread: never destroy primary fixtures; require sacrifice ids
        if method == "DELETE" and path_tmpl.rstrip("/").endswith("{inbox_id}"):
            if not ctx.get("sacrifice_inbox_id"):
                row = {
                    "method": method,
                    "path": path_tmpl,
                    "operationId": oid,
                    "tags": tags,
                    "result": "SKIP",
                    "detail": "no sacrifice_inbox_id for DELETE inbox",
                }
                results.append(row)
                by_tag[primary_tag]["SKIP"] += 1
                print(f"SKIP {method:6} {path_tmpl} — no sacrifice inbox")
                continue
        filled, miss = fill_path(path_tmpl, local_ctx)
        if miss:
            row = {
                "method": method,
                "path": path_tmpl,
                "operationId": oid,
                "tags": tags,
                "result": "SKIP",
                "detail": miss,
            }
            results.append(row)
            by_tag[primary_tag]["SKIP"] += 1
            print(f"SKIP {method:6} {path_tmpl} — {miss}")
            continue

        if filled.startswith("/"):
            enc_path = "/" + "/".join(quote(seg, safe="@.+-_~") for seg in filled.strip("/").split("/"))
        else:
            enc_path = "/".join(quote(seg, safe="@.+-_~") for seg in filled.split("/"))

        body = build_body(spec, op, ctx)
        # Operation-specific body tweaks
        if oid in ("agent_signUp",) or path_tmpl == "/v0/agent/sign-up":
            body = {"client_id": f"scan-extra-{tag}-{oid[:8]}"}
        if path_tmpl == "/v0/agent/human":
            body = {"email": ctx.get("human_email") or HUMAN_EMAIL_FALLBACK()}
        if path_tmpl.endswith("/messages/send") and isinstance(body, dict):
            body.setdefault("to", [ctx["email"]])
            body.setdefault("subject", f"scan-{tag}")
            body.setdefault("text", "contract scan")
        if path_tmpl in ("/v0/inboxes",) and method == "POST" and isinstance(body, dict):
            body = {"username": f"n{tag}{uuid.uuid4().hex[:3]}", "display_name": "scan-inbox"}
            body.pop("domain", None)
        if path_tmpl.endswith("/inboxes") and method == "POST" and "{pod_id}" in path_tmpl and isinstance(body, dict):
            body = {"username": f"p{tag}{uuid.uuid4().hex[:3]}", "display_name": "scan-pod-inbox"}
            body.pop("domain", None)
        if "/lists/" in path_tmpl and method == "POST" and isinstance(body, dict):
            body = {"entry": ctx.get("list_entry") or f"x{tag}@example.com"}
        if method == "PATCH" and "/domains/" in path_tmpl and isinstance(body, dict):
            body["domain"] = ctx.get("domain_name") or body.get("domain") or "example.com"
        if method == "PATCH" and path_tmpl.endswith("/messages/{message_id}") and isinstance(body, dict):
            body = {"add_labels": ["scan"], "remove_labels": []}
        if method in ("PUT", "PATCH") and path_tmpl.endswith("/forwarding") and isinstance(body, dict):
            body = {"enabled": False, "destinations": []}
        if path_tmpl == "/v0/domains" and method == "POST" and isinstance(body, dict):
            body = {"domain": f"scan-{tag}-{uuid.uuid4().hex[:4]}.example.com"}
        if path_tmpl.endswith("/domains") and "{pod_id}" in path_tmpl and method == "POST" and isinstance(body, dict):
            body = {"domain": f"pscan-{tag}-{uuid.uuid4().hex[:4]}.example.com"}

        # auth: only sign-up is public among AgentMail ops
        use_token = None if path_tmpl == "/v0/agent/sign-up" else token
        t0 = time.time()
        status, payload, _hdrs = http(method, enc_path, body=body if method in ("POST", "PUT", "PATCH") else None, token=use_token)
        elapsed_ms = int((time.time() - t0) * 1000)

        sch = response_schema(spec, op, status) if 200 <= status < 300 else None
        schema_ok, schema_note = (True, "")
        if 200 <= status < 300 and status != 204:
            schema_ok, schema_note = schema_check(spec, sch, payload)

        result, detail = classify(method, path_tmpl, status, payload, bool(use_token), schema_ok, schema_note)
        maybe_update_ctx_after(method, path_tmpl, enc_path, status, payload, ctx)

        row = {
            "method": method,
            "path": path_tmpl,
            "filled": enc_path,
            "operationId": oid,
            "tags": tags,
            "result": result,
            "detail": detail,
            "status": status,
            "elapsed_ms": elapsed_ms,
            "thin": "thin" in detail,
        }
        results.append(row)
        by_tag[primary_tag][result] += 1
        print(f"{result:4} {method:6} {path_tmpl} — {detail}")

    # summary
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for r in results:
        counts[r["result"]] = counts.get(r["result"], 0) + 1
    fail_schema = [r for r in results if r["result"] == "FAIL" and "schema:" in str(r.get("detail", ""))]
    fail_http = [r for r in results if r["result"] == "FAIL" and r not in fail_schema]

    print()
    print("=== SUMMARY BY TAG ===")
    for tag_name in sorted(by_tag.keys()):
        c = by_tag[tag_name]
        print(f"  {tag_name}: PASS={c['PASS']} FAIL={c['FAIL']} SKIP={c['SKIP']}")

    print()
    print("=== TOTAL ===")
    print(
        f"PASS={counts['PASS']} FAIL={counts['FAIL']} "
        f"(schema_shape={len(fail_schema)} http={len(fail_http)}) "
        f"SKIP={counts['SKIP']} / {len(results)}"
    )

    if fail_http:
        print()
        print("=== FAIL HTTP (status/auth/route) ===")
        for r in fail_http:
            print(f"  {r['method']} {r['path']}: {r['detail']}")
    if fail_schema:
        print()
        print("=== FAIL SCHEMA (2xx but missing OpenAPI required fields) ===")
        for r in fail_schema:
            print(f"  {r['method']} {r['path']}: {r['detail']}")

    report = {
        "base": BASE,
        "tag": tag,
        "counts": counts,
        "by_tag": dict(by_tag),
        "fixtures": {k: ctx.get(k) for k in ("organization_id", "pod_id", "inbox_id", "email", "verified")},
        "results": results,
    }
    out = f"/tmp/agentmail_contract_report_{tag}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print()
    print(f"report: {out}")

    return 1 if counts["FAIL"] else 0


def HUMAN_EMAIL_FALLBACK() -> str:
    return os.environ.get("HUMAN_EMAIL", "contract-human@example.com")


if __name__ == "__main__":
    # allow running as script from compat/ or repo root
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(run())
