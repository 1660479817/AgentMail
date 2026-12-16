"""Thin client for Mailu Admin REST API (used by mail-api provisioning).

Also heals / archives on-disk maildirs so retired+recreated addresses do not
leave Permission denied (451) from stale Dovecot UIDs.
"""

from __future__ import annotations

import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

import httpx

from config import ENV

log = logging.getLogger("mailu_client")

_HOME_SAFE = re.compile(r"^/[A-Za-z0-9._@+/-]+$")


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
                    time.sleep(2**attempt)
                    continue
                raise
        if last_err:
            raise last_err


def mailu_from_env() -> Optional[MailuClient]:
    base = (ENV.get("MAILU_API_BASE") or "").strip()
    token = (ENV.get("MAILU_API_TOKEN") or "").strip()
    host = (ENV.get("MAILU_API_HOST") or "agentmail.llmworld.net").strip()
    if not base or not token:
        return None
    return MailuClient(base, token, host)


def _imap_container() -> str:
    return (ENV.get("MAILU_IMAP_CONTAINER") or "mailu-imap-1").strip()


def _mail_root_host() -> Path:
    # Host bind for Mailu maildir (container /mail).
    return Path((ENV.get("MAILU_MAIL_ROOT") or "/mailu/mail").strip())


def _docker_imap(args: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    cmd = ["docker", "exec", "-u", "0", _imap_container(), *args]
    return subprocess.run(
        cmd,
        check=check,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _parse_doveadm_user(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    wanted = {"uid", "gid", "home", "mail_path", "email"}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if "\t" in line:
            field, value = line.split("\t", 1)
        else:
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            field, value = parts
        field, value = field.strip(), value.strip()
        if field == "field" and value == "value":
            continue
        if field in wanted:
            out[field] = value
    return out


def doveadm_user_fields(email: str) -> Optional[dict[str, str]]:
    """Return uid/gid/home for email via doveadm inside the imap container."""
    email = (email or "").strip().lower()
    if not email or "@" not in email:
        return None
    try:
        proc = _docker_imap(["doveadm", "user", email])
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("doveadm user failed for %s: %s", email, e)
        return None
    if proc.returncode != 0:
        log.warning(
            "doveadm user %s rc=%s stderr=%s",
            email,
            proc.returncode,
            (proc.stderr or "")[:300],
        )
        return None
    fields = _parse_doveadm_user(proc.stdout or "")
    if not fields.get("uid") or not fields.get("home"):
        # try combined stdout+stderr (some builds mix)
        fields = _parse_doveadm_user((proc.stdout or "") + "\n" + (proc.stderr or ""))
    if not fields.get("uid") or not fields.get("home"):
        log.warning("doveadm user %s missing uid/home: %s", email, fields)
        return None
    return fields


def _safe_home(home: str) -> Optional[str]:
    home = (home or "").strip()
    if not home.startswith("/"):
        home = "/" + home.lstrip("/")
    if not _HOME_SAFE.match(home):
        return None
    if ".." in home.split("/"):
        return None
    return home


def _container_mail_path(home: str) -> Optional[str]:
    home = _safe_home(home)
    if not home:
        return None
    return "/mail" + home


def _host_mail_path(home: str) -> Optional[Path]:
    home = _safe_home(home)
    if not home:
        return None
    root = _mail_root_host().resolve()
    path = (root / home.lstrip("/")).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    return path


def _find_home_by_localpart(email: str) -> Optional[str]:
    """Fallback when doveadm is unavailable: locate …/domain/xx/localpart."""
    email = (email or "").strip().lower()
    if "@" not in email:
        return None
    local, _, domain = email.partition("@")
    if not local or not domain or "/" in local or "/" in domain:
        return None
    root = _mail_root_host() / domain
    if not root.is_dir():
        return None
    matches = [p for p in root.glob(f"*/{local}") if p.is_dir()]
    if len(matches) != 1:
        return None
    rel = matches[0].relative_to(_mail_root_host())
    return "/" + str(rel)


def heal_maildir_ownership(email: str) -> bool:
    """Idempotent chown of maildir to doveadm uid/gid. Returns True on success."""
    fields = doveadm_user_fields(email)
    if not fields:
        return False
    uid, gid, home = fields.get("uid"), fields.get("gid") or fields.get("uid"), fields.get("home")
    cpath = _container_mail_path(home or "")
    if not uid or not gid or not cpath:
        return False
    try:
        # Ensure tree exists with correct owner even if Mailu has not written yet.
        _docker_imap(["mkdir", "-p", cpath], check=False)
        proc = _docker_imap(["chown", "-R", f"{uid}:{gid}", cpath], check=False)
        if proc.returncode != 0:
            log.warning(
                "chown failed email=%s path=%s stderr=%s",
                email,
                cpath,
                (proc.stderr or "")[:300],
            )
            return False
        _docker_imap(["chmod", "700", cpath], check=False)
        log.info("healed maildir ownership email=%s uid=%s path=%s", email, uid, cpath)
        return True
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("heal maildir failed email=%s: %s", email, e)
        return False


def archive_maildir(email: str, *, home: Optional[str] = None) -> Optional[str]:
    """Move maildir aside so recreate cannot inherit a stale UID tree.

    Prefer ``home`` captured before Mailu user delete. Returns archived path or None.
    """
    email = (email or "").strip().lower()
    if not home:
        fields = doveadm_user_fields(email)
        home = (fields or {}).get("home") or _find_home_by_localpart(email)
    cpath = _container_mail_path(home or "")
    if not cpath:
        log.info("archive skip email=%s (no home)", email)
        return None
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    local = email.split("@", 1)[0]
    dest = f"/mail/.retired/{local}-{ts}"
    try:
        exists = _docker_imap(["test", "-d", cpath])
        if exists.returncode != 0:
            log.info("archive skip email=%s path=%s (missing)", email, cpath)
            return None
        _docker_imap(["mkdir", "-p", "/mail/.retired"], check=False)
        proc = _docker_imap(["mv", cpath, dest], check=False)
        if proc.returncode != 0:
            # Fallback: rm -rf if mv fails (e.g. cross-device); prefer archive.
            log.warning(
                "archive mv failed email=%s -> %s stderr=%s; trying rm",
                email,
                dest,
                (proc.stderr or "")[:300],
            )
            rm = _docker_imap(["rm", "-rf", cpath], check=False)
            if rm.returncode != 0:
                log.warning("archive rm failed email=%s stderr=%s", email, (rm.stderr or "")[:300])
                return None
            log.info("removed stale maildir email=%s path=%s", email, cpath)
            return "removed:" + cpath
        log.info("archived maildir email=%s %s -> %s", email, cpath, dest)
        return dest
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("archive maildir failed email=%s: %s", email, e)
        return None


def provision_mailbox(email: str, password: str) -> None:
    """Create/update Mailu user, then heal maildir ownership."""
    client = mailu_from_env()
    if client is None:
        raise RuntimeError("MAILU_API_BASE/TOKEN not configured")
    client.ensure_user(email, password, comment="llmworld-mail-api")
    if not heal_maildir_ownership(email):
        log.warning("provisioned %s but maildir ownership heal did not confirm", email)


def deprovision_mailbox(email: str) -> None:
    """Delete Mailu user and archive leftover maildir (stale UID safety)."""
    client = mailu_from_env()
    if client is None:
        return
    email = (email or "").strip().lower()
    home: Optional[str] = None
    fields = doveadm_user_fields(email)
    if fields:
        home = fields.get("home")
    else:
        home = _find_home_by_localpart(email)
    try:
        client.delete_user(email)
    except MailuError as e:
        if e.status != 404:
            raise
    archive_maildir(email, home=home)
