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


def summarize_error(raw: str | None, report=None) -> dict | None:
    """Short, user-facing summary of a failed or relaxed plan.

    When the engine attached a DiagnosticReport with a short `user_message` (one sentence on the
    cause) and `user_fix` (one sentence on what was done / what to do), those are shown as is.
    Otherwise the long text report is parsed as before.
    """
    if not raw:
        return None
    message = getattr(report, "user_message", "") or ""
    if message:
        fix = getattr(report, "user_fix", "") or ""
        options = _options(getattr(report, "user_options", None))
        if options:
            fix = "Bạn có thể: " + "; hoặc ".join(o["label"] for o in options) + "."
        apply = _option_apply(options[0]) if options else _apply(getattr(report, "fix_params", None))
        return _short(
            message, fix, raw, _steps(report), apply,
            reasons=list(getattr(report, "user_reasons", None) or []), options=options,
        )
    text = unicodedata.normalize("NFC", str(raw))
    # One-line engine statuses (no diagnosis was run): replace the technical wording.
    if "hết thời gian" in text:
        return _short("Hết thời gian tìm lộ trình.", "Hãy thử lại hoặc nới bớt điều kiện.", raw)
    if "Status: INFEASIBLE" in text:
        # Auto-fallback was off, so nothing was tried: offer to let the engine find the fix.
        return _short(
            "Không lập được lộ trình với các điều kiện này.",
            "Bật tự điều chỉnh để hệ thống tìm số kỳ hoặc trần tín chỉ phù hợp.",
            raw,
            apply={"label": "Tự tìm cách sửa", "params": {"fallback": "1"}},
        )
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


def _short(
    message: str, fix: str, raw: str, steps: list[dict] | None = None, apply: dict | None = None,
    reasons: list[str] | None = None, options: list[dict] | None = None,
) -> dict:
    """What the page shows: the cause (headline), why (items), what to do (suggestions).

    `raw` (the page's collapsible details) is left empty on purpose: users care about why and what
    to change, not about the engine's trial-and-error. The engine's attempts stay in `steps` and the
    full report in the payload's `error` field, for debugging.
    """
    return {
        "headline": message,
        "items": reasons or [],
        "suggestions": [fix] if fix else [],
        "options": options or [],
        "steps": steps or [],
        "raw": "",
        "apply": apply,
    }


def _options(user_options: list[dict] | None) -> list[dict]:
    """Engine options -> [{"label": "học 11 kỳ", "params": {"terms": "11"}, "current": True}] (query keys)."""
    result = []
    for option in user_options or []:
        params = {_PARAM_KEYS[k]: str(v) for k, v in (option.get("params") or {}).items() if k in _PARAM_KEYS}
        result.append({"label": option["text"], "params": params, "current": bool(option.get("current"))})
    return result


def _option_apply(option: dict) -> dict | None:
    """The page's one-click button for the first verified option."""
    if not option["params"]:
        return None
    return {"label": "Áp dụng: " + option["label"], "params": option["params"]}


# Engine field -> /api/run query key, and how the new value reads on the button.
_PARAM_KEYS = {"terms": "terms", "min_credits": "min", "max_credits": "max"}


def _param_text(key: str, value: int) -> str:
    if key == "terms":
        return f"{value} kỳ"
    if key == "max_credits":
        return f"trần {value} TC/kỳ"
    return "bỏ sàn tín chỉ" if value <= 0 else f"sàn {value} TC/kỳ"


def _apply(fix_params: dict | None) -> dict | None:
    """A one-click fix: the query params that reproduce the rescued plan, plus a button label.

    The engine relaxed some limits to find a plan; without this the page keeps showing the old
    limits and the user has no way to adopt the new ones except retyping them.
    """
    if not fix_params:
        return None
    parts = [(k, int(v)) for k, v in fix_params.items() if k in _PARAM_KEYS]
    if not parts:
        return None
    label = ", ".join(_param_text(k, v) for k, v in parts)
    return {
        "label": "Giữ thiết lập mới: " + label,
        "params": {_PARAM_KEYS[k]: str(v) for k, v in parts},
    }


def _steps(report) -> list[dict]:
    """What the engine tried, in order, as short labels: [{"label": "Kéo dài lên 11 kỳ", "ok": True}]."""
    return [
        {"label": step.label, "ok": bool(step.is_feasible)}
        for step in getattr(report, "relaxation_history", None) or []
        if getattr(step, "label", "")
    ]


def _bullets(section: str | None, marker: str) -> list[str]:
    if not section:
        return []
    pieces = re.split(rf"\[{re.escape(marker)}\]", section)
    return [piece.strip(" ;.") for piece in pieces if piece.strip(" ;.")]
