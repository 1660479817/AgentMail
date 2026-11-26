"""Owner profile fields + avatar upload (users.phone / nickname / address / company / avatar)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from config import ATTACH_DIR, PUBLIC_BASE
from db import Store
from errors import raise_error
from timeutil import utc_now

# Align with common products: GitHub <1MB / <3000px (rec ~500);
# Slack 512–1024. We accept ≤1 MiB and longest edge ≤2048 (client targets 1024).
MAX_AVATAR_BYTES = 1 * 1024 * 1024  # 1 MiB
MAX_AVATAR_EDGE = 2048
MIN_AVATAR_EDGE = 64
ALLOWED_AVATAR_TYPES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def _image_size(content: bytes) -> tuple[Optional[int], Optional[int]]:
    """Best-effort width/height without Pillow."""
    if len(content) < 24:
        return None, None
    # PNG
    if content[:8] == b"\x89PNG\r\n\x1a\n" and content[12:16] == b"IHDR":
        import struct

        w, h = struct.unpack(">II", content[16:24])
        return int(w), int(h)
    # GIF
    if content[:6] in (b"GIF87a", b"GIF89a"):
        import struct

        w, h = struct.unpack("<HH", content[6:10])
        return int(w), int(h)
    # JPEG — scan for SOF0/SOF2
    if content[:3] == b"\xff\xd8\xff":
        import struct

        i = 2
        while i + 9 < len(content):
            if content[i] != 0xFF:
                i += 1
                continue
            marker = content[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):  # SOF
                h, w = struct.unpack(">HH", content[i + 5 : i + 9])
                return int(w), int(h)
            if marker == 0xD9:
                break
            if marker == 0xD8 or marker == 0x01 or (0xD0 <= marker <= 0xD7):
                i += 2
                continue
            if i + 3 >= len(content):
                break
            seglen = struct.unpack(">H", content[i + 2 : i + 4])[0]
            i += 2 + seglen
        return None, None
    # WebP VP8X / VP8 / VP8L (partial)
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        import struct

        if content[12:16] == b"VP8X" and len(content) >= 30:
            w = 1 + struct.unpack("<I", content[24:27] + b"\x00")[0]
            h = 1 + struct.unpack("<I", content[27:30] + b"\x00")[0]
            return int(w), int(h)
        if content[12:16] == b"VP8 " and len(content) >= 30:
            w, h = struct.unpack("<HH", content[26:30])
            return int(w & 0x3FFF), int(h & 0x3FFF)
        if content[12:16] == b"VP8L" and len(content) >= 25:
            b = struct.unpack("<I", content[21:25])[0]
            w = (b & 0x3FFF) + 1
            h = ((b >> 14) & 0x3FFF) + 1
            return int(w), int(h)
    return None, None


def _row_get(row: Any, key: str, default=None):
    if row is None:
        return default
    keys = row.keys() if hasattr(row, "keys") else []
    if key not in keys:
        return default
    return row[key]


def effective_nickname(row: Any, email: Optional[str] = None) -> Optional[str]:
    nick = (_row_get(row, "nickname") or "").strip()
    if nick:
        return nick
    mail = (email or _row_get(row, "email") or "").strip()
    return mail or None


def profile_fields(row: Any, email: Optional[str] = None) -> dict[str, Any]:
    mail = email or _row_get(row, "email")
    has_avatar = bool((_row_get(row, "avatar_path") or "").strip())
    return {
        "nickname": effective_nickname(row, mail),
        "phone": _row_get(row, "phone") or None,
        "address": _row_get(row, "address") or None,
        "company": _row_get(row, "company") or None,
        "has_avatar": has_avatar,
        "avatar_url": (
            f"{PUBLIC_BASE}/v0/extensions/llmworld/owner/me/avatar" if has_avatar else None
        ),
    }


def update_profile(
    store: Store,
    user_id: str,
    *,
    nickname: Optional[str] = None,
    phone: Optional[str] = None,
    address: Optional[str] = None,
    company: Optional[str] = None,
) -> dict[str, Any]:
    with store.conn() as c:
        user = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not user:
            raise_error(404, "not_found", "organization not found", code="org_not_found")

        email = (user["email"] or "").strip()
        sets: list[str] = []
        args: list[Any] = []

        if nickname is not None:
            nick = nickname.strip() or email
            if len(nick) > 64:
                raise_error(
                    422,
                    "validation_error",
                    "nickname max length is 64",
                    code="validation_error",
                )
            sets.append("nickname=?")
            args.append(nick)
            # Keep legacy display_name in sync for older consumers.
            sets.append("display_name=?")
            args.append(nick)

        if phone is not None:
            p = phone.strip()
            if p and len(p) > 32:
                raise_error(
                    422,
                    "validation_error",
                    "phone max length is 32",
                    code="validation_error",
                )
            if p and not re.fullmatch(r"[+\d][\d\s\-()]{0,30}", p):
                raise_error(
                    422,
                    "validation_error",
                    "invalid phone format",
                    code="validation_error",
                )
            sets.append("phone=?")
            args.append(p or None)

        if address is not None:
            a = address.strip()
            if len(a) > 200:
                raise_error(
                    422,
                    "validation_error",
                    "address max length is 200",
                    code="validation_error",
                )
            sets.append("address=?")
            args.append(a or None)

        if company is not None:
            co = company.strip()
            if len(co) > 120:
                raise_error(
                    422,
                    "validation_error",
                    "company max length is 120",
                    code="validation_error",
                )
            sets.append("company=?")
            args.append(co or None)

        if not sets:
            raise_error(
                422,
                "validation_error",
                "at least one of nickname, phone, address, company required",
                code="validation_error",
            )

        now = utc_now()
        sets.append("updated_at=?")
        args.append(now)
        args.append(user_id)
        c.execute(f"UPDATE users SET {', '.join(sets)} WHERE user_id=?", args)
        user = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

    return {"ok": True, "profile": profile_fields(user, email), "message": "profile updated"}


def _avatar_dir() -> Path:
    d = Path(ATTACH_DIR) / "avatars"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_avatar(
    store: Store,
    user_id: str,
    *,
    content: bytes,
    content_type: Optional[str],
) -> dict[str, Any]:
    if not content:
        raise_error(422, "validation_error", "empty file", code="validation_error")
    if len(content) > MAX_AVATAR_BYTES:
        raise_error(
            413,
            "payload_too_large",
            f"avatar must be <= {MAX_AVATAR_BYTES} bytes (1 MiB)",
            code="avatar_too_large",
        )
    ctype = (content_type or "").split(";")[0].strip().lower()
    ext = ALLOWED_AVATAR_TYPES.get(ctype)
    if not ext:
        # sniff magic bytes
        if content[:3] == b"\xff\xd8\xff":
            ext, ctype = ".jpg", "image/jpeg"
        elif content[:8] == b"\x89PNG\r\n\x1a\n":
            ext, ctype = ".png", "image/png"
        elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            ext, ctype = ".webp", "image/webp"
        elif content[:6] in (b"GIF87a", b"GIF89a"):
            ext, ctype = ".gif", "image/gif"
        else:
            raise_error(
                422,
                "validation_error",
                "avatar must be jpeg, png, webp, or gif",
                code="invalid_avatar_type",
            )
    w, h = _image_size(content)
    if w is not None and h is not None:
        if w < MIN_AVATAR_EDGE or h < MIN_AVATAR_EDGE:
            raise_error(
                422,
                "validation_error",
                f"avatar must be at least {MIN_AVATAR_EDGE}x{MIN_AVATAR_EDGE}",
                code="avatar_too_small",
            )
        if w > MAX_AVATAR_EDGE or h > MAX_AVATAR_EDGE:
            raise_error(
                422,
                "validation_error",
                f"avatar longest edge must be <= {MAX_AVATAR_EDGE}px "
                f"(got {w}x{h}); resize before upload",
                code="avatar_too_large_dims",
                fix="Use an image up to 1024px on the long side",
            )

    base = _avatar_dir()
    # Remove previous files for this user (any extension).
    for old in base.glob(f"{user_id}.*"):
        try:
            old.unlink()
        except OSError:
            pass
    path = base / f"{user_id}{ext}"
    path.write_bytes(content)
    rel = str(path)
    now = utc_now()
    with store.conn() as c:
        c.execute(
            "UPDATE users SET avatar_path=?, updated_at=? WHERE user_id=?",
            (rel, now, user_id),
        )
        user = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    return {
        "ok": True,
        "profile": profile_fields(user),
        "content_type": ctype,
        "size": len(content),
        "message": "avatar updated",
    }


def clear_avatar(store: Store, user_id: str) -> dict[str, Any]:
    with store.conn() as c:
        user = c.execute(
            "SELECT avatar_path, email, nickname, phone, address, company FROM users"
            " WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if not user:
            raise_error(404, "not_found", "organization not found", code="org_not_found")
        old = (user["avatar_path"] or "").strip()
        c.execute(
            "UPDATE users SET avatar_path=NULL, updated_at=? WHERE user_id=?",
            (utc_now(), user_id),
        )
        user = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    if old:
        try:
            Path(old).unlink(missing_ok=True)
        except OSError:
            pass
    return {"ok": True, "profile": profile_fields(user), "message": "avatar removed"}


def load_avatar(store: Store, user_id: str) -> tuple[Path, str]:
    with store.conn() as c:
        user = c.execute(
            "SELECT avatar_path FROM users WHERE user_id=?", (user_id,)
        ).fetchone()
    if not user or not (user["avatar_path"] or "").strip():
        raise_error(404, "not_found", "avatar not set", code="avatar_not_found")
    path = Path(user["avatar_path"])
    if not path.is_file():
        raise_error(404, "not_found", "avatar file missing", code="avatar_not_found")
    suffix = path.suffix.lower()
    ctype = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix, "application/octet-stream")
    return path, ctype
