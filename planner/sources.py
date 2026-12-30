"""Locating and preparing the input data files (curricula and the course-offering plan)."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CURRICULUM_DIR = ROOT / "Data" / "curriculum"
OFFERINGS_FILE = CURRICULUM_DIR / "ke_hoach_mo_hp.json"
DEPENDENCIES_FILE = CURRICULUM_DIR / "dependencies.json"
DEFAULT_CURRICULUM = CURRICULUM_DIR / "ctdt_test_cn_cntt.json"
DEFAULT_MAJOR = "cntt"  # its curriculum is DEFAULT_CURRICULUM; every other major is Data/curriculum/cn/ctdt_cn_<major>.json
_MAJOR_FILE_ALIASES = {"mmt": "mmt_vt"}


def resolve_curriculum_path(major: str | None = None, ctdt: str | None = None) -> tuple[Path, str]:
    """Resolve the curriculum JSON from an explicit path/name or a major alias."""
    if ctdt:
        for candidate in (Path(ctdt), CURRICULUM_DIR / ctdt, CURRICULUM_DIR / "cn" / ctdt):
            if candidate.is_file():
                return candidate, candidate.stem
    if major:
        key = major.lower().strip()
        file_key = _MAJOR_FILE_ALIASES.get(key, key)
        candidate = DEFAULT_CURRICULUM if key == DEFAULT_MAJOR else CURRICULUM_DIR / "cn" / f"ctdt_cn_{file_key}.json"
        if candidate.is_file():
            return candidate, key
    return DEFAULT_CURRICULUM, DEFAULT_MAJOR


def file_stamp(*paths: Path) -> tuple:
    """Cheap change detector for cache keys: (path, mtime) per file."""
    return tuple((str(p), p.stat().st_mtime_ns if p.exists() else None) for p in paths)


def expand_offered_terms(offered_slots, num_terms: int, terms_per_year: int = 3) -> list[int]:
    """Expand offered semester slots into every equivalent absolute term."""
    slots = set(offered_slots)
    if not slots:
        return []
    return [
        term for term in range(1, num_terms + 1)
        if (term - 1) % terms_per_year + 1 in slots
    ]


def cohort_year(cohort) -> int | None:
    match = re.search(r"\d+", str(cohort))
    if not match:
        return None
    year = int(match.group())
    return year + 2000 if year < 100 else year


# --- per-cohort offering plan ---------------------------------------------------------------

_lock = threading.Lock()
_offering_rows_cache: dict[tuple[str, int], tuple[dict, ...]] = {}
_cohort_rows_cache: dict[tuple[str, int | None, int], tuple[dict, ...]] = {}


def cohort_offerings_data(src: Path, cohort, alias_map=None) -> tuple[dict, ...]:
    """Return cached offerings restricted to what the plan opens for this cohort.

    ke_hoach_mo_hp.json lists offerings per (cohort, term). Loading it unfiltered merges every
    cohort's slots into one set per course, so a course gets offered in terms that cohort never
    sees. For each course we use the student's own cohort's rows; only if the plan lists the
    course for no row of that cohort do we fall back to the other cohorts' rows, so the course
    stays schedulable instead of silently disappearing.

    Parsed and filtered rows are cached by file modification time, without writing a temporary
    JSON file. The cache is invalidated when the source file changes.
    """
    src = Path(src)
    year = cohort_year(cohort)
    source = str(src)
    modified = src.stat().st_mtime_ns
    alias_pairs = tuple(sorted(alias_map.alias_to_canonical.items())) if alias_map and alias_map.alias_to_canonical else ()
    raw_key = (source, modified)
    key = (source, year, modified, alias_pairs)
    with _lock:
        for stale_key in tuple(_offering_rows_cache):
            if stale_key[0] == source and stale_key[1] != modified:
                del _offering_rows_cache[stale_key]
        for stale_key in tuple(_cohort_rows_cache):
            if stale_key[0] == source and stale_key[2] != modified:
                del _cohort_rows_cache[stale_key]

        cached = _cohort_rows_cache.get(key)
        if cached is not None:
            return cached

        rows = _offering_rows_cache.get(raw_key)
        if rows is None:
            rows = tuple(json.loads(src.read_text(encoding="utf-8")))
            _offering_rows_cache[raw_key] = rows

        if alias_map and alias_map.alias_to_canonical:
            rows = alias_map.canonicalize_offering_rows(rows)

        if year is None:
            filtered = rows
        else:
            filtered = _filter_cohort_rows(rows, year)

        _cohort_rows_cache[key] = filtered
        return filtered


def _filter_cohort_rows(rows: tuple[dict, ...], year: int) -> tuple[dict, ...]:
    own = [row for row in rows if row.get("cohort") == year]
    if not own:
        return rows
    own_ids = {row["course_id"] for row in own}
    kept = own + [row for row in rows if row.get("cohort") != year and row["course_id"] not in own_ids]
    return tuple(kept)
