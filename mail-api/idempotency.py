from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import time
from typing import Any, Optional

from fastapi import Request
from fastapi.responses import JSONResponse

from errors import raise_error

# Process-local idempotency cache (replaces SQLite idempotency table).
_TTL_SEC = 3600
_MAX = 4096
_lock = threading.Lock()
# key → (ts, status_code, body, body_hash)
_CACHE: dict[str, tuple[float, int, Any, str]] = {}

# Per-key asyncio locks so concurrent identical Idempotency-Key requests serialize.
_async_guards: dict[str, asyncio.Lock] = {}
_async_guards_meta = asyncio.Lock()


def get_idempotency_key(request: Request) -> Optional[str]:
    return request.headers.get("Idempotency-Key") or request.headers.get("idempotency-key")


def hash_body(payload: Any) -> str:
    """Stable hash of request body for conflict detection."""
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _ck(scope: str, key: str) -> str:
    return f"{scope}\0{key}"


def _prune(now: float) -> None:
    expired = [k for k, (ts, *_) in _CACHE.items() if now - ts > _TTL_SEC]
    for k in expired:
        _CACHE.pop(k, None)
    while len(_CACHE) > _MAX:
        oldest = min(_CACHE.items(), key=lambda kv: kv[1][0])[0]
        _CACHE.pop(oldest, None)


def remember(
    store,
    scope: str,
    key: str,
    status_code: int,
    body: Any,
    *,
    body_hash: str,
) -> None:
    del store  # API compat; no longer persisted
    now = time.time()
    with _lock:
        _prune(now)
        _CACHE[_ck(scope, key)] = (now, status_code, body, body_hash)


def lookup(
    store,
    scope: str,
    key: str,
    *,
    body_hash: str,
) -> Optional[JSONResponse]:
    """Same key + same hash → cached response; same key + different hash → 409."""
    del store
    now = time.time()
    with _lock:
        _prune(now)
        row = _CACHE.get(_ck(scope, key))
    if not row:
        return None
    _, status_code, body, stored_hash = row
    if stored_hash != body_hash:
        raise_error(
            409,
            "conflict",
            "Idempotency-Key reused with a different request body",
            code="idempotency_conflict",
            fix="Use a new Idempotency-Key for a different payload, or retry the exact same body",
        )
    return JSONResponse(status_code=status_code, content=body)


async def guard(scope: str, key: str) -> asyncio.Lock:
    """Return an asyncio.Lock for this idempotency scope+key (create if needed)."""
    ck = _ck(scope, key)
    async with _async_guards_meta:
        lock = _async_guards.get(ck)
        if lock is None:
            lock = asyncio.Lock()
            _async_guards[ck] = lock
        return lock
