"""Client-side e2e seal/open for llmworld mail (Path B / enc:v2).

Private keys stay on the agent host. Platform only stores the public key.

Envelope: enc:v2:x25519-seal:<kid>:<base64url(ephemeral_pk || nonce || ciphertext)>

Requires: cryptography (same as mail-api).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Optional, Tuple

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ALG = "x25519-seal"
PREFIX = "enc:v2:x25519-seal:"
_ENVELOPE_RE = re.compile(
    r"^enc:v2:x25519-seal:([0-9a-f]{16}):([A-Za-z0-9_-]+=*)$"
)


def kid_from_public_bytes(pk: bytes) -> str:
    return hashlib.sha256(pk).hexdigest()[:16]


def generate_keypair() -> Tuple[bytes, bytes, str]:
    """Returns (private_raw_32, public_raw_32, kid)."""
    sk = X25519PrivateKey.generate()
    pk = sk.public_key().public_bytes_raw()
    return sk.private_bytes_raw(), pk, kid_from_public_bytes(pk)


def public_key_b64(pk: bytes) -> str:
    return base64.b64encode(pk).decode("ascii")


def save_private_key(path: Path, private_raw: bytes, *, public_raw: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "alg": ALG,
        "kid": kid_from_public_bytes(public_raw),
        "private_key": base64.b64encode(private_raw).decode("ascii"),
        "public_key": base64.b64encode(public_raw).decode("ascii"),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def load_private_key(path: Path) -> Tuple[bytes, bytes, str]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    sk = base64.b64decode(data["private_key"])
    pk = base64.b64decode(data["public_key"])
    return sk, pk, data.get("kid") or kid_from_public_bytes(pk)


def default_key_path(inbox_email: str) -> Path:
    safe = inbox_email.replace("@", "_at_").replace("/", "_")
    return Path.home() / ".llmworld" / "keys" / f"{safe}.json"


def _derive_key(shared: bytes, ephemeral_pk: bytes, recipient_pk: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"llmworld-enc-v2-x25519-seal" + ephemeral_pk + recipient_pk,
    ).derive(shared)


def seal_string(plaintext: str, *, recipient_public_b64: str, kid: str) -> str:
    """Seal UTF-8 text for recipient; returns enc:v2 envelope string."""
    pt = (plaintext or "").encode("utf-8")
    blob = seal_bytes(pt, recipient_public_b64=recipient_public_b64)
    return f"{PREFIX}{kid}:{base64.urlsafe_b64encode(blob).decode('ascii')}"


def seal_bytes(plaintext: bytes, *, recipient_public_b64: str) -> bytes:
    recipient_pk = base64.b64decode(recipient_public_b64)
    if len(recipient_pk) != 32:
        raise ValueError("recipient public key must be 32 bytes")
    eph = X25519PrivateKey.generate()
    eph_pk = eph.public_key().public_bytes_raw()
    shared = eph.exchange(X25519PublicKey.from_public_bytes(recipient_pk))
    key = _derive_key(shared, eph_pk, recipient_pk)
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext, b"llmworld-mail-e2e-v2")
    return eph_pk + nonce + ct


def open_string(envelope: str, *, private_raw: bytes) -> str:
    raw = open_bytes(envelope, private_raw=private_raw)
    return raw.decode("utf-8")


def open_bytes(envelope: str, *, private_raw: bytes) -> bytes:
    m = _ENVELOPE_RE.match((envelope or "").strip())
    if not m:
        raise ValueError("not an enc:v2:x25519-seal envelope")
    blob = base64.urlsafe_b64decode(m.group(2))
    if len(blob) < 32 + 12 + 16:
        raise ValueError("sealed blob too short")
    eph_pk, nonce, ct = blob[:32], blob[32:44], blob[44:]
    sk = X25519PrivateKey.from_private_bytes(private_raw)
    recipient_pk = sk.public_key().public_bytes_raw()
    shared = sk.exchange(X25519PublicKey.from_public_bytes(eph_pk))
    key = _derive_key(shared, eph_pk, recipient_pk)
    return AESGCM(key).decrypt(nonce, ct, b"llmworld-mail-e2e-v2")


def is_e2e(value: Optional[str]) -> bool:
    return isinstance(value, str) and value.startswith("enc:v2:")


# --- optional HTTP helpers (stdlib) ---

def register_public_key(
    *,
    base_url: str,
    api_key: str,
    inbox_id: str,
    public_raw: bytes,
    kid: str,
) -> dict:
    import urllib.request

    body = json.dumps(
        {
            "alg": ALG,
            "kid": kid,
            "public_key": public_key_b64(public_raw),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/v0/extensions/llmworld/inboxes/{inbox_id}/crypto/keys",
        data=body,
        method="PUT",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_recipient_key(*, base_url: str, api_key: str, email: str) -> dict:
    import urllib.parse
    import urllib.request

    q = urllib.parse.urlencode({"email": email})
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/v0/extensions/llmworld/crypto/keys?{q}",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))
