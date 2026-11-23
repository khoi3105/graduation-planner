"""Locating and preparing the input data files (curricula and the course-offering plan)."""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MVP_DIR = ROOT / "mvp"
OFFERINGS_FILE = MVP_DIR / "ke_hoach_mo_hp.json"
DEPENDENCIES_FILE = MVP_DIR / "dependencies.json"
DEFAULT_CURRICULUM = MVP_DIR / "ctdt_test_cn_cntt.json"

MAJOR_MAP = {
    "cntt": "ctdt_test_cn_cntt.json",
    "ktpm": "cn/ctdt_cn_ktpm.json",
    "khmt": "cn/ctdt_cn_khmt.json",
    "attt": "cn/ctdt_cn_attt.json",
    "httt": "cn/ctdt_cn_httt.json",
    "khdl": "cn/ctdt_cn_khdl.json",
    "cngt": "cn/ctdt_cn_cngt.json",
    "mmt": "cn/ctdt_cn_mmt_vt.json",
    "mmt_vt": "cn/ctdt_cn_mmt_vt.json",
    "tgmt": "cn/ctdt_cn_tgmt.json",
}


def resolve_curriculum_path(major: str | None = None, ctdt: str | None = None) -> tuple[Path, str]:
    """Resolve the curriculum JSON from an explicit path/name or a major alias."""
    if ctdt:
        for candidate in (Path(ctdt), MVP_DIR / ctdt, MVP_DIR / "cn" / ctdt):
            if candidate.is_file():
                return candidate, candidate.stem
    if major:
        key = str(major).lower().strip()
        for candidate in (
            MVP_DIR / MAJOR_MAP[key] if key in MAJOR_MAP else None,
            MVP_DIR / "cn" / f"ctdt_cn_{key}.json",
        ):
            if candidate is not None and candidate.is_file():
                return candidate, key
    return DEFAULT_CURRICULUM, "cntt"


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
_cache: dict[tuple, Path] = {}
_tmp_dir: Path | None = None


def _scratch_dir() -> Path:
    """Private per-process directory, so concurrent servers never overwrite each other's files."""
    global _tmp_dir
    if _tmp_dir is None:
        _tmp_dir = Path(tempfile.mkdtemp(prefix="planner-"))
        atexit.register(shutil.rmtree, _tmp_dir, ignore_errors=True)
    return _tmp_dir


def cohort_offerings_path(src: Path, cohort) -> Path:
    """Offerings file restricted to what the plan opens for this student's cohort.

    ke_hoach_mo_hp.json lists offerings per (cohort, term). Loading it unfiltered merges every
    cohort's slots into one set per course, so a course gets offered in terms that cohort never
    sees. For each course we use the student's own cohort's rows; only if the plan lists the
    course for no row of that cohort do we fall back to the other cohorts' rows, so the course
    stays schedulable instead of silently disappearing.

    The filtered copy is rebuilt whenever `src` changes on disk.
    """
    year = cohort_year(cohort)
    if year is None:
        return src

    key = (str(src), year, src.stat().st_mtime_ns)
    with _lock:
        cached = _cache.get(key)
        if cached is not None and cached.exists():
            return cached

        rows = json.loads(src.read_text(encoding="utf-8"))
        own = [r for r in rows if r.get("cohort") == year]
        if not own:
            return src
        own_ids = {r["course_id"] for r in own}
        kept = own + [r for r in rows if r.get("cohort") != year and r["course_id"] not in own_ids]

        digest = hashlib.sha1(str(src).encode()).hexdigest()[:8]
        out = _scratch_dir() / f"offerings_{digest}_{year}.json"
        staging = out.with_suffix(f".{os.getpid()}.tmp")
        staging.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
        os.replace(staging, out)  # atomic: readers never see a half-written file
        _cache[key] = out
        return out
