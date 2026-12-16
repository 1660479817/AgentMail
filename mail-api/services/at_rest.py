"""Server-side at-rest encryption (Telegram cloud-chat style).

Protects DB body fields + attachment files on disk. The mail-api process
holds the key and decrypts in memory for sync/search/send — not end-to-end.

Client-side e2e bodies use enc:v2:… and are passed through untouched.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
from typing import Any, Mapping, Optional, Union

from config import ENV

log = logging.getLogger("at_rest")

PREFIX = "enc:v1:"
E2E_PREFIX = "enc:v2:"
_AAD = b"llmworld-mail-api-v1"
_key: Optional[bytes] = None
_warned = False


def _parse_key(raw: str) -> bytes:
    raw = (raw or "").strip()
    if not raw:
        raise ValueError("empty AT_REST_KEY")
    if len(raw) == 64 and all(c in "0123456789abcdefABCDEF" for c in raw):
        try:
            key = bytes.fromhex(raw)
            if len(key) == 32:
                return key
        except ValueError:
            pass
    try:
        key = base64.b64decode(raw, validate=False)
        if len(key) == 32:
            return key
    except Exception:
        pass
    return hashlib.sha256(raw.encode("utf-8")).digest()


def enabled() -> bool:
    flag = ENV.get("AT_REST_ENCRYPTION", "").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    if flag in ("1", "true", "yes", "on"):
        return bool(ENV.get("AT_REST_KEY") or os.environ.get("AT_REST_KEY"))
    # Auto-on when a key is configured.
    return bool(ENV.get("AT_REST_KEY") or os.environ.get("AT_REST_KEY"))


def _get_key() -> Optional[bytes]:
    global _key, _warned
    if not enabled():
        return None
    if _key is not None:
        return _key
    raw = ENV.get("AT_REST_KEY") or os.environ.get("AT_REST_KEY") or ""
    if not raw.strip():
        if not _warned:
            log.warning("AT_REST_ENCRYPTION on but AT_REST_KEY missing; storing plaintext")
            _warned = True
        return None
    _key = _parse_key(raw)
    return _key


def _is_client_sealed_str(value: str) -> bool:
    return value.startswith(E2E_PREFIX) or value.startswith(PREFIX)


def _is_client_sealed_bytes(data: bytes) -> bool:
    return data.startswith(E2E_PREFIX.encode("ascii")) or data.startswith(
        PREFIX.encode("ascii")
    )


def seal_bytes(data: bytes, *, context: str = "") -> bytes:
    if not data or _is_client_sealed_bytes(data):
        return data
    key = _get_key()
    if key is None:
        return data
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    aad = _AAD + context.encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, data, aad)
    return PREFIX.encode("ascii") + base64.urlsafe_b64encode(nonce + ct)


def unseal_bytes(data: bytes, *, context: str = "") -> bytes:
    if not data:
        return data
    # Client e2e — never touch.
    if data.startswith(E2E_PREFIX.encode("ascii")):
        return data
    if not data.startswith(PREFIX.encode("ascii")):
        return data
    key = _get_key()
    if key is None:
        raise RuntimeError("encrypted blob present but AT_REST_KEY not configured")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = base64.urlsafe_b64decode(data[len(PREFIX) :])
    nonce, ct = raw[:12], raw[12:]
    aad = _AAD + context.encode("utf-8")
    return AESGCM(key).decrypt(nonce, ct, aad)


def seal_str(value: Optional[str], *, context: str = "") -> Optional[str]:
    if value is None:
        return None
    if not enabled() or value == "":
        return value
    if _is_client_sealed_str(value):
        return value
    return seal_bytes(value.encode("utf-8"), context=context).decode("ascii")


def unseal_str(value: Optional[str], *, context: str = "") -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    if value.startswith(E2E_PREFIX):
        return value
    if not value.startswith(PREFIX):
        return value
    try:
        return unseal_bytes(value.encode("ascii"), context=context).decode("utf-8")
    except Exception:
        # Corrupt / attacker-supplied enc:v1: prefix must not 500 whole list pages.
        log.warning("unseal_str failed for context=%s; returning placeholder", context)
        return "[encrypted:unreadable]"


def seal_body_fields(
    *,
    text: Optional[str] = None,
    html: Optional[str] = None,
    extracted_text: Optional[str] = None,
    extracted_html: Optional[str] = None,
    prefix: str = "msg",
) -> dict[str, Optional[str]]:
    return {
        "text": seal_str(text, context=f"{prefix}:text"),
        "html": seal_str(html, context=f"{prefix}:html"),
        "extracted_text": seal_str(extracted_text, context=f"{prefix}:et"),
        "extracted_html": seal_str(extracted_html, context=f"{prefix}:eh"),
    }


def _as_dict(row: Union[Mapping[str, Any], Any]) -> dict[str, Any]:
    if isinstance(row, dict):
        return dict(row)
    return {k: row[k] for k in row.keys()}


def body_crypto_label(text: Optional[str] = None, html: Optional[str] = None) -> str:
    """Wire hint: e2e | server | none."""
    for v in (text, html):
        if isinstance(v, str) and v.startswith(E2E_PREFIX):
            return "e2e"
        if isinstance(v, str) and v.startswith(PREFIX):
            return "server"
    return "none"


def unseal_row(row: Union[Mapping[str, Any], Any], *, prefix: str = "msg") -> dict[str, Any]:
    """Copy row to dict and decrypt body fields (no-op for legacy plaintext / enc:v2)."""
    d = _as_dict(row)
    d["text"] = unseal_str(d.get("text"), context=f"{prefix}:text")
    d["html"] = unseal_str(d.get("html"), context=f"{prefix}:html")
    if "extracted_text" in d:
        d["extracted_text"] = unseal_str(d.get("extracted_text"), context=f"{prefix}:et")
    if "extracted_html" in d:
        d["extracted_html"] = unseal_str(d.get("extracted_html"), context=f"{prefix}:eh")
    return d


def unseal_draft_row(row: Union[Mapping[str, Any], Any]) -> dict[str, Any]:
    return unseal_row(row, prefix="draft")
