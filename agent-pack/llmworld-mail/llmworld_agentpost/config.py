"""Local credentials and base URL resolution."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULT_BASE = "https://agentmail.llmworld.net"
CONFIG_DIR = Path.home() / ".llmworld"
CREDENTIALS_PATH = CONFIG_DIR / "credentials.json"


def ensure_config_dir() -> Path:
    CONFIG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    return CONFIG_DIR


def load_credentials() -> dict[str, Any]:
    if not CREDENTIALS_PATH.is_file():
        return {}
    try:
        data = json.loads(CREDENTIALS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_credentials(data: dict[str, Any]) -> Path:
    ensure_config_dir()
    CREDENTIALS_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    try:
        CREDENTIALS_PATH.chmod(0o600)
    except OSError:
        pass
    return CREDENTIALS_PATH


def set_api_key(api_key: str, *, base: str | None = None) -> Path:
    data = load_credentials()
    data["api_key"] = api_key.strip()
    if base:
        data["base"] = base.rstrip("/")
    elif "base" not in data:
        data["base"] = DEFAULT_BASE
    return save_credentials(data)


def resolve_base(cli_base: str | None = None) -> str:
    if cli_base:
        return cli_base.rstrip("/")
    env = os.environ.get("MAIL_API_BASE", "").strip()
    if env:
        return env.rstrip("/")
    stored = load_credentials().get("base")
    if isinstance(stored, str) and stored.strip():
        return stored.strip().rstrip("/")
    return DEFAULT_BASE


def resolve_api_key(cli_key: str | None = None) -> str | None:
    if cli_key and cli_key.strip():
        return cli_key.strip()
    for env_name in ("AGENTPOST_API_KEY", "AGENTMAIL_API_KEY", "MAIL_API_KEY"):
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    stored = load_credentials().get("api_key")
    if isinstance(stored, str) and stored.strip():
        return stored.strip()
    return None
