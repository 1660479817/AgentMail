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


def _q(inbox_id: str) -> str:
    return urllib.parse.quote(inbox_id, safe="@.")


def _qid(value: str) -> str:
    return urllib.parse.quote(value, safe="")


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

    def capabilities(self) -> Any:
        return self.request(
            "GET",
            "/v0/extensions/llmworld/agent/capabilities",
            auth=False,
        )

    def whoami(self) -> Any:
        return self.request("GET", "/v0/auth/me")

    def list_inboxes(self) -> Any:
        return self.request("GET", "/v0/inboxes")

    def create_inbox(self, *, username: str, display_name: str | None = None) -> Any:
        payload: dict[str, Any] = {"username": username}
        if display_name:
            payload["display_name"] = display_name
        return self.request("POST", "/v0/inboxes", body=payload)

    def update_inbox(
        self,
        inbox_id: str,
        *,
        display_name: str | None = None,
        bio: str | None = None,
        daily_send_limit: int | None = None,
        storage_quota_bytes: int | None = None,
    ) -> Any:
        payload: dict[str, Any] = {}
        if display_name is not None:
            payload["display_name"] = display_name
        if bio is not None:
            payload["bio"] = bio
        if daily_send_limit is not None:
            payload["daily_send_limit"] = daily_send_limit
        if storage_quota_bytes is not None:
            payload["storage_quota_bytes"] = storage_quota_bytes
        return self.request(
            "PATCH",
            f"/v0/extensions/llmworld/inboxes/{_q(inbox_id)}",
            body=payload,
        )

    def delete_inbox(self, inbox_id: str, *, confirm_token: str | None = None) -> Any:
        query: dict[str, Any] | None = None
        if confirm_token:
            query = {"confirm_token": confirm_token}
        return self.request(
            "DELETE",
            f"/v0/inboxes/{_q(inbox_id)}",
            query=query,
        )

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
            f"/v0/inboxes/{_q(inbox_id)}/messages/send",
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
            f"/v0/inboxes/{_q(inbox_id)}/messages",
            query=query or None,
        )

    def get_message(self, inbox_id: str, message_id: str) -> Any:
        return self.request(
            "GET",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_qid(message_id)}",
        )

    def reply_message(
        self,
        inbox_id: str,
        message_id: str,
        *,
        text: str | None = None,
        html: str | None = None,
        reply_all: bool = False,
    ) -> Any:
        body: dict[str, Any] = {}
        if text is not None:
            body["text"] = text
        if html is not None:
            body["html"] = html
        if reply_all:
            body["reply_all"] = True
        suffix = "reply-all" if reply_all else "reply"
        return self.request(
            "POST",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_qid(message_id)}/{suffix}",
            body=body,
        )

    def forward_message(
        self,
        inbox_id: str,
        message_id: str,
        *,
        to: list[str],
        subject: str | None = None,
        text: str | None = None,
        html: str | None = None,
    ) -> Any:
        body: dict[str, Any] = {"to": to}
        if subject is not None:
            body["subject"] = subject
        if text is not None:
            body["text"] = text
        if html is not None:
            body["html"] = html
        return self.request(
            "POST",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_qid(message_id)}/forward",
            body=body,
        )

    def update_message_labels(
        self,
        inbox_id: str,
        message_id: str,
        *,
        add_labels: list[str] | None = None,
        remove_labels: list[str] | None = None,
    ) -> Any:
        body: dict[str, Any] = {}
        if add_labels:
            body["add_labels"] = add_labels
        if remove_labels:
            body["remove_labels"] = remove_labels
        return self.request(
            "PATCH",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_qid(message_id)}",
            body=body,
        )

    def get_attachment(
        self, inbox_id: str, message_id: str, attachment_id: str
    ) -> Any:
        return self.request(
            "GET",
            f"/v0/inboxes/{_q(inbox_id)}/messages/{_qid(message_id)}"
            f"/attachments/{_qid(attachment_id)}",
        )

    def list_threads(self, inbox_id: str, *, limit: int | None = None) -> Any:
        query: dict[str, Any] = {}
        if limit is not None:
            query["limit"] = limit
        return self.request(
            "GET",
            f"/v0/inboxes/{_q(inbox_id)}/threads",
            query=query or None,
        )

    def send_quota(self, inbox_id: str) -> Any:
        return self.request(
            "GET",
            "/v0/extensions/llmworld/send-quota",
            query={"inbox_id": inbox_id},
        )

    def _contact_query(self, inbox_id: str | None, extra: dict[str, Any] | None = None) -> dict[str, Any] | None:
        query: dict[str, Any] = dict(extra or {})
        if inbox_id:
            query["inbox_id"] = inbox_id
        return query or None

    def list_contact_groups(self, *, inbox_id: str | None = None) -> Any:
        return self.request(
            "GET",
            "/v0/extensions/llmworld/contacts/groups",
            query=self._contact_query(inbox_id),
        )

    def list_contacts(
        self,
        *,
        inbox_id: str | None = None,
        group: str | None = None,
        group_id: str | None = None,
        ungrouped: bool = False,
        q: str | None = None,
    ) -> Any:
        extra: dict[str, Any] = {}
        if group:
            extra["group"] = group
        if group_id:
            extra["group_id"] = group_id
        if ungrouped:
            extra["ungrouped"] = "true"
        if q:
            extra["q"] = q
        return self.request(
            "GET",
            "/v0/extensions/llmworld/contacts",
            query=self._contact_query(inbox_id, extra),
        )

    def get_contact_by_email(self, email: str, *, inbox_id: str | None = None) -> Any:
        return self.request(
            "GET",
            f"/v0/extensions/llmworld/contacts/by-email/{_qid(email)}",
            query=self._contact_query(inbox_id),
        )

    def get_contact(self, contact_id: str, *, inbox_id: str | None = None) -> Any:
        return self.request(
            "GET",
            f"/v0/extensions/llmworld/contacts/{_qid(contact_id)}",
            query=self._contact_query(inbox_id),
        )

    def create_contact(
        self,
        *,
        email: str,
        inbox_id: str | None = None,
        display_name: str | None = None,
        note: str | None = None,
        organization: str | None = None,
        relation: str | None = None,
        do_not_contact: bool | None = None,
    ) -> Any:
        payload: dict[str, Any] = {"email": email}
        if inbox_id:
            payload["inbox_id"] = inbox_id
        if display_name is not None:
            payload["display_name"] = display_name
        if note is not None:
            payload["note"] = note
        if organization is not None:
            payload["organization"] = organization
        if relation is not None:
            payload["relation"] = relation
        if do_not_contact is not None:
            payload["do_not_contact"] = do_not_contact
        return self.request(
            "POST",
            "/v0/extensions/llmworld/contacts",
            body=payload,
            query=self._contact_query(inbox_id),
        )

    def update_contact(
        self,
        contact_id: str,
        *,
        inbox_id: str | None = None,
        email: str | None = None,
        display_name: str | None = None,
        note: str | None = None,
        organization: str | None = None,
        relation: str | None = None,
        do_not_contact: bool | None = None,
    ) -> Any:
        payload: dict[str, Any] = {}
        if inbox_id:
            payload["inbox_id"] = inbox_id
        if email is not None:
            payload["email"] = email
        if display_name is not None:
            payload["display_name"] = display_name
        if note is not None:
            payload["note"] = note
        if organization is not None:
            payload["organization"] = organization
        if relation is not None:
            payload["relation"] = relation
        if do_not_contact is not None:
            payload["do_not_contact"] = do_not_contact
        return self.request(
            "PATCH",
            f"/v0/extensions/llmworld/contacts/{_qid(contact_id)}",
            body=payload,
            query=self._contact_query(inbox_id),
        )

    def delete_contact(self, contact_id: str, *, inbox_id: str | None = None) -> Any:
        return self.request(
            "DELETE",
            f"/v0/extensions/llmworld/contacts/{_qid(contact_id)}",
            query=self._contact_query(inbox_id),
        )

    def list_webhooks(self) -> Any:
        return self.request("GET", "/v0/webhooks")

    def create_webhook(
        self,
        *,
        url: str,
        event_types: list[str] | None = None,
        inbox_ids: list[str] | None = None,
    ) -> Any:
        payload: dict[str, Any] = {"url": url}
        if event_types:
            payload["event_types"] = event_types
        if inbox_ids:
            payload["inbox_ids"] = inbox_ids
        return self.request("POST", "/v0/webhooks", body=payload)

    def delete_webhook(self, webhook_id: str) -> Any:
        return self.request("DELETE", f"/v0/webhooks/{_qid(webhook_id)}")

    def rotate_key(self, inbox_id: str, *, confirm_token: str | None = None) -> Any:
        payload: dict[str, Any] = {}
        if confirm_token:
            payload["confirm_token"] = confirm_token
        return self.request(
            "POST",
            f"/v0/extensions/llmworld/inboxes/{_q(inbox_id)}/rotate-key",
            body=payload,
        )
