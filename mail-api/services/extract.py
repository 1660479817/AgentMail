from __future__ import annotations

import re
from typing import Optional


QUOTE_RE = re.compile(
    r"(?:^|\n)(?:On .+wrote:|From: .+|-{2,} ?Original Message ?-{2,}|_{2,}).*",
    re.I | re.S,
)


def extracted_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return text
    parts = QUOTE_RE.split(text, maxsplit=1)
    out = parts[0].strip()
    return out or text


def preview(text: Optional[str], html: Optional[str] = None, n: int = 160) -> str:
    for v in (text, html):
        if isinstance(v, str) and v.startswith("enc:v2:"):
            return "[e2e encrypted]"
    src = (text or "") or re.sub(r"<[^>]+>", " ", html or "")
    src = re.sub(r"\s+", " ", src).strip()
    if src.startswith("enc:v1:"):
        return "[encrypted]"
    return src[:n]
