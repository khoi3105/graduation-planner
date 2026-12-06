"""Load -> solve -> analyse -> serialise.

`solve_plan(request)` is the only entry point. Results are cached per (request, input-file
stamp) and the number of simultaneous CP-SAT solves is capped.
"""
from __future__ import annotations

import copy

import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from constraints_engine import load_equivalent_courses, solve_academic_plan
from mvp.convert_data import load_curriculum_and_offerings
from mvp.schema import SolverConfig
from tests.cases import get_test_case, get_test_case_failed, list_test_cases

from .diagnostics import summarize_error
from .explain import ExplainContext, explain_course
from .graph import CourseGraph
from .request import Horizon, PlanRequest, resolve_horizon
from .sources import (
    DEPENDENCIES_FILE,
    OFFERINGS_FILE,
    cohort_offerings_path,
    expand_offered_terms,
    file_stamp,
    resolve_curriculum_path,
)

log = logging.getLogger("planner.service")

# One flag per constraint implemented by constraints_engine; "1" enables it.
ENABLE_ALL_CONSTRAINTS = "1" * 9
MAX_CONCURRENT_SOLVES = 2
RESULT_CACHE_SIZE = 64  # headroom for speculative warm-up results
_EQUIVALENT_COURSES_FILE = OFFERINGS_FILE.parent / "equivalent_courses.json"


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

    @property
    def last_done_term(self) -> int:
        return max(list(self.completed.values()) + list(self.failed.values()), default=0)


class _LruCache:
    def __init__(self, size: int):
        self._size = size
        self._items: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            if key not in self._items:
                return None
            self._items.move_to_end(key)
            return self._items[key]

    def put(self, key, value) -> None:
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._size:
                self._items.popitem(last=False)


_results = _LruCache(RESULT_CACHE_SIZE)
_inputs_cache = _LruCache(16)
_equiv_cache = _LruCache(4)
_solve_slots = threading.BoundedSemaphore(MAX_CONCURRENT_SOLVES)

# Single-flight and activity tracking, used by planner.warmup so speculative solves never get in
# the way of a real request and an identical request is never solved twice.
_flight_lock = threading.Lock()
_inflight: dict = {}
_foreground = 0
_last_foreground_end = 0.0
_listeners: list = []


def add_request_listener(callback) -> None:
    """`callback(request)` runs after every successful foreground solve."""
    _listeners.append(callback)


def is_idle(grace_seconds: float = 2.0) -> bool:
    """No real request is running and none finished in the last `grace_seconds`."""
    with _flight_lock:
        return _foreground == 0 and (time.monotonic() - _last_foreground_end) >= grace_seconds


def _load_equivalent_groups(path: Path | None = None) -> list:
    target = path or _EQUIVALENT_COURSES_FILE
    key = file_stamp(target)
    cached = _equiv_cache.get(key)
    if cached is not None:
        return cached
    try:
        groups = load_equivalent_courses(target)
    except Exception:  # noqa: BLE001 - missing/corrupt optional file must not break /api/run
        log.warning("Could not load equivalent courses from %s; continuing without equivalence mapping", target, exc_info=True)
        return []
    _equiv_cache.put(key, groups)
    return groups


def _cache_key(request: PlanRequest):
    curriculum, _ = resolve_curriculum_path(request.major, request.ctdt)
    return (request, file_stamp(curriculum, OFFERINGS_FILE, DEPENDENCIES_FILE, _EQUIVALENT_COURSES_FILE))


def has_cached(request: PlanRequest) -> bool:
    try:
        return _results.get(_cache_key(request)) is not None
    except Exception:  # noqa: BLE001
        return False


def solve_plan(request: PlanRequest, *, background: bool = False) -> dict:
    """Solve (or fetch from cache). `background=True` marks a speculative warm-up solve."""
    global _foreground
    horizon = resolve_horizon(request)
    key = _cache_key(request)

    cached = _results.get(key)
    if cached is not None:
        return {**cached, "cache_hit": True}

    # Single flight: if the same request is already being solved (possibly by the warmer), wait
    # for that result instead of solving it again.
    with _flight_lock:
        waiting_on = _inflight.get(key)
        if waiting_on is None:
            _inflight[key] = threading.Event()
        if not background:
            _foreground += 1
    if waiting_on is not None:
        try:
            waiting_on.wait()
        finally:
            if not background:
                _end_foreground()
        cached = _results.get(key)
        return {**cached, "cache_hit": True} if cached is not None else solve_plan(request, background=background)

    try:
        with _solve_slots:
            curriculum, major = resolve_curriculum_path(request.major, request.ctdt)
            inputs = load_inputs(request, curriculum, major)
            config = build_config(inputs, request, horizon)
            engine_terms = engine_offered_terms(inputs, config, horizon, request)
            output, elapsed, summary_text = run_solver(inputs, request, horizon, config)
        output = without_rescue_plan(output)
        payload = serialize_plan(request, horizon, inputs, output, elapsed, engine_terms, summary_text=summary_text)
        _results.put(key, payload)
    finally:
        with _flight_lock:
            _inflight.pop(key).set()
        if not background:
            _end_foreground()

    if not background:
        for callback in _listeners:
            try:
                callback(request)
            except Exception:  # noqa: BLE001 - warm-up hooks must never break a response
                log.warning("request listener failed", exc_info=True)
    return payload


def _end_foreground() -> None:
    global _foreground, _last_foreground_end
    with _flight_lock:
        _foreground -= 1
        _last_foreground_end = time.monotonic()


def without_rescue_plan(output):
    """When the request has no plan, show none.

    On an infeasible request the engine still builds a "rescue" plan with some limits relaxed. The
    page does not show it: a plan that silently differs from what the student asked for is
    confusing. The student gets the reasons and the verified options instead (see diagnostics) and
    picks one, which re-solves with the new inputs.
    """
    if output is None or output.status in ("OPTIMAL", "FEASIBLE") or not output.schedule:
        return output
    hidden = copy.copy(output)
    hidden.schedule = []
    return hidden


def load_inputs(request: PlanRequest, curriculum: Path, major: str) -> PlanInputs:
    default_completed, case_name, default_cohort = get_test_case(request.case)
    default_failed = get_test_case_failed(request.case)
    if request.completed:
        completed = request.completed_courses
        case_name = f"Imported ({len(completed)} passed)"
        raw_failed = request.failed_courses
    elif request.case == "imported":
        completed = {}
        case_name = "Imported (0 passed)"
        raw_failed = request.failed_courses
    else:
        completed = default_completed
        raw_failed = request.failed_courses if request.failed else default_failed
    failed = {cid: t for cid, t in raw_failed.items() if cid not in completed}
    cohort = request.cohort if request.cohort is not None else default_cohort
    offerings = cohort_offerings_path(OFFERINGS_FILE, cohort)
    cache_key = (
        request.case,
        request.completed,
        request.failed,
        cohort,
        major,
        str(curriculum),
        str(offerings),
        file_stamp(curriculum, offerings, DEPENDENCIES_FILE, _EQUIVALENT_COURSES_FILE),
    )
    cached = _inputs_cache.get(cache_key)
    if cached is not None:
        return cached

    paths = dict(ctdt_path=curriculum, mo_hp_path=offerings, dependencies_path=DEPENDENCIES_FILE)

    # convert_data owns the "has an offering" filter, so it is asked twice rather than
    # re-implemented here.
    groups, courses = load_curriculum_and_offerings(**paths, filter_no_offerings=True)
    _, all_courses = load_curriculum_and_offerings(**paths)
    equivalent_groups = _load_equivalent_groups()
    inputs = PlanInputs(
        groups, courses, all_courses, completed, case_name, cohort, major,
        failed=failed, equivalent_groups=equivalent_groups,
    )
    _inputs_cache.put(cache_key, inputs)
    return inputs


def build_config(inputs: PlanInputs, request: PlanRequest, horizon: Horizon) -> SolverConfig:
    return SolverConfig(
        min_credits_per_term=horizon.min_credits,
        max_credits_per_term=horizon.max_credits,
        max_terms=horizon.terms,
        completed_courses=list(inputs.completed),
        failed_courses=dict(inputs.failed),
        equivalent_groups=list(inputs.equivalent_groups),
        pinned_courses=request.pins,
        excluded_courses=request.excluded_courses,
        term_excluded_courses=request.term_excluded_courses,
        included_courses=request.included_courses,
    )


def engine_offered_terms(inputs: PlanInputs, config, horizon: Horizon, request: PlanRequest) -> dict[str, list[int]] | None:
    """Terms each course can be taken in, read from the engine's own availability matrix.

    Availability depends on the student's cohort and on fast-track, and the engine validates
    pins against this matrix (`O[course, term - 1]`), so using it for the UI keeps "offered
    here" and "can be pinned here" identical. Returns None if the matrix cannot be built, in
    which case the slot-based estimate in sources.expand_offered_terms is used.
    """
    try:
        from constraints_engine.preprocessor import build_availability_matrix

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
    except Exception:  # noqa: BLE001 - a diagnostics helper must never break the plan
        log.warning("Could not read the engine's availability matrix; using slot-based offered terms", exc_info=True)
        return None


def run_solver(inputs: PlanInputs, request: PlanRequest, horizon: Horizon, config):
    import contextlib
    import io
    from tests.cases.display import print_group_credit_summary, print_schedule

    objective_map = (
        ("c_ideal", "C_ideal"),
        ("m1", "M1"),
        ("m2", "M2"),
        ("w1", "w1"),
        ("w2", "w2"),
    )
    objective_options = {
        opt_key: getattr(request, req_attr)
        for req_attr, opt_key in objective_map
        if getattr(request, req_attr) is not None
    }

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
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
        if output and output.schedule:
            print_schedule(output.schedule, title=f"LỘ TRÌNH HỌC TẬP - {inputs.case_name}")
            print_group_credit_summary(output.schedule, completed_courses=inputs.completed, groups=inputs.groups)

    summary_text = buf.getvalue()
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
    for course in course_by_id.values():
        cid = course.id
        passed = cid in completed
        term = completed[cid] if passed else placed_term.get(cid)
        es, ls = _schedule_window(graph, cid, completed, critical_length)
        slack = ls - es
        nodes.append({
            "id": cid,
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
            "reasons": explain_course(course, explain_ctx),
        })
        edges.extend({"source": p, "target": cid} for p in graph.prerequisites[cid])

    nodes.sort(key=lambda node: (node["term"] or 0, node["id"]))

    warnings = []
    if graph.cycle_edges:
        warnings.append({"code": "prerequisite_cycle", "edges": sorted(graph.cycle_edges)})
    dropped_by_group = {
        g.id: list(getattr(g, "dropped_due_to_no_offering", []) or [])
        for g in inputs.groups
        if getattr(g, "dropped_due_to_no_offering", None)
    }
    if dropped_by_group:
        from constraints_engine.preprocessor import build_curriculum_matrices, build_index_mappings

        (c2i, _), _, (g2i, _) = build_index_mappings(inputs.courses, [], inputs.groups)
        filter_warnings: list[str] = []
        build_curriculum_matrices(
            inputs.groups,
            inputs.courses,
            c2i,
            g2i,
            dropped_due_to_no_offering=dropped_by_group,
            warnings=filter_warnings,
        )
        warnings.extend(
            {"code": "group_mandatory_due_to_no_offering", "message": msg}
            for msg in filter_warnings
        )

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
        "timeline": [_timeline_entry(term) for term in output.schedule],
        "limits": {
            "min_credits": horizon.min_credits,
            "max_credits": horizon.max_credits,
            "terms": horizon.terms,
            "terms_per_year": horizon.terms_per_year,
            "fast_track": request.fast_track,
            "major": inputs.major,
            "offerings_source": "engine" if engine_terms is not None else "slots",
            "pinned_courses": request.pins,
            "excluded_courses": request.excluded_courses,
            "term_excluded_courses": request.term_excluded_courses,
        },
        "unselected_courses": output.unselected_courses,
        "warnings": warnings,
        "summary_text": summary_text,
        "error": output.error_message,
        "diagnostics": summarize_error(output.error_message, getattr(output, "diagnostic_report", None)),
    }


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


def _timeline_entry(term) -> dict:
    return {
        "term": term.term,
        "credits": term.total_credits,
        "courses": [
            {"id": c.course_id, "name": c.name, "credits": c.credits, "group_id": c.group_id}
            for c in term.courses
        ],
    }
