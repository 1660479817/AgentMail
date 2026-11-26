from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Optional

import httpx

from db import Store
from timeutil import utc_now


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
            _post(row["url"], row["secret"], body, json.loads(row["headers_json"] or "{}"))


def _post(url: str, secret: str, body: dict, headers: dict) -> None:
    raw = json.dumps(body, separators=(",", ":")).encode()
    sig = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    h = {"Content-Type": "application/json", "X-AgentMail-Signature": sig}
    h.update({str(k): str(v) for k, v in (headers or {}).items()})
    try:
        httpx.post(url, content=raw, headers=h, timeout=5.0)
    except Exception:
        pass
