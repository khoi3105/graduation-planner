"""Turn the engine's long infeasibility report into something a UI can show.

The engine writes one big banner-style string:

    !!!!... [MODULE 4: ...] !!!!... * KEY : value * KEY : value * ...

so it is cleaned (decoration and newlines removed), split into its `KEY : value` sections, and
the useful ones are picked out. Anything unrecognised falls back to a trimmed first chunk, and
the untouched report is always kept in `raw` for a "technical details" view.
"""
from __future__ import annotations

import re
import unicodedata

_DECORATION = re.compile(r"[!=\-]{4,}")
_SECTION_SPLIT = re.compile(r"\s\*\s")
_FALLBACK_LENGTH = 240


def summarize_error(raw: str | None) -> dict | None:
    if not raw:
        return None
    text = unicodedata.normalize("NFC", str(raw))
    cleaned = re.sub(r"\s+", " ", _DECORATION.sub(" ", text)).strip()

    sections: dict[str, str] = {}
    for part in _SECTION_SPLIT.split(cleaned):
        key, separator, value = part.partition(":")
        if separator:
            sections.setdefault(key.strip().upper(), value.strip())

    def pick(prefix: str) -> str | None:
        return next((v for k, v in sections.items() if k.startswith(prefix)), None)

    cause = pick("NGUYÊN NHÂN CHÍNH")
    factors = pick("DANH SÁCH YẾU TỐ")
    actions = pick("ĐỀ XUẤT")

    headline = cause or cleaned[:_FALLBACK_LENGTH]
    if not cause and len(cleaned) > _FALLBACK_LENGTH:
        headline = headline.rstrip() + "…"

    return {
        "headline": headline,
        "items": _bullets(factors, "-"),
        "suggestions": _bullets(actions, "+"),
        "raw": str(raw).strip(),
    }


def _bullets(section: str | None, marker: str) -> list[str]:
    if not section:
        return []
    pieces = re.split(rf"\[{re.escape(marker)}\]", section)
    return [piece.strip(" ;.") for piece in pieces if piece.strip(" ;.")]
