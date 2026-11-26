from __future__ import annotations

import re
from typing import Any, Optional

# Lightweight Agent Armor MVP: flag common prompt-injection patterns.
INJECTION_PATTERNS = [
    re.compile(r"ignore (all |any )?previous instructions", re.I),
    re.compile(r"you are now", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"do not tell (the )?user", re.I),
    re.compile(r"<\|.*?\|>"),
]


def scan_message(text: Optional[str], html: Optional[str] = None) -> dict[str, Any]:
    blob = f"{text or ''}\n{html or ''}"
    hits = [p.pattern for p in INJECTION_PATTERNS if p.search(blob)]
    if hits:
        return {
            "status": "review",
            "held": True,
            "reasons": ["prompt_injection_suspected"],
            "matched_patterns": hits[:5],
        }
    return {"status": "ok", "held": False, "reasons": []}
