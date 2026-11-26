"""SQLite projection store for mail-api.

Product model: users → workspaces → inboxes
AgentMail wire names: organization_id (= user_id), pod_id (= workspace_id)

Schema authority: ../DATABASE.md — update it when schema changes.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from timeutil import new_id, quota_day, utc_now

_lock = threading.Lock()
_METRICS: deque[dict[str, Any]] = deque(maxlen=2000)
_metrics_lock = threading.Lock()

# Default limits = free plan (see services.plans.PLAN_LIMITS).
DEFAULT_SETTINGS = {
    "message_retention_days": 7,
    "storage_quota_bytes": 1 * 1024 * 1024 * 1024,  # 1 GiB
    "attachment_max_bytes": 25 * 1024 * 1024,  # 25 MiB
    "daily_send_limit": 50,
    "daily_new_recipients_limit": 50,
    "max_inboxes": 1,
}


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        with _lock:
            c = self._connect()
            try:
                yield c
                c.commit()
            except Exception:
                c.rollback()
                raise
            finally:
                c.close()

    @staticmethod
    def _cols(c: sqlite3.Connection, table: str) -> set[str]:
        if not Store._table_exists(c, table):
            return set()
        return {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}

    @staticmethod
    def _table_exists(c: sqlite3.Connection, table: str) -> bool:
        return (
            c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            is not None
        )

    def _add_col(self, c: sqlite3.Connection, table: str, col: str, decl: str) -> None:
        if self._table_exists(c, table) and col not in self._cols(c, table):
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")

    def _rename_col(self, c: sqlite3.Connection, table: str, old: str, new: str) -> None:
        cols = self._cols(c, table)
        if old in cols and new not in cols:
            c.execute(f"ALTER TABLE {table} RENAME COLUMN {old} TO {new}")

    def _init(self) -> None:
        with self.conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                  user_id TEXT PRIMARY KEY,
                  email TEXT UNIQUE COLLATE NOCASE,
                  display_name TEXT,
                  nickname TEXT,
                  phone TEXT,
                  address TEXT,
                  company TEXT,
                  avatar_path TEXT,
                  verified INTEGER NOT NULL DEFAULT 0,
                  points INTEGER NOT NULL DEFAULT 0,
                  plan TEXT NOT NULL DEFAULT 'free',
                  status TEXT NOT NULL DEFAULT 'active',
                  verify_otp TEXT,
                  verify_otp_expires_at TEXT,
                  verify_otp_attempts INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_settings (
                  user_id TEXT PRIMARY KEY,
                  message_retention_days INTEGER,
                  storage_quota_bytes INTEGER,
                  attachment_max_bytes INTEGER,
                  daily_send_limit INTEGER,
                  daily_new_recipients_limit INTEGER,
                  max_inboxes INTEGER,
                  extra_json TEXT,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS workspaces (
                  workspace_id TEXT PRIMARY KEY,
                  user_id TEXT NOT NULL,
                  name TEXT NOT NULL,
                  client_id TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_links (
                  link_id TEXT PRIMARY KEY,
                  user_id TEXT NOT NULL,
                  link_type TEXT NOT NULL,
                  target_id TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'active',
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL,
                  UNIQUE(user_id, link_type, target_id)
                );
                CREATE TABLE IF NOT EXISTS inboxes (
                  inbox_id TEXT PRIMARY KEY COLLATE NOCASE,
                  user_id TEXT NOT NULL,
                  workspace_id TEXT NOT NULL,
                  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                  display_name TEXT,
                  client_id TEXT,
                  status TEXT NOT NULL DEFAULT 'active',
                  deactivate_at TEXT,
                  signature_json TEXT,
                  metadata_json TEXT,
                  password TEXT,
                  daily_send_limit INTEGER,
                  storage_quota_bytes INTEGER,
                  uidvalidity INTEGER NOT NULL DEFAULT 0,
                  last_uid INTEGER NOT NULL DEFAULT 0,
                  sent_uidvalidity INTEGER NOT NULL DEFAULT 0,
                  sent_last_uid INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS api_keys (
                  api_key_id TEXT PRIMARY KEY,
                  user_id TEXT NOT NULL,
                  workspace_id TEXT,
                  inbox_id TEXT,
                  name TEXT NOT NULL,
                  prefix TEXT NOT NULL,
                  token_hash TEXT NOT NULL UNIQUE,
                  permissions_json TEXT,
                  enabled INTEGER NOT NULL DEFAULT 1,
                  expires_at TEXT,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS threads (
                  thread_id TEXT PRIMARY KEY,
                  inbox_id TEXT NOT NULL COLLATE NOCASE,
                  labels_json TEXT NOT NULL DEFAULT '[]',
                  subject TEXT,
                  preview TEXT,
                  senders_json TEXT NOT NULL DEFAULT '[]',
                  recipients_json TEXT NOT NULL DEFAULT '[]',
                  last_message_id TEXT,
                  message_count INTEGER NOT NULL DEFAULT 0,
                  size INTEGER NOT NULL DEFAULT 0,
                  timestamp TEXT,
                  received_timestamp TEXT,
                  sent_timestamp TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                  message_id TEXT PRIMARY KEY,
                  inbox_id TEXT NOT NULL COLLATE NOCASE,
                  thread_id TEXT NOT NULL,
                  labels_json TEXT NOT NULL DEFAULT '["unread"]',
                  timestamp TEXT NOT NULL,
                  from_addr TEXT NOT NULL,
                  reply_to_json TEXT,
                  to_json TEXT NOT NULL,
                  cc_json TEXT,
                  bcc_json TEXT,
                  subject TEXT,
                  preview TEXT,
                  text TEXT,
                  html TEXT,
                  extracted_text TEXT,
                  extracted_html TEXT,
                  attachments_json TEXT NOT NULL DEFAULT '[]',
                  in_reply_to TEXT,
                  references_json TEXT,
                  headers_json TEXT,
                  authentication_results_json TEXT,
                  agent_armor_json TEXT,
                  track_opens INTEGER NOT NULL DEFAULT 0,
                  opened_at TEXT,
                  size INTEGER NOT NULL DEFAULT 0,
                  raw_path TEXT,
                  external_message_id TEXT,
                  imap_uid INTEGER,
                  delivery_status TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS drafts (
                  draft_id TEXT PRIMARY KEY,
                  inbox_id TEXT NOT NULL COLLATE NOCASE,
                  client_id TEXT,
                  labels_json TEXT NOT NULL DEFAULT '[]',
                  reply_to_json TEXT,
                  to_json TEXT,
                  cc_json TEXT,
                  bcc_json TEXT,
                  subject TEXT,
                  preview TEXT,
                  text TEXT,
                  html TEXT,
                  attachments_json TEXT NOT NULL DEFAULT '[]',
                  in_reply_to TEXT,
                  forward_of TEXT,
                  references_json TEXT,
                  send_status TEXT,
                  send_at TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS webhooks (
                  webhook_id TEXT PRIMARY KEY,
                  user_id TEXT NOT NULL,
                  workspace_id TEXT,
                  inbox_id TEXT,
                  url TEXT NOT NULL,
                  secret TEXT NOT NULL,
                  event_types_json TEXT,
                  workspace_ids_json TEXT,
                  inbox_ids_json TEXT,
                  headers_json TEXT,
                  enabled INTEGER NOT NULL DEFAULT 1,
                  client_id TEXT,
                  is_polling INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS webhook_events (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  webhook_id TEXT NOT NULL,
                  event_type TEXT NOT NULL,
                  payload_json TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  delivered INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS list_entries (
                  id TEXT PRIMARY KEY,
                  user_id TEXT NOT NULL,
                  workspace_id TEXT,
                  inbox_id TEXT,
                  direction TEXT NOT NULL,
                  list_type TEXT NOT NULL,
                  entry TEXT NOT NULL COLLATE NOCASE,
                  entry_type TEXT NOT NULL DEFAULT 'address',
                  reason TEXT,
                  read_only INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS quota_state (
                  inbox_id TEXT NOT NULL COLLATE NOCASE,
                  kind TEXT NOT NULL,
                  key TEXT NOT NULL COLLATE NOCASE,
                  sent INTEGER NOT NULL DEFAULT 0,
                  new_recipients INTEGER NOT NULL DEFAULT 0,
                  first_seen_day TEXT,
                  PRIMARY KEY(inbox_id, kind, key)
                );
                CREATE TABLE IF NOT EXISTS retired_addresses (
                  address TEXT PRIMARY KEY COLLATE NOCASE,
                  retired_at TEXT NOT NULL,
                  reason TEXT
                );
                CREATE TABLE IF NOT EXISTS contact_groups (
                  group_id TEXT PRIMARY KEY,
                  user_id TEXT NOT NULL,
                  name TEXT NOT NULL,
                  sort_order INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS contacts (
                  contact_id TEXT PRIMARY KEY,
                  user_id TEXT NOT NULL,
                  email TEXT NOT NULL COLLATE NOCASE,
                  display_name TEXT,
                  note TEXT,
                  source TEXT NOT NULL DEFAULT 'auto',
                  first_seen_at TEXT NOT NULL,
                  last_seen_at TEXT NOT NULL,
                  hidden INTEGER NOT NULL DEFAULT 0,
                  edited_at TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL,
                  UNIQUE(user_id, email)
                );
                CREATE TABLE IF NOT EXISTS contact_group_members (
                  group_id TEXT NOT NULL,
                  contact_id TEXT NOT NULL,
                  PRIMARY KEY(group_id, contact_id)
                );
                CREATE INDEX IF NOT EXISTS idx_messages_inbox ON messages(inbox_id, timestamp);
                CREATE INDEX IF NOT EXISTS idx_threads_inbox ON threads(inbox_id, updated_at);
                CREATE INDEX IF NOT EXISTS idx_user_links_user ON user_links(user_id, link_type);
                CREATE INDEX IF NOT EXISTS idx_workspaces_user ON workspaces(user_id);
                CREATE INDEX IF NOT EXISTS idx_contacts_user ON contacts(user_id, hidden);
                CREATE INDEX IF NOT EXISTS idx_contact_groups_user ON contact_groups(user_id, sort_order);
                """
            )
            self._migrate_from_org_pod(c)
            self._migrate_legacy_shape(c)
            self._ensure_user_links(c)
            self._ensure_contacts_tables(c)
            self._ensure_crypto_keys(c)
            # After org→user rename; safe on fresh DBs too.
            if self._table_exists(c, "webhooks") and "user_id" in self._cols(c, "webhooks"):
                c.execute(
                    "CREATE INDEX IF NOT EXISTS idx_webhooks_user ON webhooks(user_id)"
                )

    def _migrate_from_org_pod(self, c: sqlite3.Connection) -> None:
        """organizations→users, pods→workspaces; rename org/pod columns on child tables."""
        now = utc_now()

        if self._table_exists(c, "organizations") and not c.execute(
            "SELECT 1 FROM users LIMIT 1"
        ).fetchone():
            for r in c.execute("SELECT * FROM organizations").fetchall():
                keys = set(r.keys())
                uid = r["organization_id"]
                email = r["human_email"] if "human_email" in keys else None
                c.execute(
                    "INSERT OR IGNORE INTO users(user_id,email,display_name,verified,status,created_at,updated_at)"
                    " VALUES(?,?,?,?,?,?,?)",
                    (
                        uid,
                        email,
                        None,
                        int(r["verified"] or 0),
                        "active",
                        r["created_at"],
                        r["updated_at"],
                    ),
                )
                max_inboxes = r["max_inboxes"] if "max_inboxes" in keys else DEFAULT_SETTINGS["max_inboxes"]
                c.execute(
                    "INSERT OR IGNORE INTO user_settings("
                    "user_id,message_retention_days,storage_quota_bytes,attachment_max_bytes,"
                    "daily_send_limit,daily_new_recipients_limit,max_inboxes,updated_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (
                        uid,
                        DEFAULT_SETTINGS["message_retention_days"],
                        DEFAULT_SETTINGS["storage_quota_bytes"],
                        DEFAULT_SETTINGS["attachment_max_bytes"],
                        DEFAULT_SETTINGS["daily_send_limit"],
                        DEFAULT_SETTINGS["daily_new_recipients_limit"],
                        max_inboxes if max_inboxes is not None else DEFAULT_SETTINGS["max_inboxes"],
                        now,
                    ),
                )

        if self._table_exists(c, "pods") and not c.execute(
            "SELECT 1 FROM workspaces LIMIT 1"
        ).fetchone():
            for r in c.execute("SELECT * FROM pods").fetchall():
                c.execute(
                    "INSERT OR IGNORE INTO workspaces(workspace_id,user_id,name,client_id,created_at,updated_at)"
                    " VALUES(?,?,?,?,?,?)",
                    (
                        r["pod_id"],
                        r["organization_id"],
                        r["name"],
                        r["client_id"] if "client_id" in r.keys() else None,
                        r["created_at"],
                        r["updated_at"],
                    ),
                )

        # Child tables may still have organization_id / pod_id from older DBs.
        for table in (
            "inboxes",
            "api_keys",
            "webhooks",
            "list_entries",
        ):
            if not self._table_exists(c, table):
                continue
            self._rename_col(c, table, "organization_id", "user_id")
            self._rename_col(c, table, "pod_id", "workspace_id")

        if self._table_exists(c, "webhooks"):
            self._rename_col(c, "webhooks", "pod_ids_json", "workspace_ids_json")

        if self._table_exists(c, "organizations"):
            c.execute("DROP TABLE organizations")
        if self._table_exists(c, "pods"):
            c.execute("DROP TABLE pods")

    def _drop_col(self, c: sqlite3.Connection, table: str, col: str) -> None:
        if col in self._cols(c, table):
            try:
                c.execute(f"ALTER TABLE {table} DROP COLUMN {col}")
            except sqlite3.OperationalError:
                pass  # older SQLite / constrained column

    def _migrate_legacy_shape(self, c: sqlite3.Connection) -> None:
        """Older satellite tables → folded columns / quota_state / drop stubs."""
        self._add_col(c, "users", "email", "TEXT")
        self._add_col(c, "users", "display_name", "TEXT")
        self._add_col(c, "users", "nickname", "TEXT")
        self._add_col(c, "users", "phone", "TEXT")
        self._add_col(c, "users", "address", "TEXT")
        self._add_col(c, "users", "company", "TEXT")
        self._add_col(c, "users", "avatar_path", "TEXT")
        self._add_col(c, "users", "status", "TEXT NOT NULL DEFAULT 'active'")
        self._add_col(c, "users", "points", "INTEGER NOT NULL DEFAULT 0")
        self._add_col(c, "users", "plan", "TEXT NOT NULL DEFAULT 'free'")
        self._add_col(c, "users", "verify_otp", "TEXT")
        self._add_col(c, "users", "verify_otp_expires_at", "TEXT")
        self._add_col(c, "users", "verify_otp_attempts", "INTEGER NOT NULL DEFAULT 0")
        # Nickname defaults to email when empty.
        try:
            c.execute(
                "UPDATE users SET nickname=email"
                " WHERE email IS NOT NULL AND email != ''"
                " AND (nickname IS NULL OR TRIM(nickname) = '')"
            )
        except sqlite3.OperationalError:
            pass
        self._drop_col(c, "users", "tier")
        self._drop_col(c, "user_settings", "domain_limit")
        self._drop_col(c, "user_links", "role")
        self._drop_col(c, "user_links", "workspace_id")
        self._add_col(c, "inboxes", "password", "TEXT")
        self._add_col(c, "inboxes", "daily_send_limit", "INTEGER")
        self._add_col(c, "inboxes", "storage_quota_bytes", "INTEGER")
        self._add_col(c, "inboxes", "uidvalidity", "INTEGER NOT NULL DEFAULT 0")
        self._add_col(c, "inboxes", "last_uid", "INTEGER NOT NULL DEFAULT 0")
        self._add_col(c, "inboxes", "sent_uidvalidity", "INTEGER NOT NULL DEFAULT 0")
        self._add_col(c, "inboxes", "sent_last_uid", "INTEGER NOT NULL DEFAULT 0")
        self._add_col(c, "messages", "delivery_status", "TEXT")
        self._backfill_inbox_quota_allocations(c)
        # One-shot: legacy column inbox_limit → max_inboxes (drop old name).
        us_cols = self._cols(c, "user_settings")
        if "inbox_limit" in us_cols and "max_inboxes" not in us_cols:
            try:
                c.execute("ALTER TABLE user_settings RENAME COLUMN inbox_limit TO max_inboxes")
            except sqlite3.OperationalError:
                self._add_col(c, "user_settings", "max_inboxes", "INTEGER")
                c.execute(
                    "UPDATE user_settings SET max_inboxes=inbox_limit WHERE max_inboxes IS NULL"
                )
                self._drop_col(c, "user_settings", "inbox_limit")
        elif "inbox_limit" in us_cols and "max_inboxes" in us_cols:
            c.execute(
                "UPDATE user_settings SET max_inboxes=COALESCE(max_inboxes, inbox_limit)"
            )
            self._drop_col(c, "user_settings", "inbox_limit")
        else:
            self._add_col(c, "user_settings", "max_inboxes", "INTEGER")
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_deletes (
              token TEXT PRIMARY KEY,
              inbox_id TEXT NOT NULL,
              user_id TEXT NOT NULL,
              expires_at TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS credential_claims (
              token TEXT PRIMARY KEY,
              user_id TEXT NOT NULL,
              inbox_id TEXT NOT NULL,
              api_key_id TEXT NOT NULL,
              api_key_sealed TEXT,
              expires_at TEXT NOT NULL,
              created_at TEXT NOT NULL,
              claimed_at TEXT
            );
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS provision_rate (
              human_email TEXT PRIMARY KEY COLLATE NOCASE,
              last_at TEXT NOT NULL,
              day TEXT NOT NULL,
              day_count INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS owner_otp (
              human_email TEXT PRIMARY KEY COLLATE NOCASE,
              user_id TEXT NOT NULL,
              otp TEXT NOT NULL,
              expires_at TEXT NOT NULL,
              attempts INTEGER NOT NULL DEFAULT 0,
              last_sent_at TEXT,
              created_at TEXT NOT NULL
            );
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS owner_otp_rate (
              human_email TEXT PRIMARY KEY COLLATE NOCASE,
              last_at TEXT NOT NULL,
              day TEXT NOT NULL,
              day_count INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS owner_sessions (
              session_id TEXT PRIMARY KEY,
              token_hash TEXT NOT NULL UNIQUE,
              user_id TEXT NOT NULL,
              expires_at TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            """
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_owner_sessions_user ON owner_sessions(user_id)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_owner_sessions_hash ON owner_sessions(token_hash)"
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS owner_devices (
              device_id TEXT PRIMARY KEY,
              token_hash TEXT NOT NULL UNIQUE,
              user_id TEXT NOT NULL,
              human_email TEXT NOT NULL COLLATE NOCASE,
              expires_at TEXT NOT NULL,
              last_used_at TEXT,
              created_at TEXT NOT NULL
            );
            """
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_owner_devices_user ON owner_devices(user_id)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_owner_devices_hash ON owner_devices(token_hash)"
        )
        self._ensure_crypto_keys(c)

        if self._table_exists(c, "org_tiers"):
            c.execute("DROP TABLE org_tiers")

        if self._table_exists(c, "inbox_secrets"):
            for r in c.execute("SELECT inbox_id, password FROM inbox_secrets").fetchall():
                c.execute(
                    "UPDATE inboxes SET password=? WHERE inbox_id=? COLLATE NOCASE",
                    (r["password"], r["inbox_id"]),
                )
            c.execute("DROP TABLE inbox_secrets")

        if self._table_exists(c, "imap_sync_state"):
            for r in c.execute(
                "SELECT inbox_id, uidvalidity, last_uid FROM imap_sync_state"
            ).fetchall():
                c.execute(
                    "UPDATE inboxes SET uidvalidity=?, last_uid=? WHERE inbox_id=? COLLATE NOCASE",
                    (int(r["uidvalidity"] or 0), int(r["last_uid"] or 0), r["inbox_id"]),
                )
            c.execute("DROP TABLE imap_sync_state")

        if self._table_exists(c, "send_counters"):
            for r in c.execute(
                "SELECT inbox_id, day, sent, new_recipients FROM send_counters"
            ).fetchall():
                c.execute(
                    "INSERT OR REPLACE INTO quota_state"
                    "(inbox_id,kind,key,sent,new_recipients,first_seen_day)"
                    " VALUES(?,?,?,?,?,NULL)",
                    (
                        r["inbox_id"],
                        "day",
                        r["day"],
                        int(r["sent"] or 0),
                        int(r["new_recipients"] or 0),
                    ),
                )
            c.execute("DROP TABLE send_counters")

        if self._table_exists(c, "known_recipients"):
            for r in c.execute(
                "SELECT inbox_id, recipient, first_seen_day FROM known_recipients"
            ).fetchall():
                c.execute(
                    "INSERT OR IGNORE INTO quota_state"
                    "(inbox_id,kind,key,sent,new_recipients,first_seen_day)"
                    " VALUES(?,?,?,0,0,?)",
                    (r["inbox_id"], "recipient", r["recipient"], r["first_seen_day"]),
                )
            c.execute("DROP TABLE known_recipients")

        for dead in (
            "idempotency",
            "metrics_events",
            "calendar_events",
            "domains",
            "forwarding",
            "files",
            "apps",
            "accounts",
            "invites",
            "organizations",
            "pods",
        ):
            if self._table_exists(c, dead):
                c.execute(f"DROP TABLE IF EXISTS {dead}")
        if self._table_exists(c, "user_links"):
            c.execute("DELETE FROM user_links WHERE link_type='domain'")

        cols = self._cols(c, "messages")
        if "external_message_id" not in cols:
            c.execute("ALTER TABLE messages ADD COLUMN external_message_id TEXT")
        if "imap_uid" not in cols:
            c.execute("ALTER TABLE messages ADD COLUMN imap_uid INTEGER")
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_external ON messages(inbox_id, external_message_id)"
        )

    def _backfill_inbox_quota_allocations(self, c: sqlite3.Connection) -> None:
        """Assign per-inbox send/storage budgets for rows missing allocations."""
        from services.inbox_quota import (
            DEFAULT_INBOX_DAILY_SEND,
            DEFAULT_INBOX_STORAGE_BYTES,
        )

        users = c.execute("SELECT user_id FROM users").fetchall()
        for u in users:
            uid = u["user_id"]
            settings = c.execute(
                "SELECT daily_send_limit, storage_quota_bytes FROM user_settings WHERE user_id=?",
                (uid,),
            ).fetchone()
            acct_send = int(
                (settings["daily_send_limit"] if settings else None)
                or DEFAULT_INBOX_DAILY_SEND
            )
            acct_storage = int(
                (settings["storage_quota_bytes"] if settings else None)
                or DEFAULT_INBOX_STORAGE_BYTES
            )
            rows = c.execute(
                "SELECT inbox_id, daily_send_limit, storage_quota_bytes FROM inboxes"
                " WHERE user_id=? ORDER BY created_at ASC",
                (uid,),
            ).fetchall()
            rem_send = acct_send
            rem_storage = acct_storage
            for r in rows:
                send = r["daily_send_limit"]
                storage = r["storage_quota_bytes"]
                if send is None:
                    send = min(DEFAULT_INBOX_DAILY_SEND, max(0, rem_send))
                    c.execute(
                        "UPDATE inboxes SET daily_send_limit=? WHERE inbox_id=?",
                        (send, r["inbox_id"]),
                    )
                else:
                    send = int(send)
                if storage is None:
                    storage = min(DEFAULT_INBOX_STORAGE_BYTES, max(0, rem_storage))
                    c.execute(
                        "UPDATE inboxes SET storage_quota_bytes=? WHERE inbox_id=?",
                        (storage, r["inbox_id"]),
                    )
                else:
                    storage = int(storage)
                rem_send = max(0, rem_send - send)
                rem_storage = max(0, rem_storage - storage)

    def _ensure_user_links(self, c: sqlite3.Connection) -> None:
        """Backfill user_links from workspaces / inboxes."""
        now = utc_now()
        for r in c.execute("SELECT workspace_id, user_id FROM workspaces").fetchall():
            c.execute(
                "INSERT OR IGNORE INTO user_links"
                "(link_id,user_id,link_type,target_id,status,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (
                    new_id("lnk"),
                    r["user_id"],
                    "workspace",
                    r["workspace_id"],
                    "active",
                    now,
                    now,
                ),
            )
        for r in c.execute("SELECT inbox_id, user_id FROM inboxes").fetchall():
            c.execute(
                "INSERT OR IGNORE INTO user_links"
                "(link_id,user_id,link_type,target_id,status,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (
                    new_id("lnk"),
                    r["user_id"],
                    "inbox",
                    r["inbox_id"],
                    "active",
                    now,
                    now,
                ),
            )

    def _ensure_contacts_tables(self, c: sqlite3.Connection) -> None:
        """Idempotent create for contacts schema on upgraded DBs."""
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS contact_groups (
              group_id TEXT PRIMARY KEY,
              user_id TEXT NOT NULL,
              name TEXT NOT NULL,
              sort_order INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS contacts (
              contact_id TEXT PRIMARY KEY,
              user_id TEXT NOT NULL,
              email TEXT NOT NULL COLLATE NOCASE,
              display_name TEXT,
              note TEXT,
              source TEXT NOT NULL DEFAULT 'auto',
              first_seen_at TEXT NOT NULL,
              last_seen_at TEXT NOT NULL,
              hidden INTEGER NOT NULL DEFAULT 0,
              edited_at TEXT,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              UNIQUE(user_id, email)
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS contact_group_members (
              group_id TEXT NOT NULL,
              contact_id TEXT NOT NULL,
              PRIMARY KEY(group_id, contact_id)
            )
            """
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_contacts_user ON contacts(user_id, hidden)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_contact_groups_user"
            " ON contact_groups(user_id, sort_order)"
        )

    def _ensure_crypto_keys(self, c: sqlite3.Connection) -> None:
        """Inbox public-key directory for client-side e2e (enc:v2)."""
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS crypto_keys (
              kid TEXT PRIMARY KEY,
              inbox_id TEXT NOT NULL COLLATE NOCASE,
              user_id TEXT NOT NULL,
              alg TEXT NOT NULL,
              public_key TEXT NOT NULL,
              revoked INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              rotated_at TEXT
            )
            """
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_crypto_keys_inbox"
            " ON crypto_keys(inbox_id, revoked, created_at)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_crypto_keys_user ON crypto_keys(user_id)"
        )

    # ---- helpers ----
    @staticmethod
    def _j(v: Any) -> str:
        return json.dumps(v if v is not None else None)

    def ensure_bootstrap(self, user_id: str, domain: str = "") -> None:
        """Ensure bootstrap user + default workspace. `domain` unused (platform domain = MAIL_DOMAIN)."""
        now = utc_now()
        with self.conn() as c:
            row = c.execute(
                "SELECT user_id FROM users WHERE user_id=?", (user_id,)
            ).fetchone()
            if not row:
                c.execute(
                    "INSERT INTO users(user_id,email,verified,status,created_at,updated_at)"
                    " VALUES(?,?,1,'active',?,?)",
                    (user_id, None, now, now),
                )
            if not c.execute(
                "SELECT 1 FROM user_settings WHERE user_id=?", (user_id,)
            ).fetchone():
                d = DEFAULT_SETTINGS
                c.execute(
                    "INSERT INTO user_settings("
                    "user_id,message_retention_days,storage_quota_bytes,attachment_max_bytes,"
                    "daily_send_limit,daily_new_recipients_limit,max_inboxes,updated_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (
                        user_id,
                        d["message_retention_days"],
                        d["storage_quota_bytes"],
                        d["attachment_max_bytes"],
                        d["daily_send_limit"],
                        d["daily_new_recipients_limit"],
                        d["max_inboxes"],
                        now,
                    ),
                )
            ws = c.execute(
                "SELECT workspace_id FROM workspaces WHERE user_id=? AND name='default'",
                (user_id,),
            ).fetchone()
            if not ws:
                c.execute(
                    "INSERT INTO workspaces(workspace_id,user_id,name,created_at,updated_at)"
                    " VALUES(?,?,?,?,?)",
                    (new_id("ws"), user_id, "default", now, now),
                )
        self._relink_user(user_id)

    def _relink_user(self, user_id: str) -> None:
        with self.conn() as c:
            self._ensure_user_links(c)

    def default_workspace_id(self, user_id: str) -> str:
        with self.conn() as c:
            row = c.execute(
                "SELECT workspace_id FROM workspaces WHERE user_id=? AND name='default'",
                (user_id,),
            ).fetchone()
            if not row:
                raise RuntimeError("default workspace missing")
            return row["workspace_id"]

    # AgentMail-compatible aliases
    def default_pod_id(self, org_id: str) -> str:
        return self.default_workspace_id(org_id)

    def get_user_settings(self, user_id: str) -> dict[str, Any]:
        with self.conn() as c:
            row = c.execute(
                "SELECT * FROM user_settings WHERE user_id=?", (user_id,)
            ).fetchone()
        if not row:
            return dict(DEFAULT_SETTINGS)
        d = dict(row)
        d.pop("extra_json", None)
        return d

    def apply_plan(self, user_id: str, plan: str) -> dict[str, Any]:
        """Set users.plan and overwrite quota fields in user_settings from template.

        plan=custom keeps current settings numbers and only updates the label.
        """
        from services.plans import DEFAULT_PLAN, VALID_PLANS, plan_limits

        key = (plan or DEFAULT_PLAN).lower().strip()
        if key not in VALID_PLANS:
            raise ValueError(f"invalid plan: {plan}")
        now = utc_now()
        with self.conn() as c:
            exists = c.execute(
                "SELECT 1 FROM users WHERE user_id=?", (user_id,)
            ).fetchone()
            if not exists:
                raise KeyError("user not found")
            c.execute(
                "UPDATE users SET plan=?, updated_at=? WHERE user_id=?",
                (key, now, user_id),
            )
            if key != "custom":
                lim = plan_limits(key)
                if c.execute(
                    "SELECT 1 FROM user_settings WHERE user_id=?", (user_id,)
                ).fetchone():
                    c.execute(
                        "UPDATE user_settings SET message_retention_days=?, storage_quota_bytes=?,"
                        " attachment_max_bytes=?, daily_send_limit=?, daily_new_recipients_limit=?,"
                        " max_inboxes=?, updated_at=? WHERE user_id=?",
                        (
                            lim["message_retention_days"],
                            lim["storage_quota_bytes"],
                            lim["attachment_max_bytes"],
                            lim["daily_send_limit"],
                            lim["daily_new_recipients_limit"],
                            lim["max_inboxes"],
                            now,
                            user_id,
                        ),
                    )
                else:
                    c.execute(
                        "INSERT INTO user_settings("
                        "user_id,message_retention_days,storage_quota_bytes,attachment_max_bytes,"
                        "daily_send_limit,daily_new_recipients_limit,max_inboxes,updated_at)"
                        " VALUES(?,?,?,?,?,?,?,?)",
                        (
                            user_id,
                            lim["message_retention_days"],
                            lim["storage_quota_bytes"],
                            lim["attachment_max_bytes"],
                            lim["daily_send_limit"],
                            lim["daily_new_recipients_limit"],
                            lim["max_inboxes"],
                            now,
                        ),
                    )
        return {"plan": key, "settings": self.get_user_settings(user_id)}

    def upsert_user_link(
        self,
        *,
        user_id: str,
        link_type: str,
        target_id: str,
        workspace_id: Optional[str] = None,  # ignored; kept for call-site compat
        role: Optional[str] = None,  # ignored
    ) -> None:
        now = utc_now()
        with self.conn() as c:
            c.execute(
                "INSERT INTO user_links"
                "(link_id,user_id,link_type,target_id,status,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?)"
                " ON CONFLICT(user_id, link_type, target_id) DO UPDATE SET"
                " status='active', updated_at=excluded.updated_at",
                (
                    new_id("lnk"),
                    user_id,
                    link_type,
                    target_id,
                    "active",
                    now,
                    now,
                ),
            )

    def list_user_links(
        self, user_id: str, link_type: Optional[str] = None
    ) -> list[dict[str, Any]]:
        with self.conn() as c:
            if link_type:
                rows = c.execute(
                    "SELECT * FROM user_links WHERE user_id=? AND link_type=? AND status='active'"
                    " ORDER BY created_at",
                    (user_id, link_type),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM user_links WHERE user_id=? AND status='active' ORDER BY created_at",
                    (user_id,),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_key_by_hash(self, token_hash: str) -> Optional[dict[str, Any]]:
        with self.conn() as c:
            row = c.execute(
                "SELECT * FROM api_keys WHERE token_hash=? AND enabled=1", (token_hash,)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            # AgentMail AuthContext expects organization_id / pod_id keys.
            d["organization_id"] = d.get("user_id")
            d["pod_id"] = d.get("workspace_id")
            return d

    def create_api_key(
        self,
        *,
        name: str,
        token_hash: str,
        prefix: str,
        user_id: Optional[str] = None,
        organization_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        pod_id: Optional[str] = None,
        inbox_id: Optional[str] = None,
        permissions: Optional[dict] = None,
        expires_at: Optional[str] = None,
    ) -> dict[str, Any]:
        uid = user_id or organization_id
        if not uid:
            raise ValueError("user_id/organization_id required")
        wid = workspace_id if workspace_id is not None else pod_id
        now = utc_now()
        kid = new_id("key")
        with self.conn() as c:
            c.execute(
                "INSERT INTO api_keys(api_key_id,user_id,workspace_id,inbox_id,name,prefix,token_hash,"
                "permissions_json,expires_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    kid,
                    uid,
                    wid,
                    inbox_id,
                    name,
                    prefix,
                    token_hash,
                    self._j(permissions) if permissions is not None else None,
                    expires_at,
                    now,
                ),
            )
        return {
            "api_key_id": kid,
            "organization_id": uid,
            "prefix": prefix,
            "name": name,
            "pod_id": wid,
            "inbox_id": inbox_id,
            "permissions": permissions,
            "created_at": now,
            "expires_at": expires_at,
        }

    def list_api_keys(self, organization_id: str) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT api_key_id,prefix,name,workspace_id,inbox_id,permissions_json,created_at,expires_at "
                "FROM api_keys WHERE user_id=? ORDER BY created_at DESC",
                (organization_id,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["pod_id"] = d.pop("workspace_id", None)
            d["permissions"] = json.loads(d.pop("permissions_json") or "null")
            out.append(d)
        return out

    def bump_metric(
        self,
        event_type: str,
        *,
        organization_id=None,
        user_id=None,
        pod_id=None,
        workspace_id=None,
        inbox_id=None,
    ) -> None:
        oid = organization_id or user_id
        pid = pod_id if pod_id is not None else workspace_id
        with _metrics_lock:
            _METRICS.append(
                {
                    "organization_id": oid,
                    "pod_id": pid,
                    "inbox_id": inbox_id,
                    "event_type": event_type,
                    "created_at": utc_now(),
                }
            )

    def list_metrics(
        self,
        *,
        organization_id: Optional[str] = None,
        pod_id: Optional[str] = None,
        inbox_id: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with _metrics_lock:
            rows = list(_METRICS)
        out: list[dict[str, Any]] = []
        for r in reversed(rows):
            if organization_id and r.get("organization_id") not in (
                organization_id,
                None,
            ):
                continue
            if pod_id and r.get("pod_id") != pod_id:
                continue
            if inbox_id and (r.get("inbox_id") or "").lower() != inbox_id.lower():
                continue
            out.append(r)
            if len(out) >= limit:
                break
        return out

    def metrics_counts(
        self,
        *,
        organization_id: Optional[str] = None,
        pod_id: Optional[str] = None,
        inbox_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        for r in self.list_metrics(
            organization_id=organization_id,
            pod_id=pod_id,
            inbox_id=inbox_id,
            limit=10_000,
        ):
            et = r["event_type"]
            counts[et] = counts.get(et, 0) + 1
        return [{"event_type": k, "count": v} for k, v in sorted(counts.items())]

    def check_send_quota(
        self, inbox_id: str, recipients: list[str], daily_limit: int, new_limit: int
    ) -> None:
        """Raise QuotaError if one more send with these recipients would exceed limits."""
        from services.inbox_quota import org_quota_bucket

        day = quota_day()
        with self.conn() as c:
            inbox = c.execute(
                "SELECT user_id FROM inboxes WHERE inbox_id=? COLLATE NOCASE",
                (inbox_id,),
            ).fetchone()
            if not inbox:
                raise QuotaError("not_found", "inbox not found")
            user_bucket = org_quota_bucket(inbox["user_id"])

            row = c.execute(
                "SELECT sent,new_recipients FROM quota_state WHERE inbox_id=? AND kind='day' AND key=?",
                (inbox_id, day),
            ).fetchone()
            sent = int(row["sent"] or 0) if row else 0
            if sent + 1 > daily_limit:
                raise QuotaError("rate_limited", "daily send limit exceeded")

            org_day = c.execute(
                "SELECT sent,new_recipients FROM quota_state WHERE inbox_id=? AND kind='day' AND key=?",
                (user_bucket, day),
            ).fetchone()
            new_used = int(org_day["new_recipients"] or 0) if org_day else 0
            new_count = 0
            for r in recipients:
                exists = c.execute(
                    "SELECT 1 FROM quota_state WHERE inbox_id=? AND kind='recipient' AND key=?",
                    (user_bucket, r.lower()),
                ).fetchone()
                if not exists:
                    new_count += 1
            if new_used + new_count > new_limit:
                raise QuotaError(
                    "new_recipients_limited", "daily new recipients limit exceeded"
                )

    def consume_send_quota(
        self, inbox_id: str, recipients: list[str], daily_limit: int, new_limit: int
    ) -> None:
        """Enforce per-inbox daily send + account-level daily new recipients."""
        from services.inbox_quota import org_quota_bucket

        day = quota_day()
        with self.conn() as c:
            inbox = c.execute(
                "SELECT user_id FROM inboxes WHERE inbox_id=? COLLATE NOCASE",
                (inbox_id,),
            ).fetchone()
            if not inbox:
                raise QuotaError("not_found", "inbox not found")
            user_bucket = org_quota_bucket(inbox["user_id"])

            row = c.execute(
                "SELECT sent,new_recipients FROM quota_state WHERE inbox_id=? AND kind='day' AND key=?",
                (inbox_id, day),
            ).fetchone()
            sent = int(row["sent"] or 0) if row else 0
            if sent + 1 > daily_limit:
                raise QuotaError("rate_limited", "daily send limit exceeded")

            org_day = c.execute(
                "SELECT sent,new_recipients FROM quota_state WHERE inbox_id=? AND kind='day' AND key=?",
                (user_bucket, day),
            ).fetchone()
            new_used = int(org_day["new_recipients"] or 0) if org_day else 0
            new_count = 0
            for r in recipients:
                exists = c.execute(
                    "SELECT 1 FROM quota_state WHERE inbox_id=? AND kind='recipient' AND key=?",
                    (user_bucket, r.lower()),
                ).fetchone()
                if not exists:
                    new_count += 1
            if new_used + new_count > new_limit:
                raise QuotaError(
                    "new_recipients_limited", "daily new recipients limit exceeded"
                )

            if row:
                c.execute(
                    "UPDATE quota_state SET sent=sent+1 WHERE inbox_id=? AND kind='day' AND key=?",
                    (inbox_id, day),
                )
            else:
                c.execute(
                    "INSERT INTO quota_state(inbox_id,kind,key,sent,new_recipients)"
                    " VALUES(?,?,?,1,0)",
                    (inbox_id, "day", day),
                )
            if org_day:
                c.execute(
                    "UPDATE quota_state SET new_recipients=new_recipients+?"
                    " WHERE inbox_id=? AND kind='day' AND key=?",
                    (new_count, user_bucket, day),
                )
            else:
                c.execute(
                    "INSERT INTO quota_state(inbox_id,kind,key,sent,new_recipients)"
                    " VALUES(?,?,?,0,?)",
                    (user_bucket, "day", day, new_count),
                )
            for r in recipients:
                c.execute(
                    "INSERT OR IGNORE INTO quota_state"
                    "(inbox_id,kind,key,sent,new_recipients,first_seen_day)"
                    " VALUES(?,?,?,0,0,?)",
                    (user_bucket, "recipient", r.lower(), day),
                )
            awarded_user_id = inbox["user_id"]
        try:
            from services.contacts import upsert_seen_for_inbox

            upsert_seen_for_inbox(self, inbox_id, list(recipients))
        except Exception:
            pass
        try:
            from services.points import award_daily_send_point

            award_daily_send_point(self, awarded_user_id)
        except Exception:
            pass

    def get_day_quota(self, inbox_id: str) -> tuple[int, int]:
        """Return (sent_for_inbox, new_recipients_for_account)."""
        from services.inbox_quota import org_quota_bucket

        day = quota_day()
        with self.conn() as c:
            row = c.execute(
                "SELECT sent FROM quota_state WHERE inbox_id=? AND kind='day' AND key=?",
                (inbox_id, day),
            ).fetchone()
            inbox = c.execute(
                "SELECT user_id FROM inboxes WHERE inbox_id=? COLLATE NOCASE",
                (inbox_id,),
            ).fetchone()
            new_used = 0
            if inbox:
                org_day = c.execute(
                    "SELECT new_recipients FROM quota_state"
                    " WHERE inbox_id=? AND kind='day' AND key=?",
                    (org_quota_bucket(inbox["user_id"]), day),
                ).fetchone()
                new_used = int(org_day["new_recipients"] or 0) if org_day else 0
        return (int(row["sent"] or 0) if row else 0), new_used

    def set_inbox_secret(self, inbox_id: str, password: str) -> None:
        now = utc_now()
        with self.conn() as c:
            c.execute(
                "UPDATE inboxes SET password=?, updated_at=? WHERE inbox_id=? COLLATE NOCASE",
                (password, now, inbox_id),
            )

    def get_inbox_secret(self, inbox_id: str) -> Optional[str]:
        with self.conn() as c:
            row = c.execute(
                "SELECT password FROM inboxes WHERE inbox_id=? COLLATE NOCASE",
                (inbox_id,),
            ).fetchone()
            return row["password"] if row and row["password"] else None


class QuotaError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)
