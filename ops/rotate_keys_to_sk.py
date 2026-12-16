#!/usr/bin/env python3
"""One-shot: rotate legacy am_ inbox secrets / API keys to sk- prefix.

Run on NAS:
  cd /opt/mail-api && ./venv/bin/python /path/to/rotate_keys_to_sk.py
  # or after sync:
  ./venv/bin/python ops/rotate_keys_to_sk.py   # if copied under /opt/mail-api

Env:
  DRY_RUN=1  — print plan only (default)
  DRY_RUN=0  — apply
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "mail-api"
if not (ROOT / "auth.py").exists():
    ROOT = Path("/opt/mail-api")
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from auth import mint_token  # noqa: E402
from db import Store  # noqa: E402
from timeutil import utc_now  # noqa: E402


def _is_legacy_secret(pwd: str | None) -> bool:
    p = (pwd or "").strip()
    if not p:
        return True
    if p.startswith("sk-"):
        return False
    return True  # am_ / other → rotate


def rotate_inbox(store: Store, inbox_id: str, user_id: str, workspace_id: str | None, dry: bool) -> dict:
    raw, th, prefix = mint_token()
    local = inbox_id.split("@", 1)[0]
    with store.conn() as c:
        old = c.execute(
            "SELECT api_key_id FROM api_keys"
            " WHERE user_id=? AND inbox_id=? COLLATE NOCASE AND enabled=1",
            (user_id, inbox_id),
        ).fetchall()
    old_ids = [r["api_key_id"] for r in old]

    if dry:
        return {
            "inbox_id": inbox_id,
            "action": "would_rotate_inbox",
            "old_key_ids": old_ids,
            "new_prefix": prefix,
        }

    meta = store.create_api_key(
        organization_id=user_id,
        name=f"inbox:{local}",
        token_hash=th,
        prefix=prefix,
        inbox_id=inbox_id,
        workspace_id=workspace_id,
        permissions=None,
    )
    with store.conn() as c:
        for kid in old_ids:
            c.execute(
                "UPDATE api_keys SET enabled=0 WHERE api_key_id=? AND user_id=?",
                (kid, user_id),
            )
    try:
        from services.mailu_client import provision_mailbox

        provision_mailbox(inbox_id, raw)
        store.set_inbox_secret(inbox_id, raw)
    except Exception as e:
        with store.conn() as c:
            c.execute("DELETE FROM api_keys WHERE api_key_id=?", (meta["api_key_id"],))
            for kid in old_ids:
                c.execute(
                    "UPDATE api_keys SET enabled=1 WHERE api_key_id=? AND user_id=?",
                    (kid, user_id),
                )
        raise RuntimeError(f"mailu rotate failed for {inbox_id}: {e}") from e

    return {
        "inbox_id": inbox_id,
        "action": "rotated_inbox",
        "old_key_ids": old_ids,
        "new_api_key_id": meta["api_key_id"],
        "new_prefix": prefix,
        # plaintext only in apply mode for ops audit file — not printed by default
        "_api_key": raw,
    }


def rotate_org_key(store: Store, row: dict, dry: bool) -> dict:
    """Replace org-scoped am_ key (no inbox) with a fresh sk- key."""
    raw, th, prefix = mint_token()
    if dry:
        return {
            "api_key_id": row["api_key_id"],
            "name": row["name"],
            "action": "would_rotate_org_key",
            "old_prefix": row["prefix"],
            "new_prefix": prefix,
        }

    perms = None
    if row.get("permissions_json"):
        try:
            perms = json.loads(row["permissions_json"])
        except Exception:
            perms = None
    meta = store.create_api_key(
        organization_id=row["user_id"],
        name=row["name"] or "rotated",
        token_hash=th,
        prefix=prefix,
        inbox_id=None,
        workspace_id=row.get("workspace_id"),
        permissions=perms,
        expires_at=row.get("expires_at"),
    )
    with store.conn() as c:
        c.execute(
            "UPDATE api_keys SET enabled=0 WHERE api_key_id=?",
            (row["api_key_id"],),
        )
    return {
        "api_key_id": row["api_key_id"],
        "name": row["name"],
        "action": "rotated_org_key",
        "old_prefix": row["prefix"],
        "new_api_key_id": meta["api_key_id"],
        "new_prefix": prefix,
        "_api_key": raw,
    }


def main() -> int:
    dry = os.environ.get("DRY_RUN", "1") != "0"
    db = Path(os.environ.get("MAIL_API_DB") or ROOT / "mail_api.db")
    if not db.exists():
        print(f"DB not found: {db}", file=sys.stderr)
        return 1

    store = Store(db)
    results: list[dict] = []

    with store.conn() as c:
        inboxes = c.execute(
            "SELECT inbox_id, email, user_id, workspace_id, password, status"
            " FROM inboxes WHERE status='active'"
        ).fetchall()

    for inbox in inboxes:
        pwd = inbox["password"]
        if not _is_legacy_secret(pwd):
            continue
        # Skip empty secrets that look like stubs with no Mailu sync needed? Still rotate active.
        try:
            results.append(
                rotate_inbox(
                    store,
                    inbox["inbox_id"],
                    inbox["user_id"],
                    inbox["workspace_id"],
                    dry,
                )
            )
            print(
                f"{'[dry] ' if dry else ''}"
                f"inbox {inbox['inbox_id']}: -> {results[-1].get('new_prefix')}"
            )
        except Exception as e:
            print(f"FAIL inbox {inbox['inbox_id']}: {e}", file=sys.stderr)
            results.append({"inbox_id": inbox["inbox_id"], "action": "error", "error": str(e)})

    # Org-scoped legacy am_ keys (keep bootstrap / ops-console)
    keep_names = {"bootstrap", "ops-console"}
    with store.conn() as c:
        org_keys = c.execute(
            "SELECT api_key_id,user_id,workspace_id,inbox_id,name,prefix,"
            "permissions_json,expires_at,enabled FROM api_keys"
            " WHERE enabled=1 AND inbox_id IS NULL"
        ).fetchall()

    for row in org_keys:
        name = (row["name"] or "").strip()
        prefix = (row["prefix"] or "").strip()
        if name in keep_names:
            continue
        if prefix.startswith("sk-"):
            continue
        if not prefix.startswith("am_"):
            # leave non-am non-sk org keys (ops) alone unless am_
            continue
        try:
            results.append(rotate_org_key(store, dict(row), dry))
            print(
                f"{'[dry] ' if dry else ''}"
                f"org-key {name} ({row['api_key_id'][:8]}…): "
                f"{prefix} -> {results[-1].get('new_prefix')}"
            )
        except Exception as e:
            print(f"FAIL org-key {row['api_key_id']}: {e}", file=sys.stderr)
            results.append(
                {"api_key_id": row["api_key_id"], "action": "error", "error": str(e)}
            )

    # Disable any leftover enabled am_ keys still pointing at rotated inboxes
    if not dry:
        with store.conn() as c:
            c.execute(
                "UPDATE api_keys SET enabled=0"
                " WHERE enabled=1 AND prefix LIKE 'am_%'"
                " AND name NOT IN ('bootstrap','ops-console')"
            )
            n = c.execute("SELECT changes()").fetchone()[0]
            print(f"disabled leftover am_ keys: {n}")

    summary = {
        "dry_run": dry,
        "at": utc_now(),
        "count": len(results),
        "ok": sum(1 for r in results if r.get("action") != "error"),
        "errors": sum(1 for r in results if r.get("action") == "error"),
    }
    print(json.dumps(summary, ensure_ascii=False))

    if not dry:
        # Write keys only to a root-restricted file on NAS for emergency recovery.
        out = Path("/opt/mail-api/.rotated_sk_keys.json")
        payload = [
            {
                "inbox_id": r.get("inbox_id"),
                "api_key_id": r.get("new_api_key_id") or r.get("api_key_id"),
                "name": r.get("name"),
                "prefix": r.get("new_prefix"),
                "api_key": r.get("_api_key"),
                "action": r.get("action"),
            }
            for r in results
            if r.get("_api_key")
        ]
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        os.chmod(out, 0o600)
        print(f"wrote {len(payload)} secrets to {out} (chmod 600); delete after owners re-copy")

    return 0 if summary["errors"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
