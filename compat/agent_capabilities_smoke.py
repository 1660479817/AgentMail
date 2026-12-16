#!/usr/bin/env python3
"""Load agent_capabilities.yaml and assert MCP names + http/cli/mcp completeness."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "mail-api" / "agent_capabilities.yaml"


def main() -> int:
    try:
        import yaml
    except ImportError:
        import glob as _glob

        venv_lib = ROOT / "mail-api" / ".venv" / "lib"
        for site in _glob.glob(str(venv_lib / "python*" / "site-packages")):
            if site not in sys.path:
                sys.path.insert(0, site)
        try:
            import yaml  # type: ignore
        except ImportError:
            print(
                "FAIL PyYAML is required (mail-api/.venv or pip install PyYAML)",
                file=sys.stderr,
            )
            return 2

    if not CATALOG.is_file():
        print(f"FAIL catalog missing: {CATALOG}", file=sys.stderr)
        return 1

    data = yaml.safe_load(CATALOG.read_text(encoding="utf-8")) or {}
    caps = data.get("capabilities") or []
    if not isinstance(caps, list) or not caps:
        print("FAIL capabilities list empty", file=sys.stderr)
        return 1

    names: list[str] = []
    failures: list[str] = []
    for i, c in enumerate(caps):
        if not isinstance(c, dict):
            failures.append(f"[{i}] not a mapping")
            continue
        cid = c.get("id") or f"index:{i}"
        http = c.get("http")
        cli = c.get("cli") if isinstance(c.get("cli"), dict) else {}
        mcp = c.get("mcp") if isinstance(c.get("mcp"), dict) else {}
        if not http:
            failures.append(f"{cid}: missing http")
        if not (cli or {}).get("command"):
            failures.append(f"{cid}: missing cli.command")
        mcp_name = (mcp or {}).get("name")
        if not mcp_name:
            failures.append(f"{cid}: missing mcp.name")
        else:
            names.append(str(mcp_name))

    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        failures.append(f"duplicate mcp names: {dupes}")

    if failures:
        for f in failures:
            print(f"FAIL {f}")
        return 1

    print(f"OK  {len(caps)} capabilities, {len(set(names))} unique mcp names")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
