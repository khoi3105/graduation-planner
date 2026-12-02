"""Parsing and validation of the /api/run query string.

All query handling lives here so the HTTP layer stays thin and bad input becomes a
`BadRequest` (HTTP 400) instead of an unhandled `ValueError` (HTTP 500).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

Query = Mapping[str, Sequence[str]]

DEFAULT_PROGRAM = "clc"
PROGRAM_DEFAULTS = {
    "clc": {"terms": 12, "terms_per_year": 3, "min_credits": 10, "max_credits": 20},
    "dai_tra": {"terms": 8, "terms_per_year": 2, "min_credits": 14, "max_credits": 25},
    "tieng_anh": {"terms": 12, "terms_per_year": 3, "min_credits": 10, "max_credits": 20},
}
MAX_TERMS = 120  # guards the solver against absurd horizons (e.g. 40 years x 3 terms)

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class BadRequest(ValueError):
    """The query string is invalid; maps to HTTP 400."""


@dataclass(frozen=True)
class Horizon:
    terms: int
    terms_per_year: int
    min_credits: int
    max_credits: int


@dataclass(frozen=True)
class PlanRequest:
    """Immutable and hashable, so it doubles as a result-cache key."""

    case: str = "2"
    program: str = DEFAULT_PROGRAM
    years: int | None = None
    terms: int | None = None
    terms_per_year: int | None = None
    min_credits: int | None = None
    max_credits: int | None = None
    major: str | None = None
    ctdt: str | None = None
    cohort: int | None = None
    fast_track: bool = False
    auto_fallback: bool = True
    c_ideal: int | None = None
    m1: int | None = None
    m2: int | None = None
    w1: int | None = None
    w2: int | None = None
    pinned: tuple[tuple[str, int], ...] = ()
    excluded: tuple[str, ...] = ()
    term_excluded: tuple[tuple[str, int], ...] = ()
    included: tuple[str, ...] = ()
    completed: tuple[tuple[str, int], ...] = ()
    failed: tuple[tuple[str, int], ...] = ()

    @classmethod
    def from_query(cls, query: Query) -> "PlanRequest":
        raw_exclude = list(query.get("exclude", query.get("excluded", []))) + list(query.get("exclude_term", query.get("term_exclude", [])))
        g_ex, t_ex = parse_excluded_courses(raw_exclude)
        t_ex_list = [(cid, t) for cid, terms in t_ex.items() for t in terms]
        raw_include = list(query.get("include", query.get("included", [])))
        inc_pins = dict(parse_pins(raw_include))
        merged_pins = dict(parse_pins(query.get("pin", [])))
        merged_pins.update(inc_pins)
        inc = [c for c in parse_course_list(raw_include) if ":" not in c and "=" not in c]
        raw_completed = list(query.get("completed", query.get("passed", [])))
        completed = parse_completed_courses(raw_completed)
        raw_failed = list(query.get("failed", []))
        failed = parse_completed_courses(raw_failed)

        return cls(
            case=_first(query, "case") or "2",
            program=_first(query, "program") or DEFAULT_PROGRAM,
            years=_int(query, "years"),
            terms=_int(query, "terms"),
            terms_per_year=_int(query, "tpy", "terms_per_year"),
            min_credits=_int(query, "min"),
            max_credits=_int(query, "max"),
            major=_first(query, "major", "cn"),
            ctdt=_first(query, "ctdt"),
            cohort=_int(query, "cohort"),
            fast_track=_flag(query, ("fast_track", "fasttrack"), default=False),
            auto_fallback=_flag(query, ("fallback",), default=True),
            c_ideal=_int(query, "c_ideal", "C_ideal"),
            m1=_int(query, "m1", "M1"),
            m2=_int(query, "m2", "M2"),
            w1=_int(query, "w1"),
            w2=_int(query, "w2"),
            pinned=tuple(sorted(merged_pins.items())),
            excluded=tuple(sorted(g_ex)),
            term_excluded=tuple(sorted(t_ex_list)),
            included=tuple(sorted(inc)),
            completed=completed,
            failed=failed,
        )

    @property
    def pins(self) -> dict[str, int]:
        return dict(self.pinned)

    @property
    def excluded_courses(self) -> list[str]:
        return list(self.excluded)

    @property
    def term_excluded_courses(self) -> dict[str, list[int]]:
        res: dict[str, list[int]] = {}
        for cid, t in self.term_excluded:
            res.setdefault(cid, []).append(t)
        return res

    @property
    def included_courses(self) -> list[str]:
        return list(self.included)

    @property
    def completed_courses(self) -> dict[str, int]:
        return dict(self.completed)

    @property
    def failed_courses(self) -> dict[str, int]:
        return dict(self.failed)


def resolve_horizon(request: PlanRequest) -> Horizon:
    """Combine program defaults with explicit overrides and validate the result."""
    defaults = PROGRAM_DEFAULTS.get(request.program.lower(), PROGRAM_DEFAULTS[DEFAULT_PROGRAM])

    if request.c_ideal is not None and request.c_ideal < 1:
        raise BadRequest("c_ideal must be at least 1")
    for name, val in (("m1", request.m1), ("m2", request.m2), ("w1", request.w1), ("w2", request.w2)):
        if val is not None and val < 0:
            raise BadRequest(f"{name} must be non-negative")

    per_year = request.terms_per_year if request.terms_per_year is not None else defaults["terms_per_year"]
    if per_year < 1:
        raise BadRequest("terms_per_year must be at least 1")

    if request.terms is not None:
        terms = request.terms
    elif request.years is not None:
        if request.years < 1:
            raise BadRequest("years must be at least 1")
        terms = request.years * per_year
    else:
        terms = defaults["terms"]
    if not 1 <= terms <= MAX_TERMS:
        raise BadRequest(f"terms must be between 1 and {MAX_TERMS}")

    min_credits = request.min_credits if request.min_credits is not None else defaults["min_credits"]
    max_credits = request.max_credits if request.max_credits is not None else defaults["max_credits"]
    if min_credits > max_credits:
        raise BadRequest("min credits cannot exceed max credits")

    return Horizon(terms, per_year, min_credits, max_credits)


def parse_pins(raw_values: Sequence[str]) -> tuple[tuple[str, int], ...]:
    """Parse 'CSC14003:3,CSC10008=2' style values. Malformed items are skipped."""
    pins: dict[str, int] = {}
    for raw in raw_values:
        for part in str(raw).replace(";", ",").split(","):
            part = part.strip()
            for separator in (":", "="):
                if separator in part:
                    course_id, term = part.split(separator, 1)
                    break
            else:
                continue
            try:
                pins[course_id.strip()] = int(term.strip())
            except ValueError:
                continue
    return tuple(sorted(pins.items()))


def parse_completed_courses(raw_values: Sequence[str]) -> tuple[tuple[str, int], ...]:
    """Parse 'CSC10004:1,MTH00009=2,BAA00101' into sorted (course_id, term) pairs (default term=1)."""
    completed: dict[str, int] = {}
    for raw in raw_values:
        for part in str(raw).replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            term_val = 1
            course_id = part
            for separator in (":", "="):
                if separator in part:
                    course_id, term_str = part.split(separator, 1)
                    try:
                        term_val = max(1, int(term_str.strip()))
                    except ValueError:
                        term_val = 1
                    break
            cid = course_id.strip()
            if cid:
                completed[cid] = term_val
    return tuple(sorted(completed.items()))


def parse_course_list(raw_input: Sequence[str] | str | None) -> list[str]:
    """Phân giải danh sách mã môn từ query (ngăn cách bởi dấu phẩy, chấm phẩy hoặc lặp param)."""
    courses: list[str] = []
    if isinstance(raw_input, str):
        raw_input = [raw_input]
    for item in (raw_input or []):
        for part in str(item).replace(";", ",").split(","):
            c = part.strip()
            if c and c not in courses:
                courses.append(c)
    return courses


def parse_excluded_courses(raw_input: Sequence[str] | str | None) -> tuple[list[str], dict[str, list[int]]]:
    """
    Phân giải danh sách mã môn loại trừ từ query URL (ngăn cách bởi dấu phẩy, chấm phẩy hoặc lặp param).
    Hỗ trợ 2 cú pháp:
      - Mã môn đơn thuần: loại trừ toàn bộ các kỳ (global exclude), ví dụ 'CSC13008'
      - Mã môn kèm kỳ: loại trừ ở một hoặc nhiều kỳ cụ thể (term exclude), ví dụ 'CSC13102:6' hoặc 'CSC13102=6'
    Trả về:
      (global_excluded_list, term_excluded_dict)
    """
    global_excluded: list[str] = []
    term_excluded: dict[str, list[int]] = {}

    if isinstance(raw_input, str):
        raw_input = [raw_input]
    for item in (raw_input or []):
        for part in str(item).replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                cid, term_str = part.split(":", 1)
            elif "=" in part:
                cid, term_str = part.split("=", 1)
            else:
                cid, term_str = part, None

            cid = cid.strip()
            if not cid:
                continue

            if term_str is not None:
                try:
                    t_val = int(term_str.strip())
                    term_excluded.setdefault(cid, [])
                    if t_val not in term_excluded[cid]:
                        term_excluded[cid].append(t_val)
                except ValueError:
                    if cid not in global_excluded:
                        global_excluded.append(cid)
            else:
                if cid not in global_excluded:
                    global_excluded.append(cid)

    return global_excluded, term_excluded


def _first(query: Query, *names: str) -> str | None:
    for name in names:
        values = query.get(name)
        if values:
            return values[0]
    return None


def _int(query: Query, *names: str) -> int | None:
    raw = _first(query, *names)
    if raw is None:
        return None
    try:
        return int(raw.strip())
    except ValueError:
        raise BadRequest(f"'{names[0]}' must be an integer, got {raw!r}") from None


def _flag(query: Query, names: tuple[str, ...], default: bool) -> bool:
    raw = _first(query, *names)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    return default
