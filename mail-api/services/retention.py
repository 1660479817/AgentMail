"""Retention + storage: write-path keep-newest, read-path filter, daily hard delete."""

from __future__ import annotations

import logging
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from config import ATTACH_DIR, ENV
from db import Store
from services.plans import MESSAGE_RETENTION_DAYS
from timeutil import utc_now

log = logging.getLogger("retention")

_stop = threading.Event()
_thread: Optional[threading.Thread] = None


def _enabled() -> bool:
    return ENV.get("RETENTION_CLEANUP_ENABLED", "1") not in ("0", "false", "False")


def _interval() -> int:
    # Daily by default (hourly was unreliable as the only mechanism).
    try:
        return max(3600, int(ENV.get("RETENTION_CLEANUP_INTERVAL_SEC", "86400")))
    except ValueError:
        return 86400


def cutoff_iso(days: int) -> str:
    return (
        datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=max(1, days))
    ).isoformat().replace("+00:00", "Z")


def retention_days_for_user(store: Store, user_id: str) -> int:
    settings = store.get_user_settings(user_id)
    return int(settings.get("message_retention_days") or MESSAGE_RETENTION_DAYS)


def retention_cutoff_for_user(store: Store, user_id: str) -> str:
    return cutoff_iso(retention_days_for_user(store, user_id))


def within_retention(timestamp: Optional[str], cutoff: str) -> bool:
    if not timestamp:
        return True
    return str(timestamp) >= cutoff


def user_storage_bytes(store: Store, user_id: str) -> int:
    with store.conn() as c:
        row = c.execute(
            "SELECT COALESCE(SUM(m.size),0) AS n FROM messages m "
            "JOIN inboxes i ON i.inbox_id=m.inbox_id COLLATE NOCASE WHERE i.user_id=?",
            (user_id,),
        ).fetchone()
    return int(row["n"] or 0)


def _delete_message_files(inbox_id: str, message_id: str) -> None:
    path = Path(ATTACH_DIR) / inbox_id / message_id
    if path.exists():
        try:
            shutil.rmtree(path, ignore_errors=True)
        except Exception as e:
            log.warning("attach cleanup failed %s/%s: %s", inbox_id, message_id, e)


def delete_messages(store: Store, rows: list[Any]) -> int:
    if not rows:
        return 0
    deleted = 0
    file_jobs: list[tuple[str, str]] = []
    with store.conn() as c:
        for r in rows:
            mid = r["message_id"]
            inbox_id = r["inbox_id"]
            thread_id = r["thread_id"]
            c.execute("DELETE FROM messages WHERE message_id=?", (mid,))
            left = c.execute(
                "SELECT COUNT(*) AS n, COALESCE(SUM(size),0) AS sz FROM messages WHERE thread_id=?",
                (thread_id,),
            ).fetchone()
            if not left or int(left["n"] or 0) == 0:
                c.execute("DELETE FROM threads WHERE thread_id=?", (thread_id,))
            else:
                last = c.execute(
                    "SELECT message_id, preview, timestamp FROM messages WHERE thread_id=? "
                    "ORDER BY timestamp DESC LIMIT 1",
                    (thread_id,),
                ).fetchone()
                c.execute(
                    "UPDATE threads SET message_count=?, size=?, last_message_id=?, preview=?, "
                    "timestamp=?, updated_at=? WHERE thread_id=?",
                    (
                        int(left["n"]),
                        int(left["sz"] or 0),
                        last["message_id"] if last else None,
                        last["preview"] if last else None,
                        last["timestamp"] if last else None,
                        utc_now(),
                        thread_id,
                    ),
                )
            deleted += 1
            file_jobs.append((inbox_id, mid))
    for inbox_id, mid in file_jobs:
        _delete_message_files(inbox_id, mid)
    return deleted


def _inbox_storage_bytes(store: Store, inbox_id: str) -> int:
    with store.conn() as c:
        row = c.execute(
            "SELECT COALESCE(SUM(size),0) AS n FROM messages WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()
    return int(row["n"] or 0) if row else 0


def ensure_storage_room(
    store: Store,
    user_id: str,
    incoming_bytes: int,
    *,
    inbox_id: Optional[str] = None,
    inbox_row: Any = None,
) -> int:
    """Evict oldest messages until current + incoming fits quota. Keeps newest.

    Account-level budget always applies. When inbox_id is set, also enforce that
    mailbox's allocated storage_quota_bytes (evict within that inbox first).
    """
    from services.inbox_quota import account_limits, inbox_storage_limit

    settings_quota = account_limits(store, user_id)["storage_quota_bytes"]
    need = max(0, int(incoming_bytes or 0))
    removed = 0

    if inbox_id:
        if inbox_row is None:
            with store.conn() as c:
                inbox_row = c.execute(
                    "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE", (inbox_id,)
                ).fetchone()
        inbox_quota = inbox_storage_limit(inbox_row, store, user_id)
        # <=0 means unlimited for this mailbox — do not evict (matches account-level sentinel).
        if inbox_quota > 0:
            while True:
                total = _inbox_storage_bytes(store, inbox_id)
                target = max(0, inbox_quota - need)
                if total <= target:
                    break
                with store.conn() as c:
                    rows = c.execute(
                        "SELECT message_id, inbox_id, thread_id, size FROM messages"
                        " WHERE inbox_id=? COLLATE NOCASE ORDER BY timestamp ASC LIMIT 50",
                        (inbox_id,),
                    ).fetchall()
                if not rows:
                    break
                batch: list[Any] = []
                running = total
                for r in rows:
                    if running <= target:
                        break
                    batch.append(r)
                    running -= int(r["size"] or 0)
                if not batch:
                    break
                removed += delete_messages(store, batch)

    if settings_quota <= 0:
        return removed
    while True:
        total = user_storage_bytes(store, user_id)
        target = max(0, settings_quota - need)
        if total <= target:
            break
        with store.conn() as c:
            rows = c.execute(
                "SELECT m.message_id, m.inbox_id, m.thread_id, m.size FROM messages m "
                "JOIN inboxes i ON i.inbox_id=m.inbox_id COLLATE NOCASE "
                "WHERE i.user_id=? ORDER BY m.timestamp ASC LIMIT 50",
                (user_id,),
            ).fetchall()
        if not rows:
            break
        batch = []
        running = total
        for r in rows:
            if running <= target:
                break
            batch.append(r)
            running -= int(r["size"] or 0)
        if not batch:
            break
        removed += delete_messages(store, batch)
    if removed:
        log.info("storage eviction user=%s removed=%s for incoming=%s", user_id, removed, need)
    return removed


def cleanup_retention(store: Store) -> dict[str, int]:
    removed = 0
    with store.conn() as c:
        users = c.execute("SELECT user_id FROM users").fetchall()
    for u in users:
        uid = u["user_id"]
        cutoff = retention_cutoff_for_user(store, uid)
        # Drain in chunks until none left past cutoff.
        while True:
            with store.conn() as c:
                rows = c.execute(
                    "SELECT m.message_id, m.inbox_id, m.thread_id, m.size FROM messages m "
                    "JOIN inboxes i ON i.inbox_id=m.inbox_id COLLATE NOCASE "
                    "WHERE i.user_id=? AND m.timestamp < ? "
                    "ORDER BY m.timestamp ASC LIMIT 500",
                    (uid, cutoff),
                ).fetchall()
            if not rows:
                break
            removed += delete_messages(store, rows)
    return {"retention_deleted": removed}


def cleanup_storage_quota(store: Store) -> dict[str, int]:
    """Fallback: if somehow over quota with no pending write, evict oldest."""
    removed = 0
    with store.conn() as c:
        users = c.execute("SELECT user_id FROM users").fetchall()
    for u in users:
        removed += ensure_storage_room(store, u["user_id"], incoming_bytes=0)
    return {"quota_deleted": removed}


def run_cleanup_once(store: Store) -> dict[str, int]:
    a = cleanup_retention(store)
    b = cleanup_storage_quota(store)
    out = {**a, **b}
    log.info("cleanup done: %s", out)
    return out


def _loop(store: Store) -> None:
    while not _stop.wait(_interval()):
        try:
            run_cleanup_once(store)
        except Exception as e:
            log.warning("cleanup failed: %s", e)


def start_retention_cleanup(store: Store) -> None:
    global _thread
    if not _enabled():
        log.info("retention cleanup disabled")
        return
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    threading.Thread(target=lambda: (time.sleep(30), run_cleanup_once(store)), daemon=True).start()
    _thread = threading.Thread(target=_loop, args=(store,), name="retention-cleanup", daemon=True)
    _thread.start()
    log.info("retention cleanup started interval=%ss (daily fallback)", _interval())


def main() -> None:
    """CLI for cron/systemd: python -m services.retention"""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from config import DB_PATH

    store = Store(DB_PATH)
    print(run_cleanup_once(store))


if __name__ == "__main__":
    main()
