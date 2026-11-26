"""Server-side at-rest encryption (Telegram cloud-chat style).

Protects DB body fields + attachment files on disk. The mail-api process
holds the key and decrypts in memory for sync/search/send — not end-to-end.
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


def seal_bytes(data: bytes, *, context: str = "") -> bytes:
    key = _get_key()
    if key is None or not data:
        return data
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    aad = _AAD + context.encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, data, aad)
    return PREFIX.encode("ascii") + base64.urlsafe_b64encode(nonce + ct)


def unseal_bytes(data: bytes, *, context: str = "") -> bytes:
    if not data or not data.startswith(PREFIX.encode("ascii")):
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
    if value.startswith(PREFIX):
        return value
    return seal_bytes(value.encode("utf-8"), context=context).decode("ascii")


def unseal_str(value: Optional[str], *, context: str = "") -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    return unseal_bytes(value.encode("ascii"), context=context).decode("utf-8")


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


def unseal_row(row: Union[Mapping[str, Any], Any], *, prefix: str = "msg") -> dict[str, Any]:
    """Copy row to dict and decrypt body fields (no-op for legacy plaintext)."""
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
