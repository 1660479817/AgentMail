"""Load agent_capabilities.yaml — single catalog for CLI / MCP / discovery."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_CATALOG_PATH = Path(__file__).resolve().parent.parent / "agent_capabilities.yaml"


@lru_cache(maxsize=1)
def load_catalog() -> dict[str, Any]:
    raw = _CATALOG_PATH.read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}
    if not isinstance(data, dict):
        return {"version": "0", "capabilities": []}
    caps = data.get("capabilities") or []
    if not isinstance(caps, list):
        caps = []
    data["capabilities"] = caps
    return data


def list_capabilities(*, include_http: bool = True) -> dict[str, Any]:
    cat = load_catalog()
    out_caps: list[dict[str, Any]] = []
    for c in cat.get("capabilities") or []:
        if not isinstance(c, dict):
            continue
        item: dict[str, Any] = {
            "id": c.get("id"),
            "risk": c.get("risk"),
            "perm": c.get("perm"),
            "confirm": bool(c.get("confirm")),
            "cli": (c.get("cli") or {}).get("command"),
            "mcp": (c.get("mcp") or {}).get("name"),
        }
        if include_http and c.get("http"):
            item["http"] = c["http"]
        out_caps.append(item)
    return {
        "version": cat.get("version") or "0",
        "base_url": cat.get("base_url") or "https://agentmail.llmworld.net",
        "count": len(out_caps),
        "capabilities": out_caps,
        "docs": {
            "llms_txt": "https://agentmail.llmworld.net/llms.txt",
            "agent_openapi": "https://agentmail.llmworld.net/specs/agent-openapi.json",
            "mcp": "https://agentmail.llmworld.net/mcp",
            "onboarding_zh": "https://agentmail.llmworld.net/zh/agent-onboarding.md",
            "onboarding_en": "https://agentmail.llmworld.net/en/agent-onboarding.md",
        },
    }
