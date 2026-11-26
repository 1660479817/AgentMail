"""Org-level hybrid address book: auto from mail history + manual CRUD + groups."""

from __future__ import annotations

from typing import Any, Optional

from config import MAIL_DOMAIN
from db import Store
from errors import raise_error
from services.mail_policy import (
    is_reserved_email_domain,
    normalize_recipient,
    recipient_error_message,
    validate_recipient,
)
from timeutil import new_id, utc_now

_SYSTEM_LOCALS = {"noreply", "no-reply", "mailer-daemon", "postmaster"}


def _norm_email(raw: str) -> Optional[str]:
    if not raw:
        return None
    s = raw.strip()
    # "Name <addr@x>" → addr@x
    if "<" in s and ">" in s:
        inner = s[s.rfind("<") + 1 : s.rfind(">")].strip()
        if inner:
            s = inner
    s = normalize_recipient(s).lower()
    # Auto-ingest: syntax + reserved domain only (no MX — too heavy on every mail event)
    if validate_recipient(s, check_deliverability=False) is not None:
        return None
    return s


def _parse_display_name(raw: str) -> Optional[str]:
    if not raw or "<" not in raw:
        return None
    name = raw[: raw.rfind("<")].strip().strip('"').strip()
    return name[:64] if name else None


def _skip_address(email: str) -> bool:
    """Skip for auto-ingest."""
    local, _, domain = email.partition("@")
    if domain == MAIL_DOMAIN.lower():
        return True
    if local in _SYSTEM_LOCALS:
        return True
    if is_reserved_email_domain(domain):
        return True
    return False


def assert_manual_contact_email(raw: str) -> str:
    """Validate + normalize email for manual add/edit. Raises on failure."""
    s = (raw or "").strip()
    if "<" in s and ">" in s:
        inner = s[s.rfind("<") + 1 : s.rfind(">")].strip()
        if inner:
            s = inner
    s = normalize_recipient(s).lower()

    code = validate_recipient(s, check_deliverability=True)
    if code == "invalid_recipient":
        raise_error(
            422,
            "validation_error",
            recipient_error_message(code),
            code="invalid_email_format",
            fix="Use a normal address like you@company.com",
        )
    if code == "reserved_email_domain":
        raise_error(
            422,
            "validation_error",
            "该域名是保留/测试域名，不能作为联系人",
            code="reserved_email_domain",
            fix="Use a real deliverable mailbox domain",
        )
    if code == "email_domain_undeliverable":
        raise_error(
            422,
            "validation_error",
            recipient_error_message(code),
            code="email_domain_undeliverable",
            fix="Check the domain spelling, or use another mailbox",
        )
    if code:
        raise_error(
            422,
            "validation_error",
            recipient_error_message(code),
            code=code,
        )

    local, _, domain = s.partition("@")
    if domain == MAIL_DOMAIN.lower():
        raise_error(
            422,
            "validation_error",
            f"不能添加 @{MAIL_DOMAIN} 平台地址为联系人",
            code="platform_email_not_allowed",
        )
    if local in _SYSTEM_LOCALS:
        raise_error(
            422,
            "validation_error",
            "不能添加系统地址（如 noreply）为联系人",
            code="system_email_not_allowed",
        )
    return s


def upsert_seen(
    store: Store,
    user_id: str,
    email_raw: str,
    *,
    display_name: Optional[str] = None,
    when: Optional[str] = None,
) -> None:
    """Insert or refresh last_seen for an address. Does not un-hide deleted contacts."""
    email = _norm_email(email_raw)
    if not email or _skip_address(email):
        return
    now = when or utc_now()
    name = (display_name or _parse_display_name(email_raw) or "").strip() or None
    if name and len(name) > 64:
        name = name[:64]
    with store.conn() as c:
        row = c.execute(
            "SELECT contact_id, display_name, hidden FROM contacts"
            " WHERE user_id=? AND email=? COLLATE NOCASE",
            (user_id, email),
        ).fetchone()
        if row:
            if int(row["hidden"] or 0):
                return
            # Only fill empty display_name from auto signal
            new_name = row["display_name"] or name
            c.execute(
                "UPDATE contacts SET last_seen_at=?, display_name=?, updated_at=?"
                " WHERE contact_id=?",
                (now, new_name, now, row["contact_id"]),
            )
            return
        cid = new_id("ct")
        c.execute(
            "INSERT INTO contacts(contact_id,user_id,email,display_name,note,source,"
            "first_seen_at,last_seen_at,hidden,created_at,updated_at)"
            " VALUES(?,?,?,?,NULL,'auto',?,?,0,?,?)",
            (cid, user_id, email, name, now, now, now, now),
        )


def upsert_seen_for_inbox(
    store: Store,
    inbox_id: str,
    emails: list[str],
    *,
    when: Optional[str] = None,
) -> None:
    with store.conn() as c:
        row = c.execute(
            "SELECT user_id FROM inboxes WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()
    if not row:
        return
    for e in emails:
        upsert_seen(store, row["user_id"], e, when=when)


def reconcile_org(store: Store, user_id: str, *, limit: int = 500) -> int:
    """Seed contacts from quota_state recipients + recent message parties. Idempotent."""
    added = 0
    with store.conn() as c:
        inbox_ids = [
            r["inbox_id"]
            for r in c.execute(
                "SELECT inbox_id FROM inboxes WHERE user_id=?", (user_id,)
            ).fetchall()
        ]
    if not inbox_ids:
        return 0
    placeholders = ",".join("?" * len(inbox_ids))
    with store.conn() as c:
        recipients = c.execute(
            f"SELECT key FROM quota_state WHERE kind='recipient'"
            f" AND inbox_id IN ({placeholders}) LIMIT ?",
            (*inbox_ids, limit),
        ).fetchall()
        msgs = c.execute(
            f"SELECT from_addr, to_json FROM messages"
            f" WHERE inbox_id IN ({placeholders})"
            f" ORDER BY timestamp DESC LIMIT ?",
            (*inbox_ids, min(limit, 200)),
        ).fetchall()
    for r in recipients:
        before = _contact_exists_visible(store, user_id, r["key"])
        upsert_seen(store, user_id, r["key"])
        if not before and _contact_exists_visible(store, user_id, r["key"]):
            added += 1
    import json as _json

    for m in msgs:
        upsert_seen(store, user_id, m["from_addr"] or "")
        try:
            tos = _json.loads(m["to_json"] or "[]") or []
        except Exception:
            tos = []
        for t in tos:
            upsert_seen(store, user_id, str(t))
    return added


def _contact_exists_visible(store: Store, user_id: str, email: str) -> bool:
    email = _norm_email(email) or ""
    if not email:
        return False
    with store.conn() as c:
        row = c.execute(
            "SELECT 1 FROM contacts WHERE user_id=? AND email=? COLLATE NOCASE AND hidden=0",
            (user_id, email),
        ).fetchone()
    return bool(row)


def _group_ids_for(store: Store, contact_id: str) -> list[str]:
    with store.conn() as c:
        rows = c.execute(
            "SELECT group_id FROM contact_group_members WHERE contact_id=?",
            (contact_id,),
        ).fetchall()
    return [r["group_id"] for r in rows]


def _contact_out(row, group_ids: Optional[list[str]] = None) -> dict[str, Any]:
    return {
        "contact_id": row["contact_id"],
        "email": row["email"],
        "display_name": row["display_name"],
        "note": row["note"] or "",
        "source": row["source"],
        "group_ids": group_ids if group_ids is not None else [],
        "first_seen_at": row["first_seen_at"],
        "last_seen_at": row["last_seen_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _group_out(row, *, member_count: int = 0) -> dict[str, Any]:
    return {
        "group_id": row["group_id"],
        "name": row["name"],
        "sort_order": int(row["sort_order"] or 0),
        "member_count": member_count,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_groups(store: Store, user_id: str) -> list[dict[str, Any]]:
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM contact_groups WHERE user_id=? ORDER BY sort_order ASC, created_at ASC",
            (user_id,),
        ).fetchall()
        out = []
        for r in rows:
            n = c.execute(
                "SELECT COUNT(*) AS n FROM contact_group_members m"
                " JOIN contacts c ON c.contact_id=m.contact_id"
                " WHERE m.group_id=? AND c.hidden=0",
                (r["group_id"],),
            ).fetchone()["n"]
            out.append(_group_out(r, member_count=int(n or 0)))
    return out


def create_group(store: Store, user_id: str, name: str) -> dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise_error(422, "validation_error", "group name required", code="validation_error")
    if len(name) > 40:
        raise_error(422, "validation_error", "group name max 40 characters", code="validation_error")
    now = utc_now()
    gid = new_id("cg")
    with store.conn() as c:
        mx = c.execute(
            "SELECT COALESCE(MAX(sort_order),0) AS m FROM contact_groups WHERE user_id=?",
            (user_id,),
        ).fetchone()["m"]
        c.execute(
            "INSERT INTO contact_groups(group_id,user_id,name,sort_order,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?)",
            (gid, user_id, name, int(mx or 0) + 1, now, now),
        )
        row = c.execute(
            "SELECT * FROM contact_groups WHERE group_id=?", (gid,)
        ).fetchone()
    return _group_out(row, member_count=0)


def update_group(
    store: Store,
    user_id: str,
    group_id: str,
    *,
    name: Optional[str] = None,
    sort_order: Optional[int] = None,
) -> dict[str, Any]:
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM contact_groups WHERE group_id=? AND user_id=?",
            (group_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "group not found", code="group_not_found")
        new_name = row["name"]
        if name is not None:
            new_name = name.strip()
            if not new_name:
                raise_error(422, "validation_error", "group name required", code="validation_error")
            if len(new_name) > 40:
                raise_error(
                    422, "validation_error", "group name max 40 characters", code="validation_error"
                )
        new_sort = row["sort_order"] if sort_order is None else int(sort_order)
        now = utc_now()
        c.execute(
            "UPDATE contact_groups SET name=?, sort_order=?, updated_at=? WHERE group_id=?",
            (new_name, new_sort, now, group_id),
        )
        row = c.execute(
            "SELECT * FROM contact_groups WHERE group_id=?", (group_id,)
        ).fetchone()
        n = c.execute(
            "SELECT COUNT(*) AS n FROM contact_group_members m"
            " JOIN contacts c ON c.contact_id=m.contact_id"
            " WHERE m.group_id=? AND c.hidden=0",
            (group_id,),
        ).fetchone()["n"]
    return _group_out(row, member_count=int(n or 0))


def delete_group(store: Store, user_id: str, group_id: str) -> None:
    with store.conn() as c:
        row = c.execute(
            "SELECT group_id FROM contact_groups WHERE group_id=? AND user_id=?",
            (group_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "group not found", code="group_not_found")
        c.execute("DELETE FROM contact_group_members WHERE group_id=?", (group_id,))
        c.execute("DELETE FROM contact_groups WHERE group_id=?", (group_id,))


def list_contacts(
    store: Store,
    user_id: str,
    *,
    group_id: Optional[str] = None,
    ungrouped: bool = False,
    q: Optional[str] = None,
    reconcile: bool = True,
) -> dict[str, Any]:
    if reconcile:
        try:
            reconcile_org(store, user_id)
        except Exception:
            pass
    groups = list_groups(store, user_id)
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM contacts WHERE user_id=? AND hidden=0"
            " ORDER BY COALESCE(display_name, email) COLLATE NOCASE ASC",
            (user_id,),
        ).fetchall()
        membership: dict[str, list[str]] = {}
        for m in c.execute(
            "SELECT m.contact_id, m.group_id FROM contact_group_members m"
            " JOIN contacts c ON c.contact_id=m.contact_id"
            " WHERE c.user_id=? AND c.hidden=0",
            (user_id,),
        ).fetchall():
            membership.setdefault(m["contact_id"], []).append(m["group_id"])

    qn = (q or "").strip().lower()
    items = []
    for r in rows:
        gids = membership.get(r["contact_id"], [])
        if group_id:
            if group_id not in gids:
                continue
        elif ungrouped:
            if gids:
                continue
        if qn:
            hay = f"{r['email']} {r['display_name'] or ''} {r['note'] or ''}".lower()
            if qn not in hay:
                continue
        items.append(_contact_out(r, gids))

    ungrouped_count = sum(
        1
        for r in rows
        if not membership.get(r["contact_id"])
    )
    return {
        "count": len(items),
        "total": len(rows),
        "ungrouped_count": ungrouped_count,
        "groups": groups,
        "contacts": items,
    }


def _set_groups(store: Store, user_id: str, contact_id: str, group_ids: list[str]) -> None:
    with store.conn() as c:
        valid = set()
        for gid in group_ids:
            if not gid:
                continue
            g = c.execute(
                "SELECT group_id FROM contact_groups WHERE group_id=? AND user_id=?",
                (gid, user_id),
            ).fetchone()
            if not g:
                raise_error(404, "not_found", f"group not found: {gid}", code="group_not_found")
            valid.add(gid)
        c.execute("DELETE FROM contact_group_members WHERE contact_id=?", (contact_id,))
        for gid in valid:
            c.execute(
                "INSERT OR IGNORE INTO contact_group_members(group_id, contact_id) VALUES(?,?)",
                (gid, contact_id),
            )


def create_contact(
    store: Store,
    user_id: str,
    *,
    email: str,
    display_name: Optional[str] = None,
    note: Optional[str] = None,
    group_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    email_n = assert_manual_contact_email(email)
    name = (display_name or "").strip() or None
    if name and len(name) > 64:
        raise_error(422, "validation_error", "display_name max 64", code="validation_error")
    note_s = (note or "").strip()
    if len(note_s) > 200:
        raise_error(422, "validation_error", "note max 200 characters", code="validation_error")
    now = utc_now()
    with store.conn() as c:
        existing = c.execute(
            "SELECT * FROM contacts WHERE user_id=? AND email=? COLLATE NOCASE",
            (user_id, email_n),
        ).fetchone()
        if existing and not int(existing["hidden"] or 0):
            raise_error(409, "conflict", "该联系人已存在", code="contact_exists")
        if existing:
            c.execute(
                "UPDATE contacts SET display_name=?, note=?, source='manual', hidden=0,"
                " edited_at=?, updated_at=?, last_seen_at=? WHERE contact_id=?",
                (
                    name or existing["display_name"],
                    note_s or None,
                    now,
                    now,
                    now,
                    existing["contact_id"],
                ),
            )
            cid = existing["contact_id"]
        else:
            cid = new_id("ct")
            c.execute(
                "INSERT INTO contacts(contact_id,user_id,email,display_name,note,source,"
                "first_seen_at,last_seen_at,hidden,edited_at,created_at,updated_at)"
                " VALUES(?,?,?,?,?,'manual',?,?,0,?,?,?)",
                (cid, user_id, email_n, name, note_s or None, now, now, now, now, now),
            )
    if group_ids is not None:
        _set_groups(store, user_id, cid, group_ids)
    with store.conn() as c:
        row = c.execute("SELECT * FROM contacts WHERE contact_id=?", (cid,)).fetchone()
    return _contact_out(row, _group_ids_for(store, cid))


def update_contact(
    store: Store,
    user_id: str,
    contact_id: str,
    *,
    display_name: Optional[str] = None,
    note: Optional[str] = None,
    group_ids: Optional[list[str]] = None,
    email: Optional[str] = None,
) -> dict[str, Any]:
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM contacts WHERE contact_id=? AND user_id=? AND hidden=0",
            (contact_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        new_email = row["email"]
        if email is not None:
            email_n = assert_manual_contact_email(email)
            clash = c.execute(
                "SELECT contact_id FROM contacts WHERE user_id=? AND email=? COLLATE NOCASE"
                " AND contact_id!=?",
                (user_id, email_n, contact_id),
            ).fetchone()
            if clash and not int(
                c.execute(
                    "SELECT hidden FROM contacts WHERE contact_id=?", (clash["contact_id"],)
                ).fetchone()["hidden"]
                or 0
            ):
                raise_error(409, "conflict", "该邮箱已被其他联系人使用", code="contact_exists")
            new_email = email_n
        new_name = row["display_name"] if display_name is None else (display_name.strip() or None)
        if new_name and len(new_name) > 64:
            raise_error(422, "validation_error", "display_name max 64", code="validation_error")
        new_note = row["note"] if note is None else (note.strip() or None)
        if new_note and len(new_note) > 200:
            raise_error(422, "validation_error", "note max 200 characters", code="validation_error")
        now = utc_now()
        c.execute(
            "UPDATE contacts SET email=?, display_name=?, note=?, edited_at=?, updated_at=?"
            " WHERE contact_id=?",
            (new_email, new_name, new_note, now, now, contact_id),
        )
    if group_ids is not None:
        _set_groups(store, user_id, contact_id, group_ids)
    with store.conn() as c:
        row = c.execute("SELECT * FROM contacts WHERE contact_id=?", (contact_id,)).fetchone()
    return _contact_out(row, _group_ids_for(store, contact_id))


def hide_contact(store: Store, user_id: str, contact_id: str) -> None:
    with store.conn() as c:
        row = c.execute(
            "SELECT contact_id FROM contacts WHERE contact_id=? AND user_id=? AND hidden=0",
            (contact_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        now = utc_now()
        c.execute(
            "UPDATE contacts SET hidden=1, updated_at=? WHERE contact_id=?",
            (now, contact_id),
        )
        c.execute("DELETE FROM contact_group_members WHERE contact_id=?", (contact_id,))
