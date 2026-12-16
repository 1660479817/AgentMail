"""Per-inbox address book: auto from mail history + manual CRUD + groups."""

from __future__ import annotations

import csv
import io
import json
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

_PROFILE_COLS = (
    "display_name",
    "given_name",
    "family_name",
    "middle_name",
    "nickname",
    "organization",
    "department",
    "job_title",
    "relation",
    "note",
    "agent_context",
    "preferred_locale",
    "timezone",
    "formality",
)


def _norm_email(raw: str) -> Optional[str]:
    if not raw:
        return None
    s = raw.strip()
    if "<" in s and ">" in s:
        inner = s[s.rfind("<") + 1 : s.rfind(">")].strip()
        if inner:
            s = inner
    s = normalize_recipient(s).lower()
    if validate_recipient(s, check_deliverability=False) is not None:
        return None
    return s


def _parse_display_name(raw: str) -> Optional[str]:
    if not raw or "<" not in raw:
        return None
    name = raw[: raw.rfind("<")].strip().strip('"').strip()
    return name[:64] if name else None


def _skip_address(email: str) -> bool:
    local, _, domain = email.partition("@")
    if domain == MAIL_DOMAIN.lower():
        return True
    if local in _SYSTEM_LOCALS:
        return True
    if is_reserved_email_domain(domain):
        return True
    return False


def assert_manual_contact_email(raw: str) -> str:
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


def assert_inbox_owned(store: Store, user_id: str, inbox_id: str) -> str:
    iid = (inbox_id or "").strip()
    if not iid:
        raise_error(
            422,
            "validation_error",
            "inbox_id required",
            code="inbox_id_required",
        )
    with store.conn() as c:
        row = c.execute(
            "SELECT inbox_id FROM inboxes WHERE inbox_id=? COLLATE NOCASE AND user_id=?",
            (iid, user_id),
        ).fetchone()
    if not row:
        raise_error(404, "not_found", "inbox not found", code="inbox_not_found")
    return row["inbox_id"]


def upsert_seen(
    store: Store,
    user_id: str,
    email_raw: str,
    *,
    inbox_id: str,
    display_name: Optional[str] = None,
    when: Optional[str] = None,
) -> None:
    """Insert or refresh last_seen for an address under one inbox."""
    email = _norm_email(email_raw)
    if not email or _skip_address(email):
        return
    iid = assert_inbox_owned(store, user_id, inbox_id)
    now = when or utc_now()
    name = (display_name or _parse_display_name(email_raw) or "").strip() or None
    if name and len(name) > 64:
        name = name[:64]
    with store.conn() as c:
        row = c.execute(
            "SELECT contact_id, display_name, hidden FROM contacts"
            " WHERE inbox_id=? COLLATE NOCASE AND email=? COLLATE NOCASE",
            (iid, email),
        ).fetchone()
        if row:
            if int(row["hidden"] or 0):
                return
            new_name = row["display_name"] or name
            c.execute(
                "UPDATE contacts SET last_seen_at=?, display_name=?, updated_at=?"
                " WHERE contact_id=?",
                (now, new_name, now, row["contact_id"]),
            )
            return
        cid = new_id("ct")
        c.execute(
            "INSERT INTO contacts(contact_id,user_id,inbox_id,email,display_name,note,source,"
            "first_seen_at,last_seen_at,hidden,created_at,updated_at)"
            " VALUES(?,?,?,?,?,NULL,'auto',?,?,0,?,?)",
            (cid, user_id, iid, email, name, now, now, now, now),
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
            "SELECT user_id, inbox_id FROM inboxes WHERE inbox_id=? COLLATE NOCASE",
            (inbox_id,),
        ).fetchone()
    if not row:
        return
    for e in emails:
        upsert_seen(store, row["user_id"], e, inbox_id=row["inbox_id"], when=when)


def reconcile_inbox(store: Store, user_id: str, inbox_id: str, *, limit: int = 500) -> int:
    """Seed contacts for one inbox from quota recipients + recent messages."""
    iid = assert_inbox_owned(store, user_id, inbox_id)
    added = 0
    with store.conn() as c:
        recipients = c.execute(
            "SELECT key FROM quota_state WHERE kind='recipient' AND inbox_id=? LIMIT ?",
            (iid, limit),
        ).fetchall()
        msgs = c.execute(
            "SELECT from_addr, to_json FROM messages WHERE inbox_id=?"
            " ORDER BY timestamp DESC LIMIT ?",
            (iid, min(limit, 200)),
        ).fetchall()
    for r in recipients:
        before = _contact_exists_visible(store, iid, r["key"])
        upsert_seen(store, user_id, r["key"], inbox_id=iid)
        if not before and _contact_exists_visible(store, iid, r["key"]):
            added += 1
    for m in msgs:
        upsert_seen(store, user_id, m["from_addr"] or "", inbox_id=iid)
        try:
            tos = json.loads(m["to_json"] or "[]") or []
        except Exception:
            tos = []
        for t in tos:
            upsert_seen(store, user_id, str(t), inbox_id=iid)
    return added


def reconcile_org(store: Store, user_id: str, *, limit: int = 500) -> int:
    """Legacy helper: reconcile every inbox under the account."""
    with store.conn() as c:
        inbox_ids = [
            r["inbox_id"]
            for r in c.execute(
                "SELECT inbox_id FROM inboxes WHERE user_id=?", (user_id,)
            ).fetchall()
        ]
    total = 0
    for iid in inbox_ids:
        total += reconcile_inbox(store, user_id, iid, limit=limit)
    return total


def _contact_exists_visible(store: Store, inbox_id: str, email: str) -> bool:
    email = _norm_email(email) or ""
    if not email:
        return False
    with store.conn() as c:
        row = c.execute(
            "SELECT 1 FROM contacts WHERE inbox_id=? COLLATE NOCASE"
            " AND email=? COLLATE NOCASE AND hidden=0",
            (inbox_id, email),
        ).fetchone()
    return bool(row)


def _group_ids_for(store: Store, contact_id: str) -> list[str]:
    with store.conn() as c:
        rows = c.execute(
            "SELECT group_id FROM contact_group_members WHERE contact_id=?",
            (contact_id,),
        ).fetchall()
    return [r["group_id"] for r in rows]


def _tag_ids_for(store: Store, contact_id: str) -> list[str]:
    with store.conn() as c:
        if not _table_has(store, "contact_tag_members"):
            return []
        rows = c.execute(
            "SELECT tag_id FROM contact_tag_members WHERE contact_id=?",
            (contact_id,),
        ).fetchall()
    return [r["tag_id"] for r in rows]


def _table_has(store: Store, table: str) -> bool:
    with store.conn() as c:
        return (
            c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            is not None
        )


def _handles_for(store: Store, contact_id: str) -> list[dict[str, Any]]:
    if not _table_has(store, "contact_handles"):
        return []
    with store.conn() as c:
        rows = c.execute(
            "SELECT handle_id, type, value, label, is_primary FROM contact_handles"
            " WHERE contact_id=? ORDER BY is_primary DESC, created_at ASC",
            (contact_id,),
        ).fetchall()
    return [
        {
            "handle_id": r["handle_id"],
            "type": r["type"],
            "value": r["value"],
            "label": r["label"] or "",
            "is_primary": bool(r["is_primary"]),
        }
        for r in rows
    ]


def _contact_out(store: Store, row, group_ids: Optional[list[str]] = None) -> dict[str, Any]:
    keys = set(row.keys()) if hasattr(row, "keys") else set()
    gids = group_ids if group_ids is not None else _group_ids_for(store, row["contact_id"])
    out: dict[str, Any] = {
        "contact_id": row["contact_id"],
        "inbox_id": row["inbox_id"] if "inbox_id" in keys else None,
        "email": row["email"],
        "display_name": row["display_name"],
        "note": (row["note"] if "note" in keys else None) or "",
        "source": row["source"],
        "group_ids": gids,
        "tag_ids": _tag_ids_for(store, row["contact_id"]),
        "handles": _handles_for(store, row["contact_id"]),
        "first_seen_at": row["first_seen_at"],
        "last_seen_at": row["last_seen_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    for col in (
        "organization",
        "department",
        "job_title",
        "relation",
        "agent_context",
        "given_name",
        "family_name",
        "nickname",
        "preferred_locale",
        "timezone",
        "formality",
        "last_direction",
        "last_message_at",
    ):
        if col in keys:
            out[col] = row[col]
    if "starred" in keys:
        out["starred"] = bool(row["starred"])
    if "do_not_contact" in keys:
        out["do_not_contact"] = bool(row["do_not_contact"])
    if "message_count" in keys:
        out["message_count"] = int(row["message_count"] or 0)
    if not out["handles"] and out["email"]:
        out["handles"] = [
            {
                "handle_id": "",
                "type": "email",
                "value": out["email"],
                "label": "work",
                "is_primary": True,
            }
        ]
    return out


def _group_out(row, *, member_count: int = 0) -> dict[str, Any]:
    keys = set(row.keys()) if hasattr(row, "keys") else set()
    return {
        "group_id": row["group_id"],
        "inbox_id": row["inbox_id"] if "inbox_id" in keys else None,
        "name": row["name"],
        "sort_order": int(row["sort_order"] or 0),
        "member_count": member_count,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_groups(store: Store, user_id: str, inbox_id: str) -> list[dict[str, Any]]:
    iid = assert_inbox_owned(store, user_id, inbox_id)
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM contact_groups WHERE inbox_id=? COLLATE NOCASE"
            " ORDER BY sort_order ASC, created_at ASC",
            (iid,),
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


def create_group(store: Store, user_id: str, inbox_id: str, name: str) -> dict[str, Any]:
    iid = assert_inbox_owned(store, user_id, inbox_id)
    name = (name or "").strip()
    if not name:
        raise_error(422, "validation_error", "group name required", code="validation_error")
    if len(name) > 40:
        raise_error(422, "validation_error", "group name max 40 characters", code="validation_error")
    now = utc_now()
    gid = new_id("cg")
    with store.conn() as c:
        mx = c.execute(
            "SELECT COALESCE(MAX(sort_order),0) AS m FROM contact_groups"
            " WHERE inbox_id=? COLLATE NOCASE",
            (iid,),
        ).fetchone()["m"]
        c.execute(
            "INSERT INTO contact_groups(group_id,user_id,inbox_id,name,sort_order,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (gid, user_id, iid, name, int(mx or 0) + 1, now, now),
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
    inbox_id: Optional[str] = None,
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
        if inbox_id and row["inbox_id"].lower() != inbox_id.lower():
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


def delete_group(
    store: Store, user_id: str, group_id: str, *, inbox_id: Optional[str] = None
) -> None:
    with store.conn() as c:
        row = c.execute(
            "SELECT group_id, inbox_id FROM contact_groups WHERE group_id=? AND user_id=?",
            (group_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "group not found", code="group_not_found")
        if inbox_id and row["inbox_id"].lower() != inbox_id.lower():
            raise_error(404, "not_found", "group not found", code="group_not_found")
        c.execute("DELETE FROM contact_group_members WHERE group_id=?", (group_id,))
        c.execute("DELETE FROM contact_groups WHERE group_id=?", (group_id,))


def list_tags(store: Store, user_id: str, inbox_id: Optional[str] = None) -> list[dict[str, Any]]:
    del inbox_id  # tags remain account-light; unused in UI primarily
    if not _table_has(store, "contact_tags"):
        return []
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM contact_tags WHERE user_id=? ORDER BY name COLLATE NOCASE ASC",
            (user_id,),
        ).fetchall()
    return [
        {
            "tag_id": r["tag_id"],
            "name": r["name"],
            "color": r["color"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def create_tag(
    store: Store, user_id: str, name: str, *, color: Optional[str] = None
) -> dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise_error(422, "validation_error", "tag name required", code="validation_error")
    now = utc_now()
    tid = new_id("tg")
    with store.conn() as c:
        c.execute(
            "INSERT INTO contact_tags(tag_id,user_id,name,color,created_at) VALUES(?,?,?,?,?)",
            (tid, user_id, name, color, now),
        )
        row = c.execute("SELECT * FROM contact_tags WHERE tag_id=?", (tid,)).fetchone()
    return {
        "tag_id": row["tag_id"],
        "name": row["name"],
        "color": row["color"],
        "created_at": row["created_at"],
    }


def delete_tag(store: Store, user_id: str, tag_id: str) -> None:
    with store.conn() as c:
        row = c.execute(
            "SELECT tag_id FROM contact_tags WHERE tag_id=? AND user_id=?",
            (tag_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "tag not found", code="tag_not_found")
        c.execute("DELETE FROM contact_tag_members WHERE tag_id=?", (tag_id,))
        c.execute("DELETE FROM contact_tags WHERE tag_id=?", (tag_id,))


def list_contacts(
    store: Store,
    user_id: str,
    *,
    inbox_id: str,
    group_id: Optional[str] = None,
    tag_id: Optional[str] = None,
    ungrouped: bool = False,
    starred: bool = False,
    do_not_contact: Optional[bool] = None,
    q: Optional[str] = None,
    reconcile: bool = True,
) -> dict[str, Any]:
    iid = assert_inbox_owned(store, user_id, inbox_id)
    if reconcile:
        try:
            reconcile_inbox(store, user_id, iid)
        except Exception:
            pass
    groups = list_groups(store, user_id, iid)
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM contacts WHERE inbox_id=? COLLATE NOCASE AND hidden=0"
            " ORDER BY COALESCE(display_name, email) COLLATE NOCASE ASC",
            (iid,),
        ).fetchall()
        membership: dict[str, list[str]] = {}
        for m in c.execute(
            "SELECT m.contact_id, m.group_id FROM contact_group_members m"
            " JOIN contacts c ON c.contact_id=m.contact_id"
            " WHERE c.inbox_id=? COLLATE NOCASE AND c.hidden=0",
            (iid,),
        ).fetchall():
            membership.setdefault(m["contact_id"], []).append(m["group_id"])

    qn = (q or "").strip().lower()
    items = []
    for r in rows:
        keys = set(r.keys())
        gids = membership.get(r["contact_id"], [])
        if group_id and group_id not in gids:
            continue
        if ungrouped and gids:
            continue
        if starred and not (keys and r["starred"] if "starred" in keys else False):
            continue
        if do_not_contact is not None:
            flag = bool(r["do_not_contact"]) if "do_not_contact" in keys else False
            if flag != do_not_contact:
                continue
        if tag_id:
            if tag_id not in _tag_ids_for(store, r["contact_id"]):
                continue
        if qn:
            hay = (
                f"{r['email']} {r['display_name'] or ''} {r['note'] or ''} "
                f"{r['organization'] if 'organization' in keys else ''} "
                f"{r['job_title'] if 'job_title' in keys else ''}"
            ).lower()
            if qn not in hay:
                continue
        items.append(_contact_out(store, r, gids))

    ungrouped_count = sum(1 for r in rows if not membership.get(r["contact_id"]))
    return {
        "count": len(items),
        "total": len(rows),
        "max_contacts": 1000,
        "ungrouped_count": ungrouped_count,
        "starred_count": sum(
            1 for r in rows if "starred" in set(r.keys()) and r["starred"]
        ),
        "groups": groups,
        "contacts": items,
        "inbox_id": iid,
    }


def _set_groups(store: Store, user_id: str, inbox_id: str, contact_id: str, group_ids: list[str]) -> None:
    with store.conn() as c:
        valid = set()
        for gid in group_ids:
            if not gid:
                continue
            g = c.execute(
                "SELECT group_id FROM contact_groups WHERE group_id=? AND user_id=?"
                " AND inbox_id=? COLLATE NOCASE",
                (gid, user_id, inbox_id),
            ).fetchone()
            if not g:
                raise_error(404, "not_found", f"group not found: {gid}", code="group_not_found")
            valid.add(gid)
        c.execute("DELETE FROM contact_group_members WHERE contact_id=?", (contact_id,))
        # One group max
        for gid in list(valid)[:1]:
            c.execute(
                "INSERT OR IGNORE INTO contact_group_members(group_id, contact_id) VALUES(?,?)",
                (gid, contact_id),
            )


def _set_tags(store: Store, user_id: str, contact_id: str, tag_ids: Optional[list[str]]) -> None:
    if tag_ids is None or not _table_has(store, "contact_tag_members"):
        return
    with store.conn() as c:
        c.execute("DELETE FROM contact_tag_members WHERE contact_id=?", (contact_id,))
        for tid in tag_ids:
            if not tid:
                continue
            ok = c.execute(
                "SELECT tag_id FROM contact_tags WHERE tag_id=? AND user_id=?",
                (tid, user_id),
            ).fetchone()
            if not ok:
                raise_error(404, "not_found", f"tag not found: {tid}", code="tag_not_found")
            c.execute(
                "INSERT OR IGNORE INTO contact_tag_members(tag_id, contact_id) VALUES(?,?)",
                (tid, contact_id),
            )


def _set_email_handles(
    store: Store,
    user_id: str,
    contact_id: str,
    emails: list[dict[str, Any]],
) -> str:
    """Replace email handles; return primary email."""
    now = utc_now()
    primary = None
    parsed: list[tuple[str, str, bool]] = []
    for e in emails:
        val = assert_manual_contact_email(str(e.get("value") or ""))
        label = (str(e.get("label") or "work"))[:32]
        is_primary = bool(e.get("is_primary"))
        parsed.append((val, label, is_primary))
    if not parsed:
        raise_error(422, "validation_error", "email required", code="validation_error")
    for val, label, is_primary in parsed:
        if is_primary or primary is None:
            primary = val
    if not any(p[2] for p in parsed):
        parsed[0] = (parsed[0][0], parsed[0][1], True)
        primary = parsed[0][0]
    with store.conn() as c:
        if _table_has(store, "contact_handles"):
            c.execute("DELETE FROM contact_handles WHERE contact_id=?", (contact_id,))
            for val, label, is_primary in parsed:
                hid = new_id("ch")
                c.execute(
                    "INSERT INTO contact_handles(handle_id,contact_id,user_id,type,value,label,"
                    "is_primary,created_at,updated_at) VALUES(?,?,?,'email',?,?,?,?,?)",
                    (hid, contact_id, user_id, val, label, 1 if is_primary else 0, now, now),
                )
    return primary or parsed[0][0]


def _primary_email_from_args(
    email: Optional[str], emails: Optional[list[dict[str, Any]]]
) -> str:
    if emails:
        for e in emails:
            if e.get("is_primary") and e.get("value"):
                return assert_manual_contact_email(str(e["value"]))
        if emails[0].get("value"):
            return assert_manual_contact_email(str(emails[0]["value"]))
    if email:
        return assert_manual_contact_email(email)
    raise_error(422, "validation_error", "email required", code="validation_error")


def create_contact(
    store: Store,
    user_id: str,
    *,
    inbox_id: str,
    email: Optional[str] = None,
    emails: Optional[list[dict[str, Any]]] = None,
    group_ids: Optional[list[str]] = None,
    tag_ids: Optional[list[str]] = None,
    **profile: Any,
) -> dict[str, Any]:
    iid = assert_inbox_owned(store, user_id, inbox_id)
    email_n = _primary_email_from_args(email, emails)
    name = (profile.get("display_name") or "").strip() or None
    if name and len(name) > 64:
        raise_error(422, "validation_error", "display_name max 64", code="validation_error")
    note_s = (profile.get("note") or "").strip() if profile.get("note") is not None else ""
    if note_s and len(note_s) > 200:
        raise_error(422, "validation_error", "note max 200 characters", code="validation_error")
    now = utc_now()
    with store.conn() as c:
        existing = c.execute(
            "SELECT * FROM contacts WHERE inbox_id=? COLLATE NOCASE AND email=? COLLATE NOCASE",
            (iid, email_n),
        ).fetchone()
        if existing and not int(existing["hidden"] or 0):
            raise_error(409, "conflict", "该联系人已存在", code="contact_exists")
        if existing:
            c.execute(
                "UPDATE contacts SET display_name=?, note=?, source='manual', hidden=0,"
                " organization=?, department=?, job_title=?, relation=?, agent_context=?,"
                " edited_at=?, updated_at=?, last_seen_at=? WHERE contact_id=?",
                (
                    name or existing["display_name"],
                    note_s or None,
                    profile.get("organization"),
                    profile.get("department"),
                    profile.get("job_title"),
                    profile.get("relation"),
                    profile.get("agent_context"),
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
                "INSERT INTO contacts(contact_id,user_id,inbox_id,email,display_name,note,source,"
                "organization,department,job_title,relation,agent_context,"
                "first_seen_at,last_seen_at,hidden,edited_at,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,'manual',?,?,?,?,?,?,?,0,?,?,?)",
                (
                    cid,
                    user_id,
                    iid,
                    email_n,
                    name,
                    note_s or None,
                    profile.get("organization"),
                    profile.get("department"),
                    profile.get("job_title"),
                    profile.get("relation"),
                    profile.get("agent_context"),
                    now,
                    now,
                    now,
                    now,
                    now,
                ),
            )
    if emails:
        primary = _set_email_handles(store, user_id, cid, emails)
        with store.conn() as c:
            c.execute("UPDATE contacts SET email=? WHERE contact_id=?", (primary, cid))
    if group_ids is not None:
        _set_groups(store, user_id, iid, cid, group_ids)
    _set_tags(store, user_id, cid, tag_ids)
    with store.conn() as c:
        row = c.execute("SELECT * FROM contacts WHERE contact_id=?", (cid,)).fetchone()
    return _contact_out(store, row)


def update_contact(
    store: Store,
    user_id: str,
    contact_id: str,
    *,
    inbox_id: Optional[str] = None,
    email: Optional[str] = None,
    emails: Optional[list[dict[str, Any]]] = None,
    group_ids: Optional[list[str]] = None,
    tag_ids: Optional[list[str]] = None,
    **profile: Any,
) -> dict[str, Any]:
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM contacts WHERE contact_id=? AND user_id=? AND hidden=0",
            (contact_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        iid = row["inbox_id"]
        if inbox_id and iid.lower() != inbox_id.lower():
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        new_email = row["email"]
        if emails is not None:
            new_email = _set_email_handles(store, user_id, contact_id, emails)
        elif email is not None:
            new_email = assert_manual_contact_email(email)
        clash = c.execute(
            "SELECT contact_id, hidden FROM contacts WHERE inbox_id=? COLLATE NOCASE"
            " AND email=? COLLATE NOCASE AND contact_id!=?",
            (iid, new_email, contact_id),
        ).fetchone()
        if clash and not int(clash["hidden"] or 0):
            raise_error(409, "conflict", "该邮箱已被其他联系人使用", code="contact_exists")
        sets = ["email=?", "edited_at=?", "updated_at=?"]
        now = utc_now()
        vals: list[Any] = [new_email, now, now]
        for col in _PROFILE_COLS:
            if col in profile and col != "display_name":
                if col == "note" and profile[col] is not None:
                    note_s = str(profile[col]).strip()
                    if len(note_s) > 200:
                        raise_error(
                            422,
                            "validation_error",
                            "note max 200 characters",
                            code="validation_error",
                        )
                    sets.append("note=?")
                    vals.append(note_s or None)
                elif col != "note":
                    sets.append(f"{col}=?")
                    vals.append(profile[col])
        if "display_name" in profile:
            new_name = (profile["display_name"] or "").strip() or None
            if new_name and len(new_name) > 64:
                raise_error(422, "validation_error", "display_name max 64", code="validation_error")
            sets.append("display_name=?")
            vals.append(new_name)
        for flag in ("starred", "do_not_contact"):
            if flag in profile and profile[flag] is not None:
                sets.append(f"{flag}=?")
                vals.append(1 if profile[flag] else 0)
        vals.append(contact_id)
        c.execute(
            f"UPDATE contacts SET {', '.join(sets)} WHERE contact_id=?",
            vals,
        )
    if group_ids is not None:
        _set_groups(store, user_id, iid, contact_id, group_ids)
    if tag_ids is not None:
        _set_tags(store, user_id, contact_id, tag_ids)
    with store.conn() as c:
        row = c.execute("SELECT * FROM contacts WHERE contact_id=?", (contact_id,)).fetchone()
    return _contact_out(store, row)


def hide_contact(
    store: Store, user_id: str, contact_id: str, *, inbox_id: Optional[str] = None
) -> None:
    with store.conn() as c:
        row = c.execute(
            "SELECT contact_id, inbox_id FROM contacts WHERE contact_id=? AND user_id=? AND hidden=0",
            (contact_id, user_id),
        ).fetchone()
        if not row:
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        if inbox_id and row["inbox_id"].lower() != inbox_id.lower():
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        now = utc_now()
        c.execute(
            "UPDATE contacts SET hidden=1, updated_at=? WHERE contact_id=?",
            (now, contact_id),
        )
        c.execute("DELETE FROM contact_group_members WHERE contact_id=?", (contact_id,))


def get_contact(store: Store, user_id: str, contact_id: str) -> dict[str, Any]:
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM contacts WHERE contact_id=? AND user_id=? AND hidden=0",
            (contact_id, user_id),
        ).fetchone()
    if not row:
        raise_error(404, "not_found", "contact not found", code="contact_not_found")
    return _contact_out(store, row)


def get_contact_by_email(store: Store, user_id: str, email: str, *, inbox_id: str) -> dict[str, Any]:
    iid = assert_inbox_owned(store, user_id, inbox_id)
    email_n = _norm_email(email)
    if not email_n:
        raise_error(404, "not_found", "contact not found", code="contact_not_found")
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM contacts WHERE inbox_id=? COLLATE NOCASE"
            " AND email=? COLLATE NOCASE AND hidden=0",
            (iid, email_n),
        ).fetchone()
    if not row:
        raise_error(404, "not_found", "contact not found", code="contact_not_found")
    return _contact_out(store, row)


def merge_contacts(
    store: Store, user_id: str, *, keep_id: str, merge_id: str, inbox_id: Optional[str] = None
) -> dict[str, Any]:
    if keep_id == merge_id:
        raise_error(422, "validation_error", "cannot merge a contact into itself", code="validation_error")
    with store.conn() as c:
        keep = c.execute(
            "SELECT * FROM contacts WHERE contact_id=? AND user_id=? AND hidden=0",
            (keep_id, user_id),
        ).fetchone()
        other = c.execute(
            "SELECT * FROM contacts WHERE contact_id=? AND user_id=? AND hidden=0",
            (merge_id, user_id),
        ).fetchone()
        if not keep or not other:
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        if keep["inbox_id"] != other["inbox_id"]:
            raise_error(
                422,
                "validation_error",
                "contacts must belong to the same inbox",
                code="inbox_mismatch",
            )
        if inbox_id and keep["inbox_id"].lower() != inbox_id.lower():
            raise_error(404, "not_found", "contact not found", code="contact_not_found")
        now = utc_now()
        # Move memberships
        for gid in c.execute(
            "SELECT group_id FROM contact_group_members WHERE contact_id=?",
            (merge_id,),
        ).fetchall():
            c.execute(
                "INSERT OR IGNORE INTO contact_group_members(group_id, contact_id) VALUES(?,?)",
                (gid["group_id"], keep_id),
            )
        c.execute("DELETE FROM contact_group_members WHERE contact_id=?", (merge_id,))
        if _table_has(store, "contact_handles"):
            for h in c.execute(
                "SELECT * FROM contact_handles WHERE contact_id=?", (merge_id,)
            ).fetchall():
                c.execute(
                    "UPDATE contact_handles SET contact_id=?, updated_at=? WHERE handle_id=?",
                    (keep_id, now, h["handle_id"]),
                )
        c.execute(
            "UPDATE contacts SET source='merged', hidden=1, updated_at=? WHERE contact_id=?",
            (now, merge_id),
        )
        c.execute(
            "UPDATE contacts SET updated_at=?, edited_at=? WHERE contact_id=?",
            (now, now, keep_id),
        )
        row = c.execute("SELECT * FROM contacts WHERE contact_id=?", (keep_id,)).fetchone()
    return _contact_out(store, row)


def export_csv(store: Store, user_id: str, inbox_id: str) -> str:
    data = list_contacts(store, user_id, inbox_id=inbox_id, reconcile=False)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["email", "display_name", "organization", "job_title", "note", "groups"])
    gmap = {g["group_id"]: g["name"] for g in data["groups"]}
    for c in data["contacts"]:
        gnames = ",".join(gmap.get(gid, gid) for gid in c.get("group_ids") or [])
        w.writerow(
            [
                c.get("email") or "",
                c.get("display_name") or "",
                c.get("organization") or "",
                c.get("job_title") or "",
                c.get("note") or "",
                gnames,
            ]
        )
    return buf.getvalue()


def import_csv(store: Store, user_id: str, text: str, *, inbox_id: str) -> dict[str, Any]:
    iid = assert_inbox_owned(store, user_id, inbox_id)
    reader = csv.DictReader(io.StringIO(text))
    created = 0
    updated = 0
    skipped = 0
    for row in reader:
        email = (row.get("email") or "").strip()
        if not email:
            skipped += 1
            continue
        try:
            existing = None
            email_n = assert_manual_contact_email(email)
            with store.conn() as c:
                existing = c.execute(
                    "SELECT contact_id, hidden FROM contacts"
                    " WHERE inbox_id=? COLLATE NOCASE AND email=? COLLATE NOCASE",
                    (iid, email_n),
                ).fetchone()
            payload = {
                "display_name": (row.get("display_name") or "").strip() or None,
                "organization": (row.get("organization") or "").strip() or None,
                "job_title": (row.get("job_title") or "").strip() or None,
                "note": (row.get("note") or "").strip() or None,
            }
            if existing and not int(existing["hidden"] or 0):
                update_contact(
                    store,
                    user_id,
                    existing["contact_id"],
                    inbox_id=iid,
                    email=email_n,
                    **payload,
                )
                updated += 1
            else:
                create_contact(store, user_id, inbox_id=iid, email=email_n, **payload)
                created += 1
        except Exception:
            skipped += 1
    return {"created": created, "updated": updated, "skipped": skipped, "inbox_id": iid}


def agent_list_contacts(
    store: Store,
    user_id: str,
    *,
    inbox_id: str,
    group_id: Optional[str] = None,
    group_name: Optional[str] = None,
    ungrouped: bool = False,
    q: Optional[str] = None,
) -> dict[str, Any]:
    gid = group_id
    if group_name and not gid:
        groups = list_groups(store, user_id, inbox_id)
        for g in groups:
            if g["name"].lower() == group_name.strip().lower():
                gid = g["group_id"]
                break
    data = list_contacts(
        store,
        user_id,
        inbox_id=inbox_id,
        group_id=gid,
        ungrouped=ungrouped,
        q=q,
        reconcile=False,
    )
    # Slim agent payload
    contacts = []
    for c in data["contacts"]:
        contacts.append(
            {
                "contact_id": c["contact_id"],
                "email": c["email"],
                "display_name": c.get("display_name"),
                "note": c.get("note") or "",
                "relation": c.get("relation"),
                "organization": c.get("organization"),
                "group_ids": c.get("group_ids") or [],
                "do_not_contact": bool(c.get("do_not_contact")),
            }
        )
    return {
        "count": len(contacts),
        "contacts": contacts,
        "groups": [
            {"group_id": g["group_id"], "name": g["name"], "member_count": g["member_count"]}
            for g in data["groups"]
        ],
    }


def agent_get_contact(store: Store, user_id: str, contact_id: str, *, inbox_id: str) -> dict[str, Any]:
    c = get_contact(store, user_id, contact_id)
    if (c.get("inbox_id") or "").lower() != inbox_id.lower():
        raise_error(404, "not_found", "contact not found", code="contact_not_found")
    return c


def agent_get_contact_by_email(
    store: Store, user_id: str, email: str, *, inbox_id: str
) -> dict[str, Any]:
    return get_contact_by_email(store, user_id, email, inbox_id=inbox_id)
