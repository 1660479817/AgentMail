from __future__ import annotations

from typing import Any, Optional

# AgentMail permission whitelist keys
ALL_PERMISSIONS = (
    "inbox_read",
    "inbox_create",
    "inbox_update",
    "inbox_delete",
    "message_read",
    "message_reply",
    "message_send",
    "message_update",
    "message_delete",
    "agent_armor_release",
    "label_spam_read",
    "label_blocked_read",
    "label_unauthenticated_read",
    "label_trash_read",
    "draft_read",
    "draft_create",
    "draft_update",
    "draft_delete",
    "draft_send",
    "webhook_read",
    "webhook_create",
    "webhook_update",
    "webhook_delete",
    "domain_read",
    "domain_create",
    "domain_update",
    "domain_delete",
    "list_entry_read",
    "list_entry_create",
    "list_entry_delete",
    "metrics_read",
    "api_key_read",
    "api_key_create",
    "api_key_update",
    "api_key_delete",
    "app_connect",
    "app_share_owner",
    "account_update",
    "pod_read",
    "pod_create",
    "pod_update",
    "pod_delete",
    "calendar_read",
    "calendar_update",
    "calendar_event_read",
    "calendar_event_create",
    "calendar_event_update",
    "calendar_event_delete",
    # llmworld agent-platform extensions
    "contact_read",
    "contact_write",
    "quota_update",
    "inbox_retire",
)

# Historically opt-in; unrestricted keys now include it so release is callable
# under full-access keys (AgentMail dashboard often grants this when creating keys).
OPT_IN = frozenset()


def effective_permissions(raw: Optional[dict[str, Any]]) -> dict[str, bool]:
    """SQL NULL / missing permissions => full access.

    Explicit empty object {} means no permissions (least privilege).
    """
    if raw is None:
        return {p: True for p in ALL_PERMISSIONS}
    out = {p: False for p in ALL_PERMISSIONS}
    for k, v in raw.items():
        if k in out and v is True:
            out[k] = True
    return out


def has_perm(raw: Optional[dict[str, Any]], perm: str) -> bool:
    return effective_permissions(raw).get(perm, False) is True
