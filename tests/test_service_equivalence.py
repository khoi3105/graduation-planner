"""Integration tests for equivalent_courses.json wiring in planner/service.py (TASK-05)."""

import logging

from planner import service
from planner.request import PlanRequest
from tests.cases import get_test_case


def _clear_service_caches():
    service._results._items.clear()
    service._inputs_cache._items.clear()
    service._equiv_cache._items.clear()


def test_solve_plan_applies_legacy_equivalence_credit_transfer():
    """
    Passing legacy code MTH00003 (equivalent to MTH00005 in EQ_008) through solve_plan
    must credit MTH00005 and keep the full Case 2 roadmap OPTIMAL/FEASIBLE without
    re-scheduling MTH00005 in future terms or adding MTH00003 as NGOAI_CTDT.
    """
    _clear_service_caches()
    comp2, _, _ = get_test_case("2")
    comp_legacy = {("MTH00003" if k == "MTH00005" else k): v for k, v in comp2.items()}
    comp_str = ",".join(f"{k}:{v}" for k, v in comp_legacy.items())

    req = PlanRequest.from_query({
        "case": ["2"],
        "major": ["cntt"],
        "cohort": ["2025"],
        "fallback": ["0"],
        "completed": [comp_str],
    })
    payload = service.solve_plan(req)

    assert payload["status"] in ("OPTIMAL", "FEASIBLE")
    scheduled_after_past = [
        c["id"]
        for t in payload["timeline"]
        if t["term"] > 4
        for c in t["courses"]
    ]
    assert "MTH00005" not in scheduled_after_past
    assert all(c["id"] != "MTH00003" for t in payload["timeline"] for c in t["courses"])


def test_solve_plan_survives_missing_or_corrupt_equivalent_courses_file(tmp_path, monkeypatch, caplog):
    """Missing or malformed equivalent_courses.json must warn and fall back cleanly."""
    monkeypatch.setenv("PLANNER_DEBUG", "1")
    missing = tmp_path / "does_not_exist.json"
    monkeypatch.setattr(service, "_EQUIVALENT_COURSES_FILE", missing)
    _clear_service_caches()

    with caplog.at_level(logging.WARNING, logger="planner.service"):
        payload_missing = service.solve_plan(
            PlanRequest.from_query({"case": ["3"], "major": ["cntt"], "fallback": ["0"]})
        )
    assert payload_missing["status"] in ("OPTIMAL", "FEASIBLE")
    assert any("equivalent courses" in rec.message for rec in caplog.records)

    corrupt = tmp_path / "bad_equiv.json"
    corrupt.write_text("{not valid json", encoding="utf-8")
    monkeypatch.setattr(service, "_EQUIVALENT_COURSES_FILE", corrupt)
    _clear_service_caches()
    caplog.clear()

    with caplog.at_level(logging.WARNING, logger="planner.service"):
        payload_corrupt = service.solve_plan(
            PlanRequest.from_query({"case": ["3"], "major": ["cntt"], "fallback": ["0"]})
        )
    assert payload_corrupt["status"] in ("OPTIMAL", "FEASIBLE")
    assert any("equivalent courses" in rec.message for rec in caplog.records)


def test_solve_plan_without_legacy_courses_stays_optimal():
    """Requests without legacy course codes behave identically and stay OPTIMAL."""
    _clear_service_caches()
    payload = service.solve_plan(
        PlanRequest.from_query({"case": ["3"], "major": ["cntt"], "fallback": ["0"]})
    )
    assert payload["status"] == "OPTIMAL"
