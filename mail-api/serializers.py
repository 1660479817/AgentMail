from __future__ import annotations

import base64
import json
from typing import Any, Optional, Union

from db import Store
from services.at_rest import body_crypto_label, unseal_draft_row, unseal_row


def _lj(row, key, default=None):
    raw = row[key] if key in row.keys() else None
    if raw is None:
        return default
    if isinstance(raw, (dict, list)):
        return raw
    return json.loads(raw)


def inbox_out(row) -> dict[str, Any]:
    # Wire: AgentMail pod_id (= DB workspace_id)
    keys = row.keys() if hasattr(row, "keys") else []
    out = {
        "pod_id": row["workspace_id"],
        "inbox_id": row["inbox_id"],
        "email": row["email"] if "email" in keys else row["inbox_id"],
        "display_name": row["display_name"],
        "client_id": row["client_id"],
        "status": row["status"] or "active",
        "deactivate_at": row["deactivate_at"],
        "signature": _lj(row, "signature_json"),
        "metadata": _lj(row, "metadata_json") or {},
        "updated_at": row["updated_at"],
        "created_at": row["created_at"],
    }
    if "daily_send_limit" in keys:
        out["daily_send_limit"] = row["daily_send_limit"]
    if "storage_quota_bytes" in keys:
        out["storage_quota_bytes"] = row["storage_quota_bytes"]
    return out


def message_out(row, *, include_body: bool = True) -> dict[str, Any]:
    row = unseal_row(row)
    out = {
        "inbox_id": row["inbox_id"],
        "thread_id": row["thread_id"],
        "message_id": row["message_id"],
        "labels": _lj(row, "labels_json", []),
        "timestamp": row["timestamp"],
        "from": row["from_addr"],
        "reply_to": _lj(row, "reply_to_json"),
        "to": _lj(row, "to_json", []),
        "cc": _lj(row, "cc_json"),
        "bcc": _lj(row, "bcc_json"),
        "subject": row["subject"],
        "preview": row["preview"],
        "attachments": _lj(row, "attachments_json", []),
        "in_reply_to": row["in_reply_to"],
        "references": _lj(row, "references_json"),
        "headers": _lj(row, "headers_json"),
        "authentication_results": _lj(row, "authentication_results_json"),
        "agent_armor": _lj(row, "agent_armor_json"),
        "track_opens": bool(row["track_opens"]),
        "opened_at": row["opened_at"],
        "size": row["size"] or 0,
        "delivery_status": (
            row["delivery_status"]
            if "delivery_status" in row.keys() and row["delivery_status"]
            else None
        ),
        "updated_at": row["updated_at"],
        "created_at": row["created_at"],
    }
    out["body_crypto"] = body_crypto_label(row.get("text"), row.get("html"))
    if include_body:
        out["text"] = row["text"]
        out["html"] = row["html"]
        out["extracted_text"] = row["extracted_text"]
        out["extracted_html"] = row["extracted_html"]
    return out


def thread_out(row, messages: Optional[list] = None) -> dict[str, Any]:
    msgs = messages or []
    return {
        "inbox_id": row["inbox_id"],
        "thread_id": row["thread_id"],
        "labels": _lj(row, "labels_json", []),
        "timestamp": row["timestamp"],
        "received_timestamp": row["received_timestamp"],
        "sent_timestamp": row["sent_timestamp"],
        "senders": _lj(row, "senders_json", []),
        "recipients": _lj(row, "recipients_json", []),
        "subject": row["subject"],
        "preview": row["preview"],
        "attachments": [],
        "last_message_id": row["last_message_id"],
        "message_count": row["message_count"] or 0,
        "size": row["size"] or 0,
        "updated_at": row["updated_at"],
        "created_at": row["created_at"],
        "count": len(msgs),
        "messages": msgs,
    }


def draft_out(row) -> dict[str, Any]:
    row = unseal_draft_row(row)
    return {
        "inbox_id": row["inbox_id"],
        "draft_id": row["draft_id"],
        "client_id": row["client_id"],
        "labels": _lj(row, "labels_json", []),
        "reply_to": _lj(row, "reply_to_json"),
        "to": _lj(row, "to_json"),
        "cc": _lj(row, "cc_json"),
        "bcc": _lj(row, "bcc_json"),
        "subject": row["subject"],
        "preview": row["preview"],
        "text": row["text"],
        "html": row["html"],
        "attachments": _lj(row, "attachments_json", []),
        "in_reply_to": row["in_reply_to"],
        "forward_of": row["forward_of"],
        "references": _lj(row, "references_json"),
        "send_status": row["send_status"],
        "send_at": row["send_at"],
        "updated_at": row["updated_at"],
        "created_at": row["created_at"],
    }


def webhook_out(row, *, include_token: bool = False, include_secret: bool = False) -> dict[str, Any]:
    out = {
        "webhook_id": row["webhook_id"],
        "url": row["url"],
        "event_types": _lj(row, "event_types_json"),
        "pod_ids": _lj(row, "workspace_ids_json"),
        "inbox_ids": _lj(row, "inbox_ids_json"),
        "pod_id": row["workspace_id"],
        "inbox_id": row["inbox_id"],
        "enabled": bool(row["enabled"]),
        "updated_at": row["updated_at"],
        "created_at": row["created_at"],
        "client_id": row["client_id"],
    }
    # Secret only on create (include_secret=True). List/GET omit it.
    if include_secret:
        out["secret"] = row["secret"]
    # AgentMail polling webhooks expose a long-poll token (we reuse secret).
    if include_token or (row["is_polling"] if "is_polling" in row.keys() else False):
        out["token"] = row["secret"]
    return out


def page_envelope(items_key: str, items: list, *, limit: int = 100, offset: int = 0) -> dict[str, Any]:
    """AgentMail list shape: count + limit + next_page_token + items."""
    total = len(items)
    page = items[offset : offset + limit]
    return {
        "count": total,
        "limit": limit,
        "next_page_token": encode_page_token(offset, total, limit),
        items_key: page,
    }


def as_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    return list(v)


# page_token: cursor (preferred) or legacy pure-int offset.
PageCursor = dict[str, str]  # {"t": timestamp, "i": id}
PageToken = Union[int, PageCursor]


def decode_page_token(token: Optional[str]) -> PageToken:
    """Decode page_token → legacy int offset, or cursor dict {t, i}."""
    if not token:
        return 0
    # Legacy: pure integer offset.
    if token.isdigit():
        return max(0, int(token))
    try:
        pad = "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode(token + pad)
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict) and data.get("t") is not None and data.get("i") is not None:
            return {"t": str(data["t"]), "i": str(data["i"])}
        if isinstance(data, dict) and "o" in data:
            return max(0, int(data["o"]))
    except Exception:
        pass
    try:
        return max(0, int(token))
    except ValueError:
        return 0


def encode_page_token(offset: int, total: int, limit: int) -> Optional[str]:
    """Legacy offset next-token (inboxes / drafts / ops lists)."""
    nxt = offset + limit
    if nxt >= total:
        return None
    return str(nxt)


def encode_cursor_token(timestamp: str, item_id: str) -> str:
    """Opaque cursor for (timestamp DESC, id DESC) lists."""
    raw = json.dumps({"t": timestamp, "i": item_id}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def slice_by_page_token(
    rows: list,
    *,
    limit: int,
    page_token: Optional[str],
    ts_key: str = "timestamp",
    id_key: str = "message_id",
) -> tuple[list, Optional[str], int]:
    """
    Apply cursor or legacy offset to a pre-sorted DESC list
    (ORDER BY ts DESC, id DESC). Returns (page, next_page_token, total_count).
    """
    limit = max(1, min(int(limit or 50), 100))
    total = len(rows)
    tok = decode_page_token(page_token)
    def _row_ts(r) -> str:
        v = r[ts_key] if ts_key in r.keys() else None
        if v:
            return str(v)
        for alt in ("updated_at", "created_at"):
            if alt in r.keys() and r[alt]:
                return str(r[alt])
        return ""

    def _row_id(r) -> str:
        return str(r[id_key] or "") if id_key in r.keys() else ""

    if isinstance(tok, dict):
        ts, iid = tok["t"], tok["i"]
        start = total
        for i, r in enumerate(rows):
            rts, rid = _row_ts(r), _row_id(r)
            if (rts, rid) < (ts, iid):
                start = i
                break
            if (rts, rid) == (ts, iid):
                start = i + 1
                break
    else:
        start = min(tok, total)
    end = start + limit
    page = rows[start:end]
    nxt = None
    if end < total and page:
        last = page[-1]
        nxt = encode_cursor_token(_row_ts(last), _row_id(last))
    return page, nxt, total


# Re-export policy constants (single source: services.mail_policy)
from services.mail_policy import RESERVED_LOCAL_PARTS  # noqa: E402

def get_inbox(store: Store, inbox_id: str):
    with store.conn() as c:
        return c.execute(
            "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE OR email=? COLLATE NOCASE",
            (inbox_id, inbox_id),
        ).fetchone()
