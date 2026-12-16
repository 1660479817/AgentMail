"""Inbox delete side effects: purge mail data, keys, claims, and attachment files."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from config import ATTACH_DIR
from db import Store

log = logging.getLogger("inbox_lifecycle")


def purge_inbox_data(store: Store, inbox_id: str) -> dict[str, Any]:
    """Hard-delete all rows and files tied to an inbox after it is retired.

    Callers must already remove the ``inboxes`` / ``user_links`` / ``pending_deletes``
    rows (or do so in the same connection before/after). This focuses on message
    content, keys, and on-disk attachments so delete means delete.
    """
    inbox_id = (inbox_id or "").strip()
    if not inbox_id:
        return {"messages": 0, "threads": 0, "drafts": 0, "api_keys": 0}

    counts = {
        "messages": 0,
        "threads": 0,
        "drafts": 0,
        "api_keys": 0,
        "quota_state": 0,
        "claims": 0,
        "webhooks": 0,
        "crypto_keys": 0,
    }
    with store.conn() as c:
        counts["messages"] = c.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()["n"]
        counts["threads"] = c.execute(
            "SELECT COUNT(*) AS n FROM threads WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()["n"]
        counts["drafts"] = c.execute(
            "SELECT COUNT(*) AS n FROM drafts WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()["n"]
        counts["api_keys"] = c.execute(
            "SELECT COUNT(*) AS n FROM api_keys WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()["n"]
        counts["quota_state"] = c.execute(
            "SELECT COUNT(*) AS n FROM quota_state WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()["n"]
        counts["claims"] = c.execute(
            "SELECT COUNT(*) AS n FROM credential_claims WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()["n"]
        if _table_exists(c, "webhooks"):
            counts["webhooks"] = c.execute(
                "SELECT COUNT(*) AS n FROM webhooks WHERE inbox_id=? COLLATE NOCASE",
                (inbox_id,),
            ).fetchone()["n"]
            c.execute(
                "DELETE FROM webhooks WHERE inbox_id=? COLLATE NOCASE", (inbox_id,)
            )
        if _table_exists(c, "crypto_keys"):
            counts["crypto_keys"] = c.execute(
                "SELECT COUNT(*) AS n FROM crypto_keys WHERE inbox_id=? COLLATE NOCASE",
                (inbox_id,),
            ).fetchone()["n"]
            c.execute(
                "DELETE FROM crypto_keys WHERE inbox_id=? COLLATE NOCASE", (inbox_id,)
            )
        if _table_exists(c, "list_entries"):
            c.execute(
                "DELETE FROM list_entries WHERE inbox_id=? COLLATE NOCASE", (inbox_id,)
            )

        c.execute("DELETE FROM messages WHERE inbox_id=? COLLATE NOCASE", (inbox_id,))
        c.execute("DELETE FROM threads WHERE inbox_id=? COLLATE NOCASE", (inbox_id,))
        c.execute("DELETE FROM drafts WHERE inbox_id=? COLLATE NOCASE", (inbox_id,))
        c.execute("DELETE FROM quota_state WHERE inbox_id=? COLLATE NOCASE", (inbox_id,))
        c.execute("DELETE FROM api_keys WHERE inbox_id=? COLLATE NOCASE", (inbox_id,))
        c.execute(
            "DELETE FROM credential_claims WHERE inbox_id=? COLLATE NOCASE", (inbox_id,)
        )

    attach_root = Path(ATTACH_DIR) / inbox_id
    if attach_root.exists():
        try:
            shutil.rmtree(attach_root, ignore_errors=True)
        except Exception as e:
            log.warning("attachment cleanup failed for %s: %s", inbox_id, e)

    return counts


def _table_exists(c: Any, name: str) -> bool:
    row = c.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return bool(row)


def delete_empty_org(store: Store, org_id: str) -> bool:
    """Remove an org that has no inboxes (orphan after failed provision)."""
    org_id = (org_id or "").strip()
    if not org_id:
        return False
    with store.conn() as c:
        n = c.execute(
            "SELECT COUNT(*) AS n FROM inboxes WHERE user_id=?", (org_id,)
        ).fetchone()["n"]
        if int(n or 0) > 0:
            return False
        c.execute("DELETE FROM user_links WHERE user_id=?", (org_id,))
        c.execute("DELETE FROM workspaces WHERE user_id=?", (org_id,))
        c.execute("DELETE FROM user_settings WHERE user_id=?", (org_id,))
        c.execute("DELETE FROM api_keys WHERE user_id=?", (org_id,))
        c.execute("DELETE FROM users WHERE user_id=?", (org_id,))
    return True
