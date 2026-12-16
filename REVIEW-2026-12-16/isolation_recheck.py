#!/usr/bin/env python3
"""Isolation recheck for REVIEW-2026-12-16 §6 (no production traffic).

Runs against an in-process FastAPI app + temporary SQLite DB.
Mocks Mailu provision and SMTP submit so sends never leave the machine.

Usage (from mail-api/ with venv):
  cd mail-api && ../.venv/bin/python ../REVIEW-2026-12-16/isolation_recheck.py
  # or:
  .venv/bin/python ../REVIEW-2026-12-16/isolation_recheck.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

# mail-api on sys.path
ROOT = Path(__file__).resolve().parents[1]
MAIL_API = ROOT / "mail-api"
sys.path.insert(0, str(MAIL_API))
os.chdir(MAIL_API)

# Force isolated paths before importing app modules that read config at import time.
TMP = Path(tempfile.mkdtemp(prefix="agentmail-iso-"))
DB_PATH = TMP / "iso.db"
ATTACH = TMP / "attachments"
ATTACH.mkdir(parents=True, exist_ok=True)
os.environ["MAIL_API_DIR"] = str(TMP)
os.environ["MAIL_API_DB"] = str(DB_PATH)
os.environ["AT_REST_ENCRYPTION"] = "0"
os.environ["INBOUND_SYNC_ENABLED"] = "0"
os.environ["RETENTION_CLEANUP_ENABLED"] = "0"
os.environ["INTERNAL_AUTH_SECRET"] = "iso-test-secret"

# Reload config-backed paths if already imported (fresh process is expected).
import config as config_mod  # noqa: E402

config_mod.DB_PATH = DB_PATH
config_mod.ATTACH_DIR = ATTACH
config_mod.MAIL_API_DIR = TMP

from auth import hash_token, mint_token  # noqa: E402
from db import Store  # noqa: E402
from timeutil import new_id, utc_now  # noqa: E402


def seed_org(store: Store, *, plan: str, email: str, inbox_local: str) -> tuple[str, str, str]:
    """Create verified org + inbox + unrestricted API key. Returns (org_id, inbox_id, raw_key)."""
    from services.plans import plan_limits

    org_id = new_id("org")
    now = utc_now()
    lim = plan_limits(plan)
    inbox_id = f"{inbox_local}@llmworld.net"
    with store.conn() as c:
        c.execute(
            "INSERT INTO users(user_id,email,nickname,display_name,verified,points,plan,status,"
            "created_at,updated_at) VALUES(?,?,?,?,1,0,?,?,?,?)",
            (org_id, email, email, email, plan, "active", now, now),
        )
    store.apply_plan(org_id, plan)
    wid = new_id("ws")
    # Per-inbox: vip → 0/0 unlimited; default → finite share
    if plan == "vip":
        send, storage = 0, 0
    else:
        send, storage = 50, 512 * 1024 * 1024
    with store.conn() as c:
        c.execute(
            "INSERT INTO workspaces(workspace_id,user_id,name,created_at,updated_at) VALUES(?,?,?,?,?)",
            (wid, org_id, "default", now, now),
        )
        c.execute(
            "INSERT INTO inboxes(inbox_id,user_id,workspace_id,email,display_name,client_id,status,"
            "deactivate_at,signature_json,metadata_json,daily_send_limit,storage_quota_bytes,"
            "created_at,updated_at) VALUES(?,?,?,?,?,NULL,'active',NULL,NULL,'{}',?,?,?,?)",
            (inbox_id, org_id, wid, inbox_id, inbox_local, send, storage, now, now),
        )
    store.set_inbox_secret(inbox_id, "iso-smtp-pass")
    raw, th, prefix = mint_token()
    store.create_api_key(
        organization_id=org_id,
        name="iso-root",
        token_hash=th,
        prefix=prefix,
        permissions=None,
    )
    return org_id, inbox_id, raw


def insert_message(store: Store, inbox_id: str, *, subject: str, size: int = 100) -> str:
    mid = new_id("msg")
    tid = new_id("thd")
    now = utc_now()
    with store.conn() as c:
        c.execute(
            "INSERT INTO threads(thread_id,inbox_id,labels_json,subject,preview,senders_json,"
            "recipients_json,last_message_id,message_count,size,timestamp,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                tid,
                inbox_id,
                "[]",
                subject,
                subject,
                json.dumps(["seed@example.com"]),
                json.dumps([inbox_id]),
                mid,
                1,
                size,
                now,
                now,
                now,
            ),
        )
        c.execute(
            "INSERT INTO messages(message_id,inbox_id,thread_id,labels_json,timestamp,from_addr,"
            "to_json,subject,preview,text,html,size,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                mid,
                inbox_id,
                tid,
                json.dumps(["unread"]),
                now,
                "seed@example.com",
                json.dumps([inbox_id]),
                subject,
                subject,
                f"body for {subject}",
                None,
                size,
                now,
                now,
            ),
        )
    return mid


def count_messages(store: Store, inbox_id: str) -> int:
    with store.conn() as c:
        return int(
            c.execute(
                "SELECT COUNT(*) AS n FROM messages WHERE inbox_id=? COLLATE NOCASE",
                (inbox_id,),
            ).fetchone()["n"]
        )


class Result:
    def __init__(self):
        self.rows: list[tuple[str, bool, str]] = []

    def ok(self, name: str, detail: str = ""):
        self.rows.append((name, True, detail))
        print(f"  PASS  {name}" + (f" — {detail}" if detail else ""))

    def fail(self, name: str, detail: str):
        self.rows.append((name, False, detail))
        print(f"  FAIL  {name} — {detail}")

    @property
    def all_passed(self) -> bool:
        return all(ok for _, ok, _ in self.rows)


def main() -> int:
    print(f"Isolation DB: {DB_PATH}")
    store = Store(DB_PATH)
    store.ensure_bootstrap("org_llmworld", "llmworld.net")

    org_a, inbox_a, key_a = seed_org(
        store, plan="default", email="iso-a@example.com", inbox_local="iso-a"
    )
    org_b, inbox_b, key_b = seed_org(
        store, plan="default", email="iso-b@example.com", inbox_local="iso-b"
    )
    org_vip, inbox_vip, key_vip = seed_org(
        store, plan="vip", email="iso-vip@example.com", inbox_local="iso-vip"
    )
    insert_message(store, inbox_b, subject="secret-of-B")
    for i in range(5):
        insert_message(store, inbox_vip, subject=f"vip-old-{i}", size=10_000)

    # Patch side effects before importing app routers that call them.
    def fake_provision_mailbox(email, password, **kwargs):
        return {"ok": True, "email": email}

    def fake_build_and_send(**kwargs):
        return kwargs.get("message_id") or new_id("msg")

    # Build ASGI app with our store (skip background threads).
    import main as main_mod

    app = main_mod.app
    app.state.store = store
    app.state.public_base = "http://isolation.test"
    app.state.bootstrap_api_key = None

    from fastapi.testclient import TestClient

    results = Result()

    with (
        patch("services.mailu_client.provision_mailbox", side_effect=fake_provision_mailbox),
        patch("services.mail_send.build_and_send", side_effect=fake_build_and_send),
        patch("routers.messages.build_and_send", side_effect=fake_build_and_send),
        TestClient(app, raise_server_exceptions=True) as client,
    ):
        # Force store again after TestClient may trigger startup.
        app.state.store = store
        app.state.public_base = "http://isolation.test"

        headers_a = {"Authorization": f"Bearer {key_a}"}
        headers_b = {"Authorization": f"Bearer {key_b}"}
        headers_vip = {"Authorization": f"Bearer {key_vip}"}

        print("\n=== §6.1 IDOR (search cross-tenant) ===")
        r = client.get(
            f"/v0/inboxes/{inbox_b}/messages/search",
            params={"q": "secret"},
            headers=headers_a,
        )
        if r.status_code == 404:
            results.ok("IDOR search", f"Key A → inbox B → {r.status_code}")
        else:
            results.fail(
                "IDOR search",
                f"expected 404, got {r.status_code}: {r.text[:300]}",
            )

        r = client.get(f"/v0/inboxes/{inbox_b}/messages", headers=headers_a)
        if r.status_code == 404:
            results.ok("IDOR list", f"Key A → inbox B → {r.status_code}")
        else:
            results.fail("IDOR list", f"expected 404, got {r.status_code}")

        # Positive control: owner can read own inbox
        r = client.get(f"/v0/inboxes/{inbox_b}/messages/search", params={"q": ""}, headers=headers_b)
        if r.status_code == 200:
            results.ok("IDOR positive", f"Key B → own inbox → 200 count={r.json().get('count')}")
        else:
            results.fail("IDOR positive", f"expected 200, got {r.status_code}")

        print("\n=== §6.2 ingest cross-tenant ===")
        r = client.post(
            f"/v0/extensions/llmworld/inboxes/{inbox_b}/ingest",
            headers=headers_a,
            json={
                "from": "attacker@evil.example",
                "to": [inbox_b],
                "subject": "poison",
                "text": "should not land",
            },
        )
        if r.status_code in (403, 404):
            results.ok("ingest deny", f"Key A → inbox B ingest → {r.status_code}")
        else:
            results.fail("ingest deny", f"expected 403/404, got {r.status_code}: {r.text[:300]}")

        before = count_messages(store, inbox_b)
        r = client.post(
            f"/v0/extensions/llmworld/inboxes/{inbox_a}/ingest",
            headers=headers_a,
            json={
                "from": "friend@example.com",
                "to": [inbox_a],
                "subject": "ok-ingest",
                "text": "owned ingest",
                "cc": ["cc-peer@example.com"],
            },
        )
        after = count_messages(store, inbox_b)
        if r.status_code == 201 and after == before:
            body = r.json()
            cc = body.get("cc")
            # cc may be list or null depending on serializer
            results.ok(
                "ingest own + B untouched",
                f"status=201 cc={cc!r} B_msgs={after}",
            )
        else:
            results.fail(
                "ingest own + B untouched",
                f"status={r.status_code} B_before={before} B_after={after} body={r.text[:200]}",
            )

        # cc_json persistence check
        if r.status_code == 201:
            mid = r.json().get("message_id")
            with store.conn() as c:
                row = c.execute(
                    "SELECT cc_json FROM messages WHERE message_id=?", (mid,)
                ).fetchone()
            cc_json = row["cc_json"] if row else None
            if cc_json and "cc-peer@example.com" in cc_json:
                results.ok("ingest cc_json", cc_json)
            else:
                results.fail("ingest cc_json", f"cc_json={cc_json!r}")

        print("\n=== §6.3 VIP unlimited storage (no wipe) ===")
        before = count_messages(store, inbox_vip)
        from services.retention import ensure_storage_room

        removed = ensure_storage_room(
            store,
            org_vip,
            incoming_bytes=50_000,
            inbox_id=inbox_vip,
        )
        after = count_messages(store, inbox_vip)
        if removed == 0 and after == before == 5:
            results.ok("VIP no wipe", f"removed={removed} msgs={after}")
        else:
            results.fail(
                "VIP no wipe",
                f"removed={removed} before={before} after={after}",
            )

        # Own VIP ingest should also keep old mail
        r = client.post(
            f"/v0/extensions/llmworld/inboxes/{inbox_vip}/ingest",
            headers=headers_vip,
            json={
                "from": "x@example.com",
                "to": [inbox_vip],
                "subject": "vip-new",
                "text": "x" * 20_000,
            },
        )
        after2 = count_messages(store, inbox_vip)
        if r.status_code == 201 and after2 == before + 1:
            results.ok("VIP ingest keeps old", f"msgs={after2}")
        else:
            results.fail(
                "VIP ingest keeps old",
                f"status={r.status_code} msgs={after2} expected={before + 1}",
            )

        print("\n=== §6.4 quota zero rejected (finite plan) ===")
        # Owner session path uses owner_console; here hit assert via patching inbox through DB helper
        from services.inbox_quota import assert_allocation_fits
        from errors import HTTPException as _  # noqa: F401
        from fastapi import HTTPException

        try:
            assert_allocation_fits(
                store,
                org_a,
                daily_send_limit=0,
                storage_quota_bytes=100,
                exclude_inbox_id=inbox_a,
            )
            results.fail("finite reject send=0", "assert_allocation_fits did not raise")
        except HTTPException as e:
            if e.status_code == 422:
                results.ok("finite reject send=0", str(e.detail)[:120])
            else:
                results.fail("finite reject send=0", f"status={e.status_code}")
        except Exception as e:
            # raise_error may use custom path
            msg = str(e)
            if "quota_zero" in msg or "422" in msg or "unlimited" in msg.lower():
                results.ok("finite reject send=0", msg[:160])
            else:
                results.fail("finite reject send=0", repr(e))

        # VIP may allocate 0/0
        try:
            assert_allocation_fits(
                store,
                org_vip,
                daily_send_limit=0,
                storage_quota_bytes=0,
                exclude_inbox_id=inbox_vip,
            )
            results.ok("VIP allow 0/0", "assert_allocation_fits ok")
        except Exception as e:
            results.fail("VIP allow 0/0", repr(e))

        # VIP can create another inbox via API (Mailu mocked)
        r = client.post(
            "/v0/inboxes",
            headers=headers_vip,
            json={"username": "iso-vip2", "display_name": "vip2"},
        )
        if r.status_code == 201:
            results.ok("VIP create inbox", r.json().get("email") or r.json().get("inbox_id"))
        else:
            results.fail("VIP create inbox", f"{r.status_code}: {r.text[:300]}")

        print("\n=== §6.5 concurrent Idempotency-Key ===")
        idem = "iso-idem-" + new_id("k")
        body = {
            "to": ["recipient@gmail.com"],
            "subject": "idem-concurrent",
            "text": "hello idem",
        }

        def _send():
            return client.post(
                f"/v0/inboxes/{inbox_a}/messages/send",
                headers={**headers_a, "Idempotency-Key": idem},
                json=body,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_send)
            f2 = pool.submit(_send)
            r1, r2 = f1.result(), f2.result()

        ids = []
        for label, resp in (("r1", r1), ("r2", r2)):
            if resp.status_code != 201:
                results.fail(
                    f"idempotency {label}",
                    f"status={resp.status_code} body={resp.text[:250]}",
                )
            else:
                ids.append(resp.json().get("message_id"))

        if len(ids) == 2:
            if ids[0] == ids[1]:
                results.ok("concurrent idempotency", f"same message_id={ids[0]}")
            else:
                results.fail(
                    "concurrent idempotency",
                    f"different ids: {ids[0]} vs {ids[1]}",
                )

    print("\n=== Summary ===")
    passed = sum(1 for _, ok, _ in results.rows if ok)
    failed = sum(1 for _, ok, _ in results.rows if not ok)
    print(f"passed={passed} failed={failed} db={DB_PATH}")
    for name, ok, detail in results.rows:
        print(f"  [{'OK' if ok else 'NG'}] {name}: {detail}")

    # Write markdown snippet for the review folder
    report = ROOT / "REVIEW-2026-12-16" / "隔离复验结果.md"
    lines = [
        "# 隔离复验结果（§6）",
        "",
        f"> 时间：本地隔离 TestClient + 临时 SQLite `{DB_PATH}`  ",
        "> 未访问生产；Mailu / SMTP 已 mock。",
        "",
        "| 用例 | 结果 | 说明 |",
        "|------|------|------|",
    ]
    for name, ok, detail in results.rows:
        lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} | `{detail}` |")
    lines.append("")
    lines.append(f"**合计**：passed={passed} failed={failed}")
    lines.append("")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {report}")

    return 0 if results.all_passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(2)
