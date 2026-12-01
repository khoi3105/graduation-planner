"""Keep the solver warm.

Two jobs, both on one low-priority daemon thread:

1. Boot warm-up: import the heavy solver modules and solve the default request for every test
   case, so the first visitor hits a populated cache instead of a cold CP-SAT.
2. Idle warm-up: after each real request, queue the changes a user is most likely to make next
   (toggle fast-track, switch test case) and solve them only while no real request is running.

Speculative solves use the same cache as real ones (service.solve_plan), so a later request for
the same thing is instant, and a real request for something being solved right now waits for that
result instead of starting a duplicate (single flight).

Usage, once at server start-up:

    from planner import warmup
    warmup.start()
"""
from __future__ import annotations

import dataclasses
import logging
import queue
import threading
import time

from . import service
from .request import PlanRequest

log = logging.getLogger("planner.warmup")

# A solve now takes ~3s (compiled with Cython) instead of ~15s, so a speculative solve that happens to
# be running when a real request arrives costs that request at most ~3s of waiting. That makes a short
# quiet period enough; the old 2s grace only paid off when a collision could cost 15s.
IDLE_GRACE_SECONDS = 0.75  # how long the server must be quiet before a speculative solve starts
MAX_SEEN = 512             # bound on remembered speculative requests
_started = False
_queue: "queue.Queue[PlanRequest]" = queue.Queue(maxsize=64)
_seen: set[PlanRequest] = set()
_stop = threading.Event()


def _case_ids() -> list[str]:
    """Test-case ids, defensively: list_test_cases() may return dicts, tuples or objects."""
    try:
        from tests.cases import list_test_cases

        ids = []
        for case in list_test_cases():
            cid = case.get("id") if isinstance(case, dict) else case[0] if isinstance(case, (tuple, list)) else getattr(case, "id", case)
            ids.append(str(cid))
        return ids
    except Exception:  # noqa: BLE001
        log.warning("Could not list test cases for warm-up", exc_info=True)
        return []


def _neighbours(request: PlanRequest) -> list[PlanRequest]:
    """Likely next requests after `request`, most likely first."""
    out = [dataclasses.replace(request, fast_track=not request.fast_track)]
    if not request.completed and request.case != "imported":
        for cid in _case_ids():
            if cid != request.case:
                out.append(dataclasses.replace(request, case=cid, pinned=(), excluded=(), term_excluded=(), included=()))
    return out


def _enqueue(request: PlanRequest) -> None:
    if request in _seen:
        return
    if len(_seen) >= MAX_SEEN:
        _seen.clear()
    _seen.add(request)
    try:
        _queue.put_nowait(request)
    except queue.Full:
        pass


def _on_request(request: PlanRequest) -> None:
    for neighbour in _neighbours(request):
        _enqueue(neighbour)


def _wait_until_idle() -> bool:
    while not _stop.is_set():
        if service.is_idle(IDLE_GRACE_SECONDS):
            return True
        _stop.wait(0.25)
    return False


def _solve_quietly(request: PlanRequest, label: str) -> None:
    if service.has_cached(request):
        return
    started = time.perf_counter()
    try:
        service.solve_plan(request, background=True)
        log.info("warm-up %s solved in %.1fs", label, time.perf_counter() - started)
    except Exception:  # noqa: BLE001 - a failed guess must never take the server down
        log.warning("warm-up %s failed", label, exc_info=True)


def _boot() -> None:
    try:
        import ortools.sat.python.cp_model  # noqa: F401  (pay the import cost now)
    except Exception:  # noqa: BLE001
        log.debug("ortools not importable for pre-import", exc_info=True)
    ids = _case_ids()
    default = PlanRequest()
    order = [default] + [dataclasses.replace(default, case=cid) for cid in ids if cid != default.case]
    for request in order:
        if _stop.is_set():
            return
        # The first (default) request is what a new visitor asks for: do it immediately. The rest
        # only run when nobody is waiting.
        if request is not default and not _wait_until_idle():
            return
        _solve_quietly(request, f"boot case={request.case}")
        _seen.add(request)


def _run() -> None:
    _boot()
    while not _stop.is_set():
        try:
            request = _queue.get(timeout=1.0)
        except queue.Empty:
            continue
        if _wait_until_idle():
            _solve_quietly(request, f"idle case={request.case} fast_track={request.fast_track}")


def start() -> None:
    """Start the warmer once. Safe to call repeatedly."""
    global _started
    if _started:
        return
    _started = True
    service.add_request_listener(_on_request)
    threading.Thread(target=_run, name="planner-warmup", daemon=True).start()


def stop() -> None:
    _stop.set()
