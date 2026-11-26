"""Thin client for Mailu Admin REST API (used by mail-api provisioning)."""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import quote

import httpx

from config import ENV


class MailuError(Exception):
    def __init__(self, status: int, message: str, payload: Any = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.payload = payload


class MailuClient:
    def __init__(self, base: str, token: str, host_header: str):
        self.base = base.rstrip("/")
        self.token = token
        self.host_header = host_header

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.base,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Host": self.host_header,
                "Content-Type": "application/json",
            },
            verify=False,
            timeout=30.0,
            follow_redirects=False,
        )

    def _handle(self, r: httpx.Response) -> Any:
        if r.status_code >= 400:
            try:
                payload = r.json()
                msg = payload.get("message") or payload.get("error") or r.text
            except Exception:
                payload, msg = None, r.text
            raise MailuError(r.status_code, str(msg), payload)
        if r.status_code == 204 or not r.content:
            return None
        return r.json()

    def get_user(self, email: str) -> Optional[dict]:
        with self._client() as c:
            r = c.get(f"/user/{quote(email, safe='@')}")
            if r.status_code == 404:
                return None
            return self._handle(r)

    def create_user(self, email: str, raw_password: str, comment: str = "") -> dict:
        body = {
            "email": email,
            "raw_password": raw_password,
            "enabled": True,
            "comment": comment,
            "change_pw_next_login": False,
        }
        with self._client() as c:
            return self._handle(c.post("/user", json=body))

    def update_user(self, email: str, **fields: Any) -> dict:
        with self._client() as c:
            return self._handle(c.patch(f"/user/{quote(email, safe='@')}", json=fields))

    def set_enabled(self, email: str, enabled: bool) -> dict:
        return self.update_user(email, enabled=enabled)

    def set_password(self, email: str, raw_password: str) -> dict:
        return self.update_user(email, raw_password=raw_password)

    def delete_user(self, email: str) -> None:
        with self._client() as c:
            r = c.delete(f"/user/{quote(email, safe='@')}")
            if r.status_code in (404, 204):
                return
            self._handle(r)

    def ensure_user(self, email: str, raw_password: str, comment: str = "mail-api") -> None:
        import time

        last_err: Exception | None = None
        for attempt in range(5):
            try:
                existing = self.get_user(email)
                if existing is None:
                    self.create_user(email, raw_password, comment=comment)
                else:
                    self.set_password(email, raw_password)
                    if not existing.get("enabled", True):
                        self.set_enabled(email, True)
                return
            except MailuError as e:
                last_err = e
                if e.status == 429 or "rate-limit" in (e.message or "").lower():
                    time.sleep(2 ** attempt)
                    continue
                raise
        if last_err:
            raise last_err


def mailu_from_env() -> Optional[MailuClient]:
    base = (ENV.get("MAILU_API_BASE") or "").strip()
    token = (ENV.get("MAILU_API_TOKEN") or "").strip()
    host = (ENV.get("MAILU_API_HOST") or "mail.llmworld.net").strip()
    if not base or not token:
        return None
    return MailuClient(base, token, host)


def provision_mailbox(email: str, password: str) -> None:
    """Create/update Mailu user. Raises MailuError or RuntimeError if not configured."""
    client = mailu_from_env()
    if client is None:
        raise RuntimeError("MAILU_API_BASE/TOKEN not configured")
    client.ensure_user(email, password, comment="llmworld-mail-api")


def deprovision_mailbox(email: str) -> None:
    """Delete Mailu user if configured. Missing user is ok."""
    client = mailu_from_env()
    if client is None:
        return
    try:
        client.delete_user(email)
    except MailuError as e:
        if e.status != 404:
            raise
