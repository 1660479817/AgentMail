from __future__ import annotations

import os
from pathlib import Path


APP_DIR = Path(os.environ.get("MAIL_API_DIR", Path(__file__).resolve().parent))
ENV_FILE = APP_DIR / ".env"
DB_PATH = Path(os.environ.get("MAIL_API_DB", APP_DIR / "mail_api.db"))
ATTACH_DIR = Path(os.environ.get("MAIL_API_ATTACH_DIR", APP_DIR / "attachments"))
_SPECS_CANDIDATES = [
    Path(os.environ["MAIL_API_SPECS"]) if os.environ.get("MAIL_API_SPECS") else None,
    APP_DIR / "specs",
    Path(__file__).resolve().parent.parent / "specs",
]
SPECS_DIR = next((p for p in _SPECS_CANDIDATES if p and p.exists()), APP_DIR / "specs")
# Optional one-shot import source; ops no longer mounts legacy admin-api.
_LEGACY_ADMIN_DIR = Path(os.environ.get("LEGACY_ADMIN_DIR", "/opt/mail-admin-api"))
LEGACY_ADMIN_DB = Path(
    os.environ.get("LEGACY_ADMIN_DB", str(_LEGACY_ADMIN_DIR / "admin.db"))
)


def _load_env() -> dict[str, str]:
    data: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip().strip('"').strip("'")
    for k in (
        "MAIL_DOMAIN",
        "PUBLIC_BASE_URL",
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_USER",
        "SMTP_PASS",
        "MAIL_FROM",
        "MAILU_API_BASE",
        "MAILU_API_TOKEN",
        "MAILU_API_HOST",
        "DEFAULT_ORG_ID",
        "V1_SHIM_ENABLED",
        "IMAP_REQUIRE_UNRESTRICTED_KEY",
        "MAIL_API_DB",
        "MAIL_API_ATTACH_DIR",
        "INBOUND_SYNC_ENABLED",
        "INBOUND_SYNC_INTERVAL_SEC",
        "IMAP_HOST",
        "IMAP_PORT",
        "RETENTION_CLEANUP_ENABLED",
        "RETENTION_CLEANUP_INTERVAL_SEC",
        "INTERNAL_AUTH_SECRET",
        "MAIL_API_SECRET",
        "OPS_ORG_IDS",
        "AT_REST_KEY",
        "AT_REST_ENCRYPTION",
        "SMTP_POLICY_ENABLED",
        "SMTP_POLICY_PORT",
        "SMTP_POLICY_BIND",
        "SMTP_POLICY_CHECK_URL",
    ):
        if k in os.environ:
            data[k] = os.environ[k]
    return data


ENV = _load_env()
MAIL_DOMAIN = ENV.get("MAIL_DOMAIN", "llmworld.net").lower()
PUBLIC_BASE = ENV.get("PUBLIC_BASE_URL", "https://agentmail.llmworld.net").rstrip("/")
DEFAULT_ORG_ID = ENV.get("DEFAULT_ORG_ID", "org_llmworld")
V1_SHIM_ENABLED = ENV.get("V1_SHIM_ENABLED", "1") not in ("0", "false", "False")
IMAP_REQUIRE_UNRESTRICTED_KEY = ENV.get("IMAP_REQUIRE_UNRESTRICTED_KEY", "0") not in (
    "0",
    "false",
    "False",
)
INTERNAL_AUTH_SECRET = ENV.get("INTERNAL_AUTH_SECRET") or ENV.get("MAIL_API_SECRET") or ""
INBOUND_SYNC_ENABLED = ENV.get("INBOUND_SYNC_ENABLED", "1") not in ("0", "false", "False")


def ops_org_ids() -> set[str]:
    """Organizations whose unrestricted keys may access /ops."""
    raw = (ENV.get("OPS_ORG_IDS") or os.environ.get("OPS_ORG_IDS") or "").strip()
    if raw:
        return {x.strip() for x in raw.split(",") if x.strip()}
    return {DEFAULT_ORG_ID, "org_llmworld"}
