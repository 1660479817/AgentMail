"""Outbound/inbound mail policy (Grok Bot–inspired + AgentMail-compatible)."""

from __future__ import annotations

import base64
import re
from typing import Any, Optional

# local-part: lowercase letters/digits/._- ; starts & ends alnum
# Length: >6 and ≤64 (RFC 5321 local-part max is 64 octets)
LOCAL_PART_MIN_LEN = 7
LOCAL_PART_MAX_LEN = 64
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
        "agentmail",
        "agentpost",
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
    if (
        not u
        or len(u) < LOCAL_PART_MIN_LEN
        or len(u) > LOCAL_PART_MAX_LEN
        or not LOCAL_RE.match(u)
    ):
        return "invalid_local_part"
    if u in RESERVED_LOCAL_PARTS:
        return "reserved_local_part"
    return None


# RFC 2606 / 6761 documentation & special-use names — not real mailboxes.
RESERVED_EMAIL_DOMAINS = frozenset(
    {
        "example.com",
        "example.org",
        "example.net",
        "localhost",
        "test",
        "invalid",
        "local",
    }
)
RESERVED_EMAIL_TLDS = frozenset({"example", "invalid", "localhost", "test", "local"})

_RECIPIENT_ERROR_MESSAGES = {
    "invalid_recipient": "邮箱格式不正确",
    "reserved_email_domain": "不能使用保留/测试域名（如 example.com、.invalid）",
    "email_domain_undeliverable": "该邮箱域名无法接收邮件，请检查是否拼写错误",
}


def normalize_recipient(addr: str) -> str:
    """Strip surrounding whitespace / optional angle brackets."""
    a = (addr or "").strip()
    if len(a) >= 2 and a[0] == "<" and a[-1] == ">":
        a = a[1:-1].strip()
    return a


def is_reserved_email_domain(domain: str) -> bool:
    """True for RFC special-use / documentation domains."""
    d = (domain or "").lower().strip().strip(".")
    if not d:
        return True
    if d in RESERVED_EMAIL_DOMAINS:
        return True
    tld = d.rsplit(".", 1)[-1]
    return tld in RESERVED_EMAIL_TLDS


def validate_recipient(
    addr: str,
    *,
    check_deliverability: bool = False,
) -> Optional[str]:
    """Return error code or None if address is acceptable for outbound SMTP.

    Levels (common SaaS practice):
    1. Syntax — always
    2. Reserved / special-use domains (RFC 2606/6761) — always
    3. MX / deliverability — optional (signup, contacts, send)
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
    if is_reserved_email_domain(domain):
        return "reserved_email_domain"

    if check_deliverability:
        try:
            from email_validator import (
                EmailSyntaxError,
                EmailUndeliverableError,
                validate_email,
            )

            validate_email(a, check_deliverability=True)
        except EmailUndeliverableError:
            return "email_domain_undeliverable"
        except EmailSyntaxError:
            return "invalid_recipient"
    return None


def recipient_error_message(code: str, raw: str = "") -> str:
    base = _RECIPIENT_ERROR_MESSAGES.get(code, "邮箱地址无效")
    if raw:
        return f"{base}: {raw}"
    return base


def validate_recipients(
    addrs: list[str],
    *,
    path: str = "to",
    check_deliverability: bool = False,
) -> Optional[tuple[str, str, list[dict[str, str]]]]:
    """Return (code, message, errors[]) or None."""
    errors: list[dict[str, str]] = []
    for i, raw in enumerate(addrs):
        value = raw if isinstance(raw, str) else str(raw or "")
        code = validate_recipient(value, check_deliverability=check_deliverability)
        if code:
            errors.append(
                {
                    "path": f"{path}[{i}]",
                    "code": code,
                    "message": recipient_error_message(code, value),
                }
            )
    if not errors:
        return None
    # Prefer the first concrete code when all share one; else generic validation_error.
    codes = {e["code"] for e in errors}
    top = next(iter(codes)) if len(codes) == 1 else "validation_error"
    if len(errors) == 1:
        msg = errors[0]["message"]
    else:
        msg = f"{len(errors)} 个收件人地址无效"
    return (top, msg, errors)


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
