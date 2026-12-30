"""Load -> solve -> analyse -> serialise.

`solve_plan(request)` is the only entry point. Results are cached per (request, input-file
stamp), identical concurrent requests share one solve, and the number of simultaneous CP-SAT
solves is capped.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, TypeVar

from constraints_engine import (
    build_availability_matrix,
    build_curriculum_matrices,
    build_index_mappings,
    load_equivalent_courses,
    solve_academic_plan,
)
from curriculum.convert_data import filter_courses_without_offerings, load_curriculum_and_offerings
from curriculum.schema import SolverConfig
from tests.cases import get_test_case, get_test_case_failed, list_test_cases
from tests.cases.display import print_group_credit_summary, print_schedule
from .aliases import ALIASES_FILE, AliasMap, build_alias_map, clear_alias_cache
from .diagnostics import summarize_error
from .debug import debug_enabled
from .explain import ExplainContext, explain_course
from .graph import CourseGraph
from .request import Horizon, PlanRequest, resolve_horizon
from .sources import (
    DEPENDENCIES_FILE,
    OFFERINGS_FILE,
    cohort_offerings_data,
    expand_offered_terms,
    file_stamp,
    resolve_curriculum_path,
)

log = logging.getLogger("planner.service")

# One flag per constraint implemented by constraints_engine; "1" enables it.
ENABLE_ALL_CONSTRAINTS = "1" * 9
MAX_CONCURRENT_SOLVES = 2
RESULT_CACHE_SIZE = 64
_EQUIVALENT_COURSES_FILE = OFFERINGS_FILE.parent / "equivalent_courses.json"
# PlanRequest field -> solve_academic_plan keyword, for the objective weights a request may override.
_OBJECTIVE_OPTIONS = {"c_ideal": "C_ideal", "m1": "M1", "m2": "M2", "w1": "w1", "w2": "w2"}

_Key = TypeVar("_Key")
_Value = TypeVar("_Value")


@dataclass(frozen=True)
class PlanInputs:
    groups: list
    courses: list        # only courses that have an offering (what the solver sees)
    all_courses: list    # every course in the curriculum (what the UI shows)
    completed: dict[str, int]
    case_name: str
    cohort: Any
    major: str
    failed: dict[str, int] = field(default_factory=dict)
    equivalent_groups: list = field(default_factory=list)
    alias_map: AliasMap = field(default_factory=AliasMap.empty)

    @property
    def last_done_term(self) -> int:
        return max([*self.completed.values(), *self.failed.values()], default=0)


class _LruCache(Generic[_Key, _Value]):
    def __init__(self, size: int):
        self._size = size
        self._items: OrderedDict[_Key, _Value] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: _Key) -> _Value | None:
        with self._lock:
            if key not in self._items:
                return None
            self._items.move_to_end(key)
            return self._items[key]

    def put(self, key: _Key, value: _Value) -> None:
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._size:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


_results: _LruCache[Any, dict[str, Any]] = _LruCache(RESULT_CACHE_SIZE)
_inputs_cache: _LruCache[Any, PlanInputs] = _LruCache(16)
_equiv_cache: _LruCache[Any, list[Any]] = _LruCache(4)
_solve_slots = threading.BoundedSemaphore(MAX_CONCURRENT_SOLVES)
_flight_lock = threading.Lock()
_inflight: dict[Any, threading.Event] = {}  # request key -> set when its solve has finished


def clear_result_cache() -> None:
    """Clear cached plan responses before an isolated benchmark run."""
    _results.clear()


def clear_caches() -> None:
    """Clear in-memory planner caches for tests and isolated benchmark runs."""
    _results.clear()
    _inputs_cache.clear()
    _equiv_cache.clear()
    clear_alias_cache()


def _load_equivalent_groups() -> list[Any]:
    key = file_stamp(_EQUIVALENT_COURSES_FILE)
    cached = _equiv_cache.get(key)
    if cached is not None:
        return cached
    try:
        groups = load_equivalent_courses(_EQUIVALENT_COURSES_FILE)
    # noinspection PyBroadException
    except Exception:  # noqa: BLE001 - malformed optional data must not break /api/run
        if debug_enabled():
            log.warning(
                "Could not load equivalent courses from %s; continuing without equivalence mapping",
                _EQUIVALENT_COURSES_FILE, exc_info=True,
            )
        return []
    _equiv_cache.put(key, groups)
    return groups


def _input_stamp(curriculum: Path, offerings: Path = OFFERINGS_FILE) -> tuple:
    return file_stamp(curriculum, offerings, DEPENDENCIES_FILE, _EQUIVALENT_COURSES_FILE, ALIASES_FILE)


def _load_curriculum_alias_map(curriculum: Path) -> AliasMap:
    ctdt_data = json.loads(Path(curriculum).read_text(encoding="utf-8"))
    ctdt_ids = {
        hp["ma_hoc_phan"]
        for g_dict in ctdt_data.get("nhom_hoc_phan", [])
        for hp in g_dict.get("danh_sach_hoc_phan", [])
        if hp.get("ma_hoc_phan")
    }
    return build_alias_map(ctdt_ids, path=ALIASES_FILE)


def solve_plan(request: PlanRequest) -> dict:
    """Solve (or fetch from cache). Identical concurrent requests wait for one solve."""
    horizon = resolve_horizon(request)
    curriculum, major = resolve_curriculum_path(request.major, request.ctdt)
    key = (request, _input_stamp(curriculum))

    while True:
        cached = _results.get(key)
        if cached is not None:
            return {**cached, "cache_hit": True}
        with _flight_lock:
            pending = _inflight.get(key)
            if pending is None:
                _inflight[key] = threading.Event()
        if pending is None:
            break
        pending.wait()  # then loop: read its result, or take over if that solve failed

    try:
        with _solve_slots:
            inputs = load_inputs(request, curriculum, major)
            config = build_config(inputs, request, horizon)
            engine_terms = engine_offered_terms(inputs, horizon, request)
            output, elapsed, summary_text = run_solver(inputs, request, horizon, config)
        payload = serialize_plan(
            request, horizon, inputs, without_rescue_plan(output), elapsed, engine_terms, summary_text=summary_text,
        )
        _results.put(key, payload)
        return payload
    finally:
        with _flight_lock:
            _inflight.pop(key).set()


def without_rescue_plan(output):
    """When the request has no plan, show none.

    On an infeasible request the engine still builds a "rescue" plan with some limits relaxed. The
    page does not show it: a plan that silently differs from what the student asked for is
    confusing. The student gets the reasons and the verified options instead (see diagnostics) and
    picks one, which re-solves with the new inputs.
    """
    if output.status in ("OPTIMAL", "FEASIBLE") or not output.schedule:
        return output
    hidden = copy.copy(output)
    hidden.schedule = []
    return hidden


def load_inputs(request: PlanRequest, curriculum: Path, major: str) -> PlanInputs:
    default_completed, case_name, default_cohort = get_test_case(request.case)
    imported = bool(request.completed) or request.case == "imported"
    if imported:
        raw_completed = request.completed_courses
        case_name = f"Imported ({len(raw_completed)} passed)"
    else:
        raw_completed = default_completed
    raw_failed = request.failed_courses if imported or request.failed else get_test_case_failed(request.case)
    cohort = request.cohort if request.cohort is not None else default_cohort

    cache_key = (request.case, request.completed, request.failed, cohort, major, _input_stamp(curriculum))
    cached = _inputs_cache.get(cache_key)
    if cached is not None:
        return cached

    alias_map = _load_curriculum_alias_map(curriculum)
    completed = alias_map.canonicalize_term_map(raw_completed)
    if imported:
        case_name = f"Imported ({len(completed)} passed)"
    canon_failed = alias_map.canonicalize_term_map(raw_failed)
    failed = {cid: term for cid, term in canon_failed.items() if cid not in completed}
    offerings = cohort_offerings_data(OFFERINGS_FILE, cohort, alias_map=alias_map)

    groups, all_courses = load_curriculum_and_offerings(
        ctdt_path=curriculum,
        mo_hp_path=OFFERINGS_FILE,
        dependencies_path=DEPENDENCIES_FILE,
        offering_rows=offerings,
        alias_map=alias_map,
    )
    groups, courses = filter_courses_without_offerings(groups, all_courses)
    inputs = PlanInputs(
        groups, courses, all_courses, completed, case_name, cohort, major,
        failed=failed, equivalent_groups=_load_equivalent_groups(), alias_map=alias_map,
    )
    _inputs_cache.put(cache_key, inputs)
    return inputs


def build_config(inputs: PlanInputs, request: PlanRequest, horizon: Horizon) -> SolverConfig:
    am = inputs.alias_map
    return SolverConfig(
        min_credits_per_term=horizon.min_credits,
        max_credits_per_term=horizon.max_credits,
        max_terms=horizon.terms,
        completed_courses=list(inputs.completed),
        failed_courses=dict(inputs.failed),
        equivalent_groups=list(inputs.equivalent_groups),
        pinned_courses=am.canonicalize_term_map(request.pins),
        excluded_courses=am.canonicalize_ids(request.excluded_courses),
        term_excluded_courses=am.canonicalize_term_list_map(request.term_excluded_courses),
        included_courses=am.canonicalize_ids(request.included_courses),
    )


def engine_offered_terms(inputs: PlanInputs, horizon: Horizon, request: PlanRequest) -> dict[str, list[int]] | None:
    """Terms each course can be taken in, read from the engine's own availability matrix.

    Availability depends on the student's cohort and on fast-track, and the engine validates
    pins against this matrix (`O[course, term - 1]`), so using it for the UI keeps "offered
    here" and "can be pinned here" identical. Returns None if the matrix cannot be built, in
    which case the slot-based estimate in sources.expand_offered_terms is used.
    """
    try:
        index = {course.id: i for i, course in enumerate(inputs.courses)}
        semesters = {f"HK{i + 1}": i for i in range(horizon.terms)}
        matrix = build_availability_matrix(
            inputs.courses, index, semesters,
            terms_per_year=horizon.terms_per_year,
            cohort=inputs.cohort,
            allow_fast_track=request.fast_track,
        )
        return {
            cid: [t + 1 for t in range(horizon.terms) if matrix[i, t] == 1]
            for cid, i in index.items()
        }
    # noinspection PyBroadException
    except Exception:  # noqa: BLE001 - diagnostics must never break plan serialization
        if debug_enabled():
            log.warning(
                "Could not read the engine's availability matrix; using slot-based offered terms",
                exc_info=True,
            )
        return None


def run_solver(inputs: PlanInputs, request: PlanRequest, horizon: Horizon, config):
    objective_options = {
        option: getattr(request, attr)
        for attr, option in _OBJECTIVE_OPTIONS.items()
        if getattr(request, attr) is not None
    }

    debug = debug_enabled()
    buf = io.StringIO() if debug else None
    output_context = contextlib.redirect_stdout(buf) if buf is not None else contextlib.nullcontext()
    with output_context:
        started = time.perf_counter()
        output = solve_academic_plan(
            groups=inputs.groups,
            courses=list(inputs.courses),
            config=config,
            cohort=inputs.cohort,
            completed_courses=inputs.completed,
            constraint_mask=ENABLE_ALL_CONSTRAINTS,
            num_terms=horizon.terms,
            terms_per_year=horizon.terms_per_year,
            allow_fast_track=request.fast_track,
            auto_fallback=request.auto_fallback,
            **objective_options,
        )
        elapsed = time.perf_counter() - started
        if debug and output and output.schedule:
            print_schedule(output.schedule, title=f"LỘ TRÌNH HỌC TẬP - {inputs.case_name}")
            print_group_credit_summary(output.schedule, completed_courses=inputs.completed, groups=inputs.groups)

    summary_text = buf.getvalue() if buf is not None else ""
    if summary_text:
        print(summary_text)

    return output, elapsed, summary_text


def serialize_plan(request: PlanRequest, horizon: Horizon, inputs: PlanInputs, output, elapsed: float,
                   engine_terms: dict[str, list[int]] | None = None,
                   summary_text: str = "") -> dict:
    completed = inputs.completed
    failed = inputs.failed
    course_by_id = {course.id: course for course in inputs.all_courses}
    graph = CourseGraph(course_by_id.values(), completed, failed)

    placed_term = dict(completed)
    term_credits: dict[int, int] = {}
    for term in output.schedule:
        term_credits[term.term] = term.total_credits
        for scheduled in term.courses:
            placed_term[scheduled.course_id] = term.term

    last_done = inputs.last_done_term
    offered_ids = frozenset(course.id for course in inputs.courses)

    def offered(cid, course):
        terms = (engine_terms.get(cid, []) if engine_terms is not None
                 else expand_offered_terms(course.terms, horizon.terms, horizon.terms_per_year))
        return [t for t in terms if t > last_done]

    future_terms = {cid: offered(cid, c) for cid, c in course_by_id.items()}

    explain_ctx = ExplainContext(
        graph=graph,
        completed=completed,
        placed_term=placed_term,
        term_credits=term_credits,
        offered_ids=offered_ids,
        future_terms=future_terms,
        horizon=horizon,
        has_plan=bool(output.schedule) or output.status in ("OPTIMAL", "FEASIBLE"),
        failed=failed,
    )
    critical_length = graph.longest_chain()

    nodes, edges = [], []
    am = inputs.alias_map
    for course in course_by_id.values():
        cid = course.id
        display_id = am.display_id(cid, inputs.cohort)
        aliases = am.aliases_for(cid)
        passed = cid in completed
        term = completed[cid] if passed else placed_term.get(cid)
        es, ls = _schedule_window(graph, cid, completed, critical_length)
        slack = ls - es
        reasons = explain_course(course, explain_ctx)
        if display_id != cid:
            reasons.append({"code": "legacy_course_code", "old_id": cid, "new_id": display_id})
        node = {
            "id": cid,
            "display_id": display_id,
            "name": course.name,
            "credits": course.credits,
            "group_id": getattr(course.group, "id", "Other"),
            "term": term,
            "passed": passed,
            "failed": cid in failed,
            "failed_term": failed.get(cid),
            "status": _status(passed, term, cid in offered_ids, future_terms[cid]),
            "offered_terms": future_terms[cid],
            "es": es,
            "ls": ls,
            "slack": slack,
            "critical": not passed and critical_length > 0 and slack == 0,
            "unlock": graph.unlock_count(cid),
            "reasons": reasons,
        }
        if aliases:
            node["aliases"] = aliases
        nodes.append(node)
        edges.extend({"source": p, "target": cid} for p in graph.prerequisites[cid])

    nodes.sort(key=lambda node: (node["term"] or 0, node["id"]))

    warnings = []
    if graph.cycle_edges:
        warnings.append({"code": "prerequisite_cycle", "edges": sorted(graph.cycle_edges)})
    warnings.extend(_no_offering_warnings(inputs))

    return {
        "status": output.status,
        "elapsed_ms": round(elapsed * 1000, 2),
        "cache_hit": False,
        "case_id": request.case,
        "case_name": inputs.case_name,
        "cases": list_test_cases(),
        "cohort": inputs.cohort,
        "completed_count": len(completed),
        "failed_count": len(failed),
        "courses": nodes,
        "edges": edges,
        "timeline": [_timeline_entry(term, am, inputs.cohort) for term in output.schedule],
        "limits": {
            "min_credits": horizon.min_credits,
            "max_credits": horizon.max_credits,
            "terms": horizon.terms,
            "terms_per_year": horizon.terms_per_year,
            "fast_track": request.fast_track,
            "major": inputs.major,
            "offerings_source": "engine" if engine_terms is not None else "slots",
            "pinned_courses": am.canonicalize_term_map(request.pins),
            "excluded_courses": am.canonicalize_ids(request.excluded_courses),
            "term_excluded_courses": am.canonicalize_term_list_map(request.term_excluded_courses),
        },
        "unselected_courses": output.unselected_courses,
        "warnings": warnings,
        "summary_text": summary_text,
        "error": output.error_message,
        "diagnostics": summarize_error(output.error_message, getattr(output, "diagnostic_report", None)),
    }


def _no_offering_warnings(inputs: PlanInputs) -> list[dict]:
    """Warnings for groups whose unoffered courses were dropped, which made the rest mandatory."""
    dropped_by_group = {
        g.id: list(g.dropped_due_to_no_offering)
        for g in inputs.groups
        if getattr(g, "dropped_due_to_no_offering", None)
    }
    if not dropped_by_group:
        return []
    (course_index, _), _, (group_index, _) = build_index_mappings(inputs.courses, [], inputs.groups)
    messages: list[str] = []
    build_curriculum_matrices(
        inputs.groups,
        inputs.courses,
        course_index,
        group_index,
        dropped_due_to_no_offering=dropped_by_group,
        warnings=messages,
    )
    return [{"code": "group_mandatory_due_to_no_offering", "message": msg} for msg in messages]


def _status(passed: bool, term, in_plan: bool, future_terms: list[int]) -> str:
    """passed | scheduled | unselected (could be placed, solver left it out) | unavailable.

    "unavailable" means the plan gives it no term it could still be taken in: no offering at
    all, or only offerings in terms that are already over.
    """
    if passed:
        return "passed"
    if term is not None:
        return "scheduled"
    return "unselected" if in_plan and future_terms else "unavailable"


def _schedule_window(graph: CourseGraph, cid: str, completed: dict[str, int], critical_length: int):
    """Critical-path window (earliest, latest term) from prerequisite chains alone.

    Completed courses are pinned to the term they were passed in. Otherwise slack is how much
    shorter the longest chain through the course is than the plan's critical path, so
    slack == 0 means "on the critical path".
    """
    if cid in completed:
        return completed[cid], completed[cid]
    return graph.earliest(cid), critical_length - graph.tail(cid) + 1


def _timeline_entry(term, alias_map: AliasMap | None = None, cohort: int | None = None) -> dict:
    return {
        "term": term.term,
        "credits": term.total_credits,
        "courses": [
            {
                "id": c.course_id,
                "display_id": alias_map.display_id(c.course_id, cohort) if alias_map else c.course_id,
                "name": c.name,
                "credits": c.credits,
                "group_id": c.group_id,
            }
            for c in term.courses
        ],
    }
