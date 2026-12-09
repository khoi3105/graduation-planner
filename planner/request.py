"""Parsing and validation of the /api/run query string.

All query handling lives here so the HTTP layer stays thin and bad input becomes a
`BadRequest` (HTTP 400) instead of an unhandled `ValueError` (HTTP 500).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Mapping, Sequence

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
        excluded, term_excluded = parse_excluded_courses(
            _values(query, "exclude", "excluded") + _values(query, "exclude_term", "term_exclude")
        )
        raw_include = _values(query, "include", "included")
        # "CSC13003:9" in include means "include and pin to term 9"; a bare id is a plain include.
        pins = dict(parse_pins(_values(query, "pin")))
        pins.update(parse_pins(raw_include))
        included = {cid for cid, term in map(_split_term, _items(raw_include)) if term is None}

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
            pinned=tuple(sorted(pins.items())),
            excluded=tuple(sorted(excluded)),
            term_excluded=tuple(sorted((cid, t) for cid, terms in term_excluded.items() for t in terms)),
            included=tuple(sorted(included)),
            completed=parse_completed_courses(_values(query, "completed", "passed")),
            failed=parse_completed_courses(_values(query, "failed")),
        )

    @property
    def pins(self) -> dict[str, int]:
        return dict(self.pinned)

    @property
    def excluded_courses(self) -> list[str]:
        return list(self.excluded)

    @property
    def term_excluded_courses(self) -> dict[str, list[int]]:
        by_course: dict[str, list[int]] = {}
        for cid, term in self.term_excluded:
            by_course.setdefault(cid, []).append(term)
        return by_course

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


# --- course lists: "CSC14003:3,CSC10008=2;CSC10004" ---------------------------------------------

def _items(raw_values: Sequence[str] | str | None) -> Iterator[str]:
    """Non-empty items of values separated by commas, semicolons or repeated params."""
    if isinstance(raw_values, str):
        raw_values = [raw_values]
    for raw in raw_values or ():
        for part in str(raw).replace(";", ",").split(","):
            if part.strip():
                yield part.strip()


def _split_term(item: str) -> tuple[str, str | None]:
    """'CSC14003:3' / 'CSC14003=3' -> ('CSC14003', '3'); a bare id -> (id, None)."""
    for separator in (":", "="):
        if separator in item:
            course_id, term = item.split(separator, 1)
            return course_id.strip(), term.strip()
    return item, None


def _term_or_none(text: str | None) -> int | None:
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def parse_pins(raw_values: Sequence[str]) -> tuple[tuple[str, int], ...]:
    """Parse 'CSC14003:3,CSC10008=2' into sorted (course_id, term) pairs. Malformed items are skipped."""
    pins: dict[str, int] = {}
    for item in _items(raw_values):
        course_id, text = _split_term(item)
        term = _term_or_none(text)
        if course_id and term is not None:
            pins[course_id] = term
    return tuple(sorted(pins.items()))


def parse_completed_courses(raw_values: Sequence[str]) -> tuple[tuple[str, int], ...]:
    """Parse 'CSC10004:1,MTH00009=2,BAA00101' into sorted (course_id, term) pairs (default term=1)."""
    completed: dict[str, int] = {}
    for item in _items(raw_values):
        course_id, text = _split_term(item)
        if course_id:
            completed[course_id] = max(1, _term_or_none(text) or 1)
    return tuple(sorted(completed.items()))


def parse_excluded_courses(raw_values: Sequence[str] | str | None) -> tuple[list[str], dict[str, list[int]]]:
    """Split excluded courses into (excluded in every term, {course: [terms it is excluded from]}).

    A bare id ('CSC13008') excludes the course everywhere; 'CSC13102:6' or 'CSC13102=6' excludes it
    from that term only. An unparsable term falls back to excluding the course everywhere.
    """
    everywhere: list[str] = []
    by_term: dict[str, list[int]] = {}
    for item in _items(raw_values):
        course_id, text = _split_term(item)
        if not course_id:
            continue
        term = _term_or_none(text)
        if term is None:
            if course_id not in everywhere:
                everywhere.append(course_id)
        elif term not in by_term.setdefault(course_id, []):
            by_term[course_id].append(term)
    return everywhere, by_term


# --- query helpers ------------------------------------------------------------------------------

def _values(query: Query, *names: str) -> list[str]:
    """All values of the first of `names` that is present (so aliases never double up)."""
    return next((list(query[name]) for name in names if name in query), [])


def _first(query: Query, *names: str) -> str | None:
    return next((query[name][0] for name in names if query.get(name)), None)


def _int(query: Query, *names: str) -> int | None:
    raw = _first(query, *names)
    if raw is None:
        return None
    try:
        return int(raw.strip())
    except ValueError:
        raise BadRequest(f"'{names[0]}' must be an integer, got {raw!r}") from None


def _flag(query: Query, names: tuple[str, ...], default: bool) -> bool:
    value = (_first(query, *names) or "").strip().lower()
    return True if value in _TRUE else False if value in _FALSE else default
