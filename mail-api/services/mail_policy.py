"""Outbound/inbound mail policy (Grok Bot–inspired + AgentMail-compatible)."""

from __future__ import annotations

import base64
import re
from typing import Any, Optional

# local-part: lowercase letters/digits/._- ; starts & ends alnum; max 64
LOCAL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")

RESERVED_LOCAL_PARTS = frozenset(
    {
        "admin",
        "support",
        "billing",
        "security",
        "help",
        "info",
        "team",
        "postmaster",
        "abuse",
        "noreply",
        "no-reply",
        "mail",
        "llmworld",
        "xknot",
        "perfx",
        "cursor",
        "grok",
        "xai",
        "webmaster",
        "hostmaster",
    }
)

MAX_RECIPIENTS = 50
MAX_ATTACHMENTS = 10
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MiB each
MAX_ATTACHMENTS_TOTAL_BYTES = 25 * 1024 * 1024  # 25 MiB total

BLOCKED_ATTACHMENT_EXTENSIONS = frozenset(
    {
        ".exe",
        ".bat",
        ".cmd",
        ".com",
        ".msi",
        ".dll",
        ".scr",
        ".ps1",
        ".vbs",
        ".js",
        ".jse",
        ".wsf",
        ".wsh",
        ".jar",
        ".apk",
        ".dmg",
        ".pkg",
        ".sh",
        ".bash",
        ".zsh",
        ".cpl",
        ".msc",
        ".hta",
        ".reg",
    }
)


def validate_local_part(username: str) -> Optional[str]:
    """Return error code or None if ok."""
    u = (username or "").lower()
    if not u or len(u) > 64 or not LOCAL_RE.match(u):
        return "invalid_local_part"
    if u in RESERVED_LOCAL_PARTS:
        return "reserved_local_part"
    return None


def normalize_recipient(addr: str) -> str:
    """Strip surrounding whitespace / optional angle brackets."""
    a = (addr or "").strip()
    if len(a) >= 2 and a[0] == "<" and a[-1] == ">":
        a = a[1:-1].strip()
    return a


def validate_recipient(addr: str) -> Optional[str]:
    """Return error code or None if address is acceptable for outbound SMTP.

    Rejects spaces/CRLF, missing '@', and domains without a dot (e.g. a@b).
    """
    a = normalize_recipient(addr)
    if not a:
        return "invalid_recipient"
    # No whitespace / control / angle brackets remaining.
    if any(ch.isspace() or ch in "<>\x00" for ch in a):
        return "invalid_recipient"
    if a.count("@") != 1:
        return "invalid_recipient"
    local, domain = a.split("@", 1)
    if not local or not domain:
        return "invalid_recipient"
    if "." not in domain or domain.startswith(".") or domain.endswith("."):
        return "invalid_recipient"
    if ".." in domain or ".." in local:
        return "invalid_recipient"
    return None


def validate_recipients(addrs: list[str], *, path: str = "to") -> Optional[tuple[str, str, list[dict[str, str]]]]:
    """Return (code, message, errors[]) or None."""
    errors: list[dict[str, str]] = []
    for i, raw in enumerate(addrs):
        code = validate_recipient(raw if isinstance(raw, str) else str(raw or ""))
        if code:
            errors.append({"path": f"{path}[{i}]", "code": code, "message": f"invalid recipient: {raw!r}"})
    if not errors:
        return None
    return (
        "validation_error",
        f"{len(errors)} invalid recipient address(es)",
        errors,
    )


def attachment_size(att: dict[str, Any]) -> int:
    if att.get("size") is not None:
        try:
            return max(0, int(att["size"]))
        except (TypeError, ValueError):
            pass
    raw = att.get("content") or att.get("content_base64") or ""
    if not raw:
        return 0
    try:
        return len(base64.b64decode(raw, validate=False))
    except Exception:
        return 0


def validate_outbound_attachments(attachments: Optional[list]) -> Optional[tuple[str, str]]:
    """Return (code, message) on failure, else None."""
    atts = [a for a in (attachments or []) if isinstance(a, dict)]
    if len(atts) > MAX_ATTACHMENTS:
        return (
            "attachment_limit",
            f"max {MAX_ATTACHMENTS} attachments per message",
        )
    total = 0
    for a in atts:
        name = (a.get("filename") or "attachment").lower()
        for ext in BLOCKED_ATTACHMENT_EXTENSIONS:
            if name.endswith(ext):
                return (
                    "attachment_blocked",
                    f"executable / blocked attachment type not allowed: {ext}",
                )
        size = attachment_size(a)
        if size > MAX_ATTACHMENT_BYTES:
            return (
                "attachment_too_large",
                f"each attachment must be <= {MAX_ATTACHMENT_BYTES} bytes",
            )
        total += size
    if total > MAX_ATTACHMENTS_TOTAL_BYTES:
        return (
            "attachments_total_too_large",
            f"attachments total must be <= {MAX_ATTACHMENTS_TOTAL_BYTES} bytes",
        )
    return None


def auth_results_failed(auth_results: Optional[dict[str, Any]]) -> bool:
    """True when SPF/DKIM/DMARC explicitly failed (inbound trust downgrade)."""
    if not auth_results:
        return False
    def _fail(v: Any) -> bool:
        s = str(v or "").lower()
        return s in ("fail", "hardfail", "permerror")

    return (
        _fail(auth_results.get("spf"))
        or _fail(auth_results.get("dkim"))
        or _fail(auth_results.get("dmarc"))
    )
