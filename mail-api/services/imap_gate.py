"""IMAP permission gating helpers (Phase 4).

AgentMail requires restricted keys to carry inbox_read, message_read,
message_update, message_send, and label_*_read for IMAP sync.

llmworld currently authenticates IMAP via Mailu with the API key as password.
Until a Dovecot/Mailu auth proxy is deployed, enforce the following policy in
docs and optional API checks:

1. If IMAP_REQUIRE_UNRESTRICTED_KEY=1, only keys with permissions=NULL
   (unrestricted) may IMAP LOGIN.
2. If IMAP_REQUIRE_UNRESTRICTED_KEY=0 (AgentMail-compatible default), restricted
   keys may LOGIN when all IMAP_REQUIRED permissions are present; otherwise
   /internal/auth/imap rejects (Dovecot surfaces AUTHENTICATIONFAILED; [ALERT]
   naming missing perms is a follow-up).
"""

from __future__ import annotations

from typing import Any, Optional

from permissions import has_perm

IMAP_REQUIRED = (
    "inbox_read",
    "message_read",
    "message_update",
    "message_send",
    "label_spam_read",
    "label_trash_read",
    "label_blocked_read",
    "label_unauthenticated_read",
)


def imap_permissions_ok(permissions: Optional[dict[str, Any]]) -> bool:
    """Unrestricted (None) always OK; otherwise all IMAP_REQUIRED must be true."""
    if permissions is None:
        return True
    return all(has_perm(permissions, p) for p in IMAP_REQUIRED)


def missing_imap_permissions(permissions: Optional[dict[str, Any]]) -> list[str]:
    if permissions is None:
        return []
    return [p for p in IMAP_REQUIRED if not has_perm(permissions, p)]
