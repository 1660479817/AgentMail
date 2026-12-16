from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import socket
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from db import Store
from timeutil import utc_now

log = logging.getLogger("mail-api.events")

_BLOCKED_HEADER_KEYS = frozenset(
    k.lower() for k in ("host", "content-length", "x-agentmail-signature", "transfer-encoding")
)


def _url_allowed(url: str) -> bool:
    """Reject non-HTTPS and obvious SSRF targets (localhost / private / link-local)."""
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "metadata.google.internal"):
        return False
    if host.endswith(".localhost") or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            return False
        return True
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except Exception:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            return False
    return True


def enqueue_and_deliver(
    store: Store,
    *,
    user_id: str,
    event_type: str,
    payload: dict[str, Any],
    inbox_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
) -> None:
    store.bump_metric(event_type, user_id=user_id, workspace_id=workspace_id, inbox_id=inbox_id)
    to_post: list[tuple[str, str, dict[str, Any], dict]] = []
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM webhooks WHERE user_id=? AND enabled=1",
            (user_id,),
        ).fetchall()
        now = utc_now()
        for row in rows:
            if row["inbox_id"] and inbox_id and row["inbox_id"].lower() != inbox_id.lower():
                continue
            if row["workspace_id"] and workspace_id and row["workspace_id"] != workspace_id:
                continue
            types = json.loads(row["event_types_json"] or "null")
            # null/omitted → all events; explicit [] → match nothing (reject at create)
            if isinstance(types, list):
                if not types:
                    continue
                if (
                    event_type not in types
                    and event_type.split(".")[0] not in types
                    and not any(event_type.startswith(t.rstrip("*")) for t in types if isinstance(t, str))
                ):
                    continue
            body = {
                "type": event_type,
                "event_type": event_type,
                "created_at": now,
                "event": payload,
            }
            c.execute(
                "INSERT INTO webhook_events(webhook_id,event_type,payload_json,created_at,delivered)"
                " VALUES(?,?,?,?,0)",
                (row["webhook_id"], event_type, json.dumps(body), now),
            )
            if row["is_polling"]:
                continue
            to_post.append(
                (
                    row["url"],
                    row["secret"],
                    body,
                    json.loads(row["headers_json"] or "{}"),
                )
            )
    # Deliver outside the DB lock so slow HTTPS cannot stall the API.
    for url, secret, body, headers in to_post:
        _post(url, secret, body, headers)


def _post(url: str, secret: str, body: dict, headers: dict) -> None:
    if not _url_allowed(url):
        log.warning("webhook url rejected (ssrf/scheme): %s", url[:120])
        return
    raw = json.dumps(body, separators=(",", ":")).encode()
    sig = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    h = {"Content-Type": "application/json", "X-AgentMail-Signature": sig}
    for k, v in (headers or {}).items():
        if str(k).lower() in _BLOCKED_HEADER_KEYS:
            continue
        h[str(k)] = str(v)
    try:
        httpx.post(url, content=raw, headers=h, timeout=5.0)
    except Exception:
        pass
