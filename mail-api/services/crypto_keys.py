"""Inbox public-key directory for client-side e2e (Path B).

Platform stores only public keys. Private keys never leave the agent/device.
Envelope prefix for sealed bodies: enc:v2:x25519-seal:<kid>:<base64url>.
"""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Any, Optional

from config import MAIL_DOMAIN
from db import Store
from errors import raise_error
from timeutil import utc_now

ALG = "x25519-seal"
E2E_PREFIX = "enc:v2:"
_ENVELOPE_RE = re.compile(
    r"^enc:v2:x25519-seal:([0-9a-f]{16}):([A-Za-z0-9_-]+=*)$"
)


def is_e2e_ciphertext(value: Optional[str]) -> bool:
    if not value or not isinstance(value, str):
        return False
    return value.startswith(E2E_PREFIX)


def is_e2e_bytes(data: Optional[bytes]) -> bool:
    if not data:
        return False
    return data.startswith(E2E_PREFIX.encode("ascii"))


def kid_from_public_key(public_key_b64: str) -> str:
    raw = _decode_pk(public_key_b64)
    return hashlib.sha256(raw).hexdigest()[:16]


def _decode_pk(public_key_b64: str) -> bytes:
    try:
        raw = base64.b64decode((public_key_b64 or "").strip(), validate=False)
    except Exception:
        raise_error(
            422,
            "validation_error",
            "public_key must be base64-encoded X25519 public key",
            code="crypto_public_key_invalid",
        )
    if len(raw) != 32:
        raise_error(
            422,
            "validation_error",
            "public_key must be 32 raw bytes (X25519)",
            code="crypto_public_key_invalid",
        )
    try:
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey

        X25519PublicKey.from_public_bytes(raw)
    except Exception:
        raise_error(
            422,
            "validation_error",
            "public_key is not a valid X25519 key",
            code="crypto_public_key_invalid",
        )
    return raw


def parse_e2e_envelope(value: str) -> Optional[dict[str, str]]:
    m = _ENVELOPE_RE.match((value or "").strip())
    if not m:
        return None
    return {"alg": ALG, "kid": m.group(1), "blob": m.group(2)}


def put_key(
    store: Store,
    *,
    inbox_id: str,
    user_id: str,
    public_key: str,
    alg: str = ALG,
    kid: Optional[str] = None,
) -> dict[str, Any]:
    alg = (alg or ALG).strip()
    if alg != ALG:
        raise_error(
            422,
            "validation_error",
            f"unsupported alg (only {ALG})",
            code="crypto_alg_unsupported",
        )
    computed = kid_from_public_key(public_key)
    if kid and kid.strip().lower() != computed:
        raise_error(
            422,
            "validation_error",
            "kid does not match public_key fingerprint",
            code="crypto_kid_mismatch",
        )
    kid = computed
    now = utc_now()
    with store.conn() as c:
        # Rotate: revoke other active keys for this inbox.
        c.execute(
            "UPDATE crypto_keys SET revoked=1, rotated_at=? "
            "WHERE inbox_id=? COLLATE NOCASE AND revoked=0 AND kid!=?",
            (now, inbox_id, kid),
        )
        existing = c.execute(
            "SELECT kid, revoked, user_id, inbox_id FROM crypto_keys WHERE kid=?", (kid,)
        ).fetchone()
        if existing:
            if str(existing["user_id"]) != str(user_id):
                from errors import raise_error

                raise_error(
                    409,
                    "conflict",
                    "kid already registered to another organization",
                    code="crypto_kid_conflict",
                )
            # Owner may re-activate / refresh key material for the same kid.
            c.execute(
                "UPDATE crypto_keys SET inbox_id=?, alg=?, public_key=?,"
                " revoked=0, rotated_at=? WHERE kid=? AND user_id=?",
                (inbox_id, alg, public_key.strip(), now, kid, user_id),
            )
        else:
            c.execute(
                "INSERT INTO crypto_keys"
                "(kid,inbox_id,user_id,alg,public_key,revoked,created_at,rotated_at)"
                " VALUES(?,?,?,?,?,0,?,NULL)",
                (kid, inbox_id, user_id, alg, public_key.strip(), now),
            )
    return get_key_by_kid(store, kid) or {
        "kid": kid,
        "inbox_id": inbox_id,
        "user_id": user_id,
        "alg": alg,
        "public_key": public_key.strip(),
        "revoked": False,
        "created_at": now,
        "rotated_at": None,
    }


def revoke_key(store: Store, *, kid: str, inbox_id: str, user_id: str) -> None:
    now = utc_now()
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM crypto_keys WHERE kid=?", (kid,)
        ).fetchone()
        if not row or row["inbox_id"].lower() != inbox_id.lower():
            raise_error(404, "not_found", "crypto key not found", code="crypto_key_not_found")
        if row["user_id"] != user_id:
            raise_error(403, "forbidden", "not your key", code="forbidden")
        c.execute(
            "UPDATE crypto_keys SET revoked=1, rotated_at=? WHERE kid=?",
            (now, kid),
        )


def get_key_by_kid(store: Store, kid: str) -> Optional[dict[str, Any]]:
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM crypto_keys WHERE kid=?", (kid,)
        ).fetchone()
    return _out(row) if row else None


def get_active_key_for_email(store: Store, email: str) -> Optional[dict[str, Any]]:
    email = (email or "").strip().lower()
    if not email:
        return None
    with store.conn() as c:
        inbox = c.execute(
            "SELECT inbox_id, email, user_id, status FROM inboxes"
            " WHERE email=? COLLATE NOCASE OR inbox_id=? COLLATE NOCASE",
            (email, email),
        ).fetchone()
        if not inbox or (inbox["status"] or "active") == "deactivated":
            return None
        row = c.execute(
            "SELECT * FROM crypto_keys WHERE inbox_id=? COLLATE NOCASE AND revoked=0"
            " ORDER BY created_at DESC LIMIT 1",
            (inbox["inbox_id"],),
        ).fetchone()
    if not row:
        return None
    out = _out(row)
    out["email"] = inbox["email"]
    return out


def list_keys_for_inbox(store: Store, inbox_id: str) -> list[dict[str, Any]]:
    with store.conn() as c:
        rows = c.execute(
            "SELECT * FROM crypto_keys WHERE inbox_id=? COLLATE NOCASE"
            " ORDER BY created_at DESC",
            (inbox_id,),
        ).fetchall()
    return [_out(r) for r in rows]


def assert_e2e_send(
    store: Store,
    *,
    text: Optional[str],
    html: Optional[str],
    to: list[str],
    cc: list[str],
    bcc: list[str],
) -> dict[str, Any]:
    """Validate client-sealed payload for crypto_mode=e2e. Returns recipient key row."""
    if cc or bcc:
        raise_error(
            422,
            "validation_error",
            "e2e mode allows a single To recipient (no cc/bcc)",
            code="crypto_e2e_single_recipient",
            fix="Send e2e to one @MAIL_DOMAIN address, or use crypto_mode=plain",
        )
    if len(to) != 1:
        raise_error(
            422,
            "validation_error",
            "e2e mode requires exactly one To recipient",
            code="crypto_e2e_single_recipient",
        )
    dest = to[0].lower()
    domain = MAIL_DOMAIN.lower()
    if not dest.endswith("@" + domain):
        raise_error(
            422,
            "validation_error",
            f"e2e mode is local-domain only (@{domain})",
            code="crypto_e2e_local_only",
            fix="Use crypto_mode=plain for external recipients",
        )
    body = text or html or ""
    if not is_e2e_ciphertext(body):
        raise_error(
            422,
            "validation_error",
            "e2e mode requires text/html already sealed as enc:v2:…",
            code="crypto_plaintext_forbidden",
            fix="Seal the body client-side with the recipient public key before send",
        )
    if text and not is_e2e_ciphertext(text):
        raise_error(
            422,
            "validation_error",
            "text must be enc:v2 ciphertext in e2e mode",
            code="crypto_plaintext_forbidden",
        )
    if html and not is_e2e_ciphertext(html):
        raise_error(
            422,
            "validation_error",
            "html must be enc:v2 ciphertext in e2e mode",
            code="crypto_plaintext_forbidden",
        )
    env = parse_e2e_envelope(text or html or "")
    if not env:
        raise_error(
            422,
            "validation_error",
            "invalid enc:v2 envelope (expected enc:v2:x25519-seal:<kid>:<blob>)",
            code="crypto_envelope_invalid",
        )
    key = get_active_key_for_email(store, dest)
    if not key:
        raise_error(
            422,
            "validation_error",
            "recipient has no active public key",
            code="crypto_recipient_key_missing",
            fix=f"Recipient must PUT /v0/extensions/llmworld/inboxes/{{id}}/crypto/keys",
        )
    if key["kid"] != env["kid"]:
        raise_error(
            422,
            "validation_error",
            "envelope kid does not match recipient active key",
            code="crypto_kid_mismatch",
            fix="Re-fetch recipient public key and re-seal",
        )
    return key


def _out(row) -> dict[str, Any]:
    return {
        "kid": row["kid"],
        "inbox_id": row["inbox_id"],
        "user_id": row["user_id"],
        "alg": row["alg"],
        "public_key": row["public_key"],
        "revoked": bool(int(row["revoked"] or 0)),
        "created_at": row["created_at"],
        "rotated_at": row["rotated_at"],
    }
