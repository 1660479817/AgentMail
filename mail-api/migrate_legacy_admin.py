"""One-shot: import useful rows from legacy admin.db into mail_api.db.

Migrates: admin_tokens → api_keys, mailboxes → inboxes, retired_addresses,
send/known recipient quota.
Does NOT import invites (invite onboarding removed).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from config import DEFAULT_ORG_ID, MAIL_DOMAIN
from db import Store
from timeutil import new_id, utc_now


def _tables(src: sqlite3.Connection) -> set[str]:
    return {
        r[0]
        for r in src.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }


def migrate(admin_db: Path, store: Store) -> dict:
    if not admin_db.exists():
        return {"ok": False, "error": "admin.db missing"}
    store.ensure_bootstrap(DEFAULT_ORG_ID, MAIL_DOMAIN)
    workspace_id = store.default_pod_id(DEFAULT_ORG_ID)
    now = utc_now()
    src = sqlite3.connect(str(admin_db))
    src.row_factory = sqlite3.Row
    tables = _tables(src)
    stats = {
        "imported_keys": 0,
        "imported_inboxes": 0,
        "imported_retired": 0,
        "imported_quota_day": 0,
        "imported_quota_recipients": 0,
    }

    with src:
        if "admin_tokens" in tables:
            tokens = src.execute(
                "SELECT id,name,token_hash,scopes,enabled,created_at FROM admin_tokens WHERE enabled=1"
            ).fetchall()
            for t in tokens:
                with store.conn() as c:
                    exists = c.execute(
                        "SELECT 1 FROM api_keys WHERE token_hash=?", (t["token_hash"],)
                    ).fetchone()
                    if exists:
                        continue
                    prefix = (t["name"] or "key")[:10]
                    name = t["name"] or ""
                    inbox_id = None
                    key_pod = None
                    if name.startswith("mailbox:"):
                        inbox_id = name.split(":", 1)[1]
                        key_pod = workspace_id
                    c.execute(
                        "INSERT INTO api_keys(api_key_id,user_id,workspace_id,inbox_id,name,prefix,"
                        "token_hash,permissions_json,enabled,created_at) VALUES(?,?,?,?,?,?,?,?,1,?)",
                        (
                            t["id"] or new_id("key"),
                            DEFAULT_ORG_ID,
                            key_pod,
                            inbox_id,
                            name,
                            prefix,
                            t["token_hash"],
                            None,
                            t["created_at"] or now,
                        ),
                    )
                    stats["imported_keys"] += 1

        if "mailboxes" in tables:
            boxes = src.execute(
                "SELECT address,status,created_at,updated_at,primary_email FROM mailboxes "
                "WHERE status IN ('active','disabled')"
            ).fetchall()
            for b in boxes:
                with store.conn() as c:
                    if c.execute(
                        "SELECT 1 FROM inboxes WHERE email=? COLLATE NOCASE",
                        (b["address"],),
                    ).fetchone():
                        continue
                    status = "deactivated" if b["status"] == "disabled" else "active"
                    meta = {
                        "primary_email": b["primary_email"],
                        "migrated_from": "admin.db",
                    }
                    c.execute(
                        "INSERT INTO inboxes(inbox_id,user_id,workspace_id,email,display_name,status,"
                        "metadata_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            b["address"],
                            DEFAULT_ORG_ID,
                            workspace_id,
                            b["address"],
                            b["address"].split("@")[0],
                            status,
                            json.dumps(meta),
                            b["created_at"] or now,
                            b["updated_at"] or now,
                        ),
                    )
                    stats["imported_inboxes"] += 1

        if "retired_addresses" in tables:
            for r in src.execute(
                "SELECT address, retired_at, reason FROM retired_addresses"
            ).fetchall():
                with store.conn() as c:
                    cur = c.execute(
                        "INSERT OR IGNORE INTO retired_addresses(address,retired_at,reason) VALUES(?,?,?)",
                        (r["address"], r["retired_at"] or now, r["reason"]),
                    )
                    if cur.rowcount:
                        stats["imported_retired"] += 1

        if "send_counters" in tables:
            for r in src.execute(
                "SELECT address, day, sent FROM send_counters"
            ).fetchall():
                with store.conn() as c:
                    c.execute(
                        "INSERT INTO quota_state(inbox_id,kind,key,sent,new_recipients)"
                        " VALUES(?,?,?,?,0)"
                        " ON CONFLICT(inbox_id,kind,key) DO UPDATE SET"
                        " sent=max(sent, excluded.sent)",
                        (r["address"], "day", r["day"], int(r["sent"] or 0)),
                    )
                    stats["imported_quota_day"] += 1

        if "new_recipient_counters" in tables:
            for r in src.execute(
                "SELECT mailbox, day, count FROM new_recipient_counters"
            ).fetchall():
                with store.conn() as c:
                    c.execute(
                        "INSERT INTO quota_state(inbox_id,kind,key,sent,new_recipients)"
                        " VALUES(?,?,?,0,?)"
                        " ON CONFLICT(inbox_id,kind,key) DO UPDATE SET"
                        " new_recipients=max(new_recipients, excluded.new_recipients)",
                        (r["mailbox"], "day", r["day"], int(r["count"] or 0)),
                    )

        if "known_recipients" in tables:
            for r in src.execute(
                "SELECT mailbox, recipient, first_seen_day FROM known_recipients"
            ).fetchall():
                with store.conn() as c:
                    c.execute(
                        "INSERT OR IGNORE INTO quota_state"
                        "(inbox_id,kind,key,sent,new_recipients,first_seen_day)"
                        " VALUES(?,?,?,0,0,?)",
                        (r["mailbox"], "recipient", r["recipient"], r["first_seen_day"]),
                    )
                    stats["imported_quota_recipients"] += 1

    src.close()
    return {"ok": True, **stats}


if __name__ == "__main__":
    import os

    from config import DB_PATH

    admin_db = Path(os.environ.get("LEGACY_ADMIN_DB", "/opt/mail-admin-api/admin.db"))
    print(migrate(admin_db, Store(DB_PATH)))
