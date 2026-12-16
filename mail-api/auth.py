from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
from typing import Any, Optional

from fastapi import Depends, Header, Request

from config import DEFAULT_ORG_ID
from db import Store
from errors import raise_error
from permissions import has_perm


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def mint_token() -> tuple[str, str, str]:
    """Returns (plaintext, hash, prefix). Prefix is a stable UI hint (sk- + 4)."""
    raw = "sk-" + secrets.token_urlsafe(32)
    prefix = raw[:7]  # sk-xxxx
    return raw, hash_token(raw), prefix


def mask_api_key(raw: str) -> str:
    """Display form: sk-xxxx****yyyy (first/last 4 of the secret body)."""
    key = (raw or "").strip()
    if not key:
        return "sk-****"
    body = key
    for p in ("sk-", "am_", "ak_", "llm_"):
        if body.startswith(p):
            body = body[len(p) :]
            break
    if len(body) <= 8:
        if len(body) <= 2:
            return "sk-****"
        half = max(1, len(body) // 2)
        return f"sk-{body[:half]}****{body[-half:]}"
    return f"sk-{body[:4]}****{body[-4:]}"


@dataclass
class AuthContext:
    api_key_id: str
    user_id: str  # DB; AgentMail wire name = organization_id
    workspace_id: Optional[str]  # DB; AgentMail wire name = pod_id
    inbox_id: Optional[str]
    name: str
    permissions: Optional[dict[str, Any]]
    unrestricted: bool

    @property
    def organization_id(self) -> str:
        return self.user_id

    @property
    def pod_id(self) -> Optional[str]:
        return self.workspace_id

    def require(self, perm: str) -> None:
        if not has_perm(self.permissions, perm):
            raise_error(
                403,
                "missing_permission",
                f"API key missing permission: {perm}",
                code="missing_permission",
                fix=f"Grant {perm} on the API key or use an unrestricted key",
            )

    def assert_inbox(self, inbox_id: str) -> None:
        if self.inbox_id and self.inbox_id.lower() != inbox_id.lower():
            raise_error(403, "forbidden", "API key is scoped to a different inbox", code="forbidden")

    def assert_pod(self, workspace_id: str) -> None:
        if self.workspace_id and self.workspace_id != workspace_id:
            raise_error(403, "forbidden", "API key is scoped to a different pod", code="forbidden")


def get_store(request: Request) -> Store:
    return request.app.state.store


# Unverified orgs may only attach human + verify (+ read self/org). All other /v0 use requires verified.
_UNVERIFIED_ALLOWED = frozenset(
    {
        ("POST", "/v0/agent/human"),
        ("POST", "/v0/agent/verify"),
        ("GET", "/v0/auth/me"),
        ("GET", "/v0/organizations"),
        ("GET", "/v0/organizations/labs"),
        ("POST", "/v0/organizations/labs"),
    }
)


def assert_org_verified(store: Store, user_id: str) -> None:
    """Reject unverified users (bootstrap DEFAULT_ORG_ID exempt)."""
    if user_id == DEFAULT_ORG_ID:
        return
    with store.conn() as c:
        org = c.execute(
            "SELECT verified FROM users WHERE user_id=?", (user_id,)
        ).fetchone()
    if not org or not int(org["verified"] or 0):
        raise_error(
            403,
            "org_unverified",
            "organization must verify first (POST /v0/agent/human then POST /v0/agent/verify)",
            code="org_unverified",
            fix="Attach a human email and call POST /v0/agent/verify",
        )


def _unverified_path_allowed(method: str, path: str) -> bool:
    path = path.rstrip("/") or "/"
    return (method.upper(), path) in _UNVERIFIED_ALLOWED


async def require_auth(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> AuthContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise_error(401, "unauthorized", "Missing or invalid Authorization header", code="unauthorized")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise_error(401, "unauthorized", "Empty bearer token", code="unauthorized")
    store: Store = request.app.state.store
    row = store.get_key_by_hash(hash_token(token))
    if not row:
        raise_error(401, "unauthorized", "Invalid API key", code="unauthorized")
    perms = None
    if row.get("permissions_json"):
        perms = json.loads(row["permissions_json"])
    auth = AuthContext(
        api_key_id=row["api_key_id"],
        user_id=row["user_id"],
        workspace_id=row.get("workspace_id"),
        inbox_id=row.get("inbox_id"),
        name=row["name"],
        permissions=perms,
        unrestricted=perms is None,
    )
    if not _unverified_path_allowed(request.method, request.url.path):
        assert_org_verified(store, auth.user_id)
    return auth


OptionalAuth = Optional[AuthContext]


async def optional_auth(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> Optional[AuthContext]:
    if not authorization:
        return None
    return await require_auth(request, authorization)


def bootstrap_admin_key(store: Store, org_id: str = DEFAULT_ORG_ID) -> Optional[str]:
    """Create a bootstrap org admin key if none exists; return plaintext once."""
    keys = store.list_api_keys(org_id)
    if keys:
        return None
    raw, th, prefix = mint_token()
    store.create_api_key(
        organization_id=org_id,
        name="bootstrap-admin",
        token_hash=th,
        prefix=prefix,
        permissions=None,
    )
    return raw
