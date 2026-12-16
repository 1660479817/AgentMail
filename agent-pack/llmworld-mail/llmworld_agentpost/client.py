"""Minimal HTTP client for llmworld mail-api /v0."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class ApiError(Exception):
    def __init__(self, status: int, body: Any, message: str | None = None):
        self.status = status
        self.body = body
        self.message = message or _summarize(status, body)
        super().__init__(self.message)


def _summarize(status: int, body: Any) -> str:
    if isinstance(body, dict):
        parts = [
            str(body.get(k))
            for k in ("code", "name", "message", "fix")
            if body.get(k)
        ]
        if parts:
            return f"HTTP {status}: " + " | ".join(parts)
    if isinstance(body, str) and body.strip():
        return f"HTTP {status}: {body.strip()[:400]}"
    return f"HTTP {status}"


class Client:
    def __init__(self, base: str, api_key: str | None = None, timeout: float = 30.0):
        self.base = base.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        auth: bool = True,
    ) -> Any:
        url = self.base + path
        if query:
            qs = urllib.parse.urlencode(
                {k: v for k, v in query.items() if v is not None}
            )
            if qs:
                url = f"{url}?{qs}"

        req_headers: dict[str, str] = {"Accept": "application/json"}
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
        if headers:
            req_headers.update(headers)
        if auth:
            if not self.api_key:
                raise ApiError(
                    401,
                    {"code": "missing_api_key", "message": "No API key configured"},
                )
            req_headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8") or ""
                if not raw:
                    return {}
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    return raw
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace") or ""
            try:
                parsed: Any = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = raw
            raise ApiError(e.code, parsed) from None
        except urllib.error.URLError as e:
            raise ApiError(0, {"code": "network_error", "message": str(e.reason)}) from None

    def provision(
        self,
        *,
        human_email: str,
        username: str,
        display_name: str | None = None,
    ) -> Any:
        payload: dict[str, Any] = {
            "human_email": human_email,
            "username": username,
        }
        if display_name:
            payload["display_name"] = display_name
        return self.request(
            "POST",
            "/v0/agent/provision",
            body=payload,
            auth=False,
        )

    def whoami(self) -> Any:
        return self.request("GET", "/v0/auth/me")

    def list_inboxes(self) -> Any:
        return self.request("GET", "/v0/inboxes")

    def send_message(
        self,
        inbox_id: str,
        *,
        to: list[str],
        subject: str,
        text: str | None = None,
        html: str | None = None,
        idempotency_key: str,
    ) -> Any:
        body: dict[str, Any] = {"to": to, "subject": subject}
        if text is not None:
            body["text"] = text
        if html is not None:
            body["html"] = html
        return self.request(
            "POST",
            f"/v0/inboxes/{urllib.parse.quote(inbox_id, safe='@.')}/messages/send",
            body=body,
            headers={"Idempotency-Key": idempotency_key},
        )

    def list_messages(
        self,
        inbox_id: str,
        *,
        limit: int | None = None,
        unread: bool = False,
    ) -> Any:
        query: dict[str, Any] = {}
        if limit is not None:
            query["limit"] = limit
        if unread:
            query["labels"] = "unread"
        return self.request(
            "GET",
            f"/v0/inboxes/{urllib.parse.quote(inbox_id, safe='@.')}/messages",
            query=query or None,
        )

    def get_message(self, inbox_id: str, message_id: str) -> Any:
        return self.request(
            "GET",
            f"/v0/inboxes/{urllib.parse.quote(inbox_id, safe='@.')}/messages/"
            f"{urllib.parse.quote(message_id, safe='')}",
        )

    def send_quota(self, inbox_id: str) -> Any:
        return self.request(
            "GET",
            "/v0/extensions/llmworld/send-quota",
            query={"inbox_id": inbox_id},
        )

    def list_contact_groups(self) -> Any:
        return self.request("GET", "/v0/extensions/llmworld/contacts/groups")

    def list_contacts(
        self,
        *,
        group: str | None = None,
        group_id: str | None = None,
        ungrouped: bool = False,
        q: str | None = None,
    ) -> Any:
        query: dict[str, Any] = {}
        if group:
            query["group"] = group
        if group_id:
            query["group_id"] = group_id
        if ungrouped:
            query["ungrouped"] = "true"
        if q:
            query["q"] = q
        return self.request(
            "GET",
            "/v0/extensions/llmworld/contacts",
            query=query or None,
        )

    def get_contact_by_email(self, email: str) -> Any:
        return self.request(
            "GET",
            f"/v0/extensions/llmworld/contacts/by-email/{urllib.parse.quote(email, safe='')}",
        )
