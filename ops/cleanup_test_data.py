#!/usr/bin/env python3
"""One-shot: keep DEFAULT_ORG_ID only; purge contract/e2e junk from projection DB (+ Mailu)."""

from __future__ import annotations

from urllib.parse import quote

import httpx

from config import DB_PATH, DEFAULT_ORG_ID, ENV
from db import Store

KEEP_USER = DEFAULT_ORG_ID


def main() -> None:
    s = Store(DB_PATH)
    with s.conn() as c:
        keep_emails = [
            r["email"]
            for r in c.execute(
                "SELECT email FROM inboxes WHERE user_id=?", (KEEP_USER,)
            )
        ]
        drop_emails = [
            r["email"]
            for r in c.execute(
                "SELECT email FROM inboxes WHERE user_id!=?", (KEEP_USER,)
            )
        ]
        drop_users = [
            r["user_id"]
            for r in c.execute(
                "SELECT user_id FROM users WHERE user_id!=?",
                (KEEP_USER,),
            )
        ]
        drop_inbox_ids = [
            r["inbox_id"]
            for r in c.execute(
                "SELECT inbox_id FROM inboxes WHERE user_id!=?", (KEEP_USER,)
            )
        ]
        print("KEEP_USER", KEEP_USER)
        print("keep_emails", keep_emails)
        print("drop_users", len(drop_users), "drop_emails", len(drop_emails))

    base = (ENV.get("MAILU_API_BASE") or "").strip()
    token = (ENV.get("MAILU_API_TOKEN") or "").strip()
    host = (ENV.get("MAILU_API_HOST") or "agentmail.llmworld.net").strip()
    mailu_ok = mailu_fail = 0
    if base and token and drop_emails:
        with httpx.Client(
            base_url=base.rstrip("/"),
            headers={"Authorization": f"Bearer {token}", "Host": host},
            verify=False,
            timeout=30.0,
        ) as client:
            for email in drop_emails:
                path = "/user/" + quote(email, safe="@")
                r = client.delete(path)
                if r.status_code in (200, 204, 404):
                    mailu_ok += 1
                else:
                    mailu_fail += 1
                    print("mailu delete fail", email, r.status_code, r.text[:120])
    print("mailu deleted/ok", mailu_ok, "fail", mailu_fail)

    with s.conn() as c:
        def del_inbox_table(table: str) -> None:
            cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
            if "inbox_id" not in cols:
                return
            if drop_inbox_ids:
                qmarks = ",".join("?" * len(drop_inbox_ids))
                c.execute(
                    f"DELETE FROM {table} WHERE inbox_id COLLATE NOCASE IN ({qmarks})",
                    drop_inbox_ids,
                )

        for table in (
            "messages",
            "threads",
            "drafts",
            "quota_state",
            "list_entries",
            "webhooks",
        ):
            try:
                del_inbox_table(table)
            except Exception as e:
                print("skip inbox", table, e)

        for table in (
            "api_keys",
            "workspaces",
            "webhooks",
            "list_entries",
            "user_links",
        ):
            cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
            if "user_id" in cols:
                c.execute(f"DELETE FROM {table} WHERE user_id!=?", (KEEP_USER,))

        try:
            cols = [r[1] for r in c.execute("PRAGMA table_info(webhook_events)")]
            if "webhook_id" in cols:
                c.execute(
                    "DELETE FROM webhook_events WHERE webhook_id NOT IN (SELECT webhook_id FROM webhooks)"
                )
        except Exception as e:
            print("webhook_events", e)

        c.execute("DELETE FROM inboxes WHERE user_id!=?", (KEEP_USER,))
        c.execute("DELETE FROM user_settings WHERE user_id!=?", (KEEP_USER,))
        c.execute("DELETE FROM users WHERE user_id!=?", (KEEP_USER,))

        keep_ids = [
            r["inbox_id"]
            for r in c.execute(
                "SELECT inbox_id FROM inboxes WHERE user_id=?", (KEEP_USER,)
            )
        ]
        if keep_ids:
            qmarks = ",".join("?" * len(keep_ids))
            c.execute(
                f"DELETE FROM messages WHERE inbox_id COLLATE NOCASE NOT IN ({qmarks})",
                keep_ids,
            )
            c.execute(
                f"DELETE FROM threads WHERE inbox_id COLLATE NOCASE NOT IN ({qmarks})",
                keep_ids,
            )
        else:
            c.execute("DELETE FROM messages")
            c.execute("DELETE FROM threads")

    print("cleanup done")


if __name__ == "__main__":
    main()
