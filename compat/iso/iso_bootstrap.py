"""Bootstrap mail-api for local isolated testing (no Mailu / no real SMTP).

Usage:
  cd AgentMail && mail-api/.venv/bin/python -m compat.iso.iso_bootstrap
  # or: ISO_PORT=18091 ... iso_bootstrap serves uvicorn
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIL_API = ROOT / "mail-api"
WORK = Path(__file__).resolve().parent / ".work"
WORK.mkdir(parents=True, exist_ok=True)

# Isolated paths — never touch production DB.
os.environ["MAIL_API_DIR"] = str(WORK)
os.environ["MAIL_API_DB"] = str(WORK / "mail_api.iso.db")
os.environ["MAIL_API_ATTACH_DIR"] = str(WORK / "attachments")
os.environ["MAIL_API_SPECS"] = str(ROOT / "specs")
os.environ["PUBLIC_BASE_URL"] = os.environ.get("ISO_PUBLIC_BASE", "http://127.0.0.1:18091")
os.environ["MAIL_DOMAIN"] = "llmworld.net"
os.environ["DEFAULT_ORG_ID"] = "org_iso_test"
os.environ["INBOUND_SYNC_ENABLED"] = "0"
os.environ["RETENTION_CLEANUP_ENABLED"] = "0"
os.environ["AT_REST_ENCRYPTION"] = "0"
os.environ["V1_SHIM_ENABLED"] = "0"
os.environ["SMTP_POLICY_ENABLED"] = "0"
os.environ.pop("MAILU_API_BASE", None)
os.environ.pop("MAILU_API_TOKEN", None)
os.environ["MAIL_API_INTERNAL_BASE"] = os.environ.get(
    "MAIL_API_INTERNAL_BASE", "http://127.0.0.1:18091"
)

sys.path.insert(0, str(MAIL_API))

# Wipe previous iso DB for a clean slate unless ISO_KEEP_DB=1.
if os.environ.get("ISO_KEEP_DB") != "1":
    db = Path(os.environ["MAIL_API_DB"])
    if db.exists():
        db.unlink()
    for side in (f"{db}-wal", f"{db}-shm"):
        p = Path(side)
        if p.exists():
            p.unlink()

CAPTURE: dict = {"emails": [], "mailboxes": {}}
_KEY_FILE = WORK / "last_api_key.txt"
_EMAIL_FILE = WORK / "last_email.json"


def _fake_provision_mailbox(email: str, password: str) -> None:
    CAPTURE["mailboxes"][email.lower()] = password


def _fake_deprovision_mailbox(email: str) -> None:
    CAPTURE["mailboxes"].pop((email or "").lower(), None)


def _fake_build_and_send(**kwargs):
    CAPTURE["emails"].append(kwargs)
    try:
        import json as _json

        _EMAIL_FILE.write_text(_json.dumps(kwargs, default=str), encoding="utf-8")
        text = kwargs.get("text") or ""
        m = re.search(r"(sk-[A-Za-z0-9_-]+)", text)
        if m:
            _KEY_FILE.write_text(m.group(1) + "\n", encoding="utf-8")
    except Exception:
        pass
    mid = kwargs.get("message_id") or "<iso-test@llmworld.net>"
    return mid


def _install_mocks() -> None:
    import services.mail_send as mail_send
    import services.mailu_client as mailu
    import services.mail_policy as mail_policy

    mail_send.build_and_send = _fake_build_and_send  # type: ignore[assignment]
    mailu.provision_mailbox = _fake_provision_mailbox  # type: ignore[assignment]
    mailu.deprovision_mailbox = _fake_deprovision_mailbox  # type: ignore[assignment]
    mailu.mailu_from_env = lambda: None  # type: ignore[assignment]

    # Skip MX / deliverability DNS in iso (offline-friendly).
    _orig = mail_policy.validate_recipient

    def _validate(addr: str, check_deliverability: bool = False):
        return _orig(addr, check_deliverability=False)

    mail_policy.validate_recipient = _validate  # type: ignore[assignment]


_install_mocks()

from main import app  # noqa: E402  — after env + mocks

# Re-bind names imported by-value before our patch (contacts etc.).
try:
    import services.contacts as contacts
    import services.mail_policy as mail_policy

    contacts.validate_recipient = mail_policy.validate_recipient  # type: ignore[attr-defined]
except Exception:
    pass


def last_api_key_from_email() -> str | None:
    for mail in reversed(CAPTURE["emails"]):
        text = mail.get("text") or ""
        m = re.search(r"(sk-[A-Za-z0-9_-]+)", text)
        if m:
            return m.group(1)
    return None


def main() -> None:
    import uvicorn

    port = int(os.environ.get("ISO_PORT", "18091"))
    print(f"[iso] serving mail-api on 127.0.0.1:{port} db={os.environ['MAIL_API_DB']}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
