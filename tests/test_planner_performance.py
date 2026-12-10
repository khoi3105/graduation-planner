"""Regression tests for planner cold-load and production logging overhead."""

import json
from types import SimpleNamespace

from planner import service, sources
from planner.request import Horizon, PlanRequest


def _patch_service(monkeypatch, attribute, replacement):
    monkeypatch.setattr(service, attribute.__name__, replacement)


def test_load_inputs_converts_curriculum_once(monkeypatch):
    calls = 0
    original = service.load_curriculum_and_offerings

    def counted_loader(*args, **kwargs):
        nonlocal calls
        calls += 1
        return original(*args, **kwargs)

    _patch_service(monkeypatch, original, counted_loader)
    request = PlanRequest.from_query({"case": ["3"], "major": ["cntt"], "cohort": ["2049"]})
    curriculum, major = sources.resolve_curriculum_path(request.major, request.ctdt)

    inputs = service.load_inputs(request, curriculum, major)

    assert calls == 1
    assert inputs.courses
    assert len(inputs.all_courses) >= len(inputs.courses)


def test_cohort_offerings_are_filtered_and_cached_in_memory(tmp_path, monkeypatch):
    offerings_file = tmp_path / "offerings.json"
    rows = [
        {"course_id": "OWN", "term": 1, "cohort": 2025},
        {"course_id": "FALLBACK", "term": 2, "cohort": 2024},
        {"course_id": "OWN", "term": 3, "cohort": 2024},
    ]
    offerings_file.write_text(json.dumps(rows), encoding="utf-8")
    json_loads = sources.json.loads
    loads = 0

    def counted_loads(*args, **kwargs):
        nonlocal loads
        loads += 1
        return json_loads(*args, **kwargs)

    def no_serialization(*_args, **_kwargs):
        raise AssertionError("cohort filtering should not serialize temporary JSON")

    monkeypatch.setattr(sources.json, "loads", counted_loads)
    monkeypatch.setattr(sources.json, "dumps", no_serialization)

    first = sources.cohort_offerings_data(offerings_file, "K25")
    second = sources.cohort_offerings_data(offerings_file, "K25")

    assert first == (rows[0], rows[1])
    assert second is first
    assert loads == 1


def test_run_solver_skips_console_formatting_without_debug(monkeypatch):
    monkeypatch.delenv("PLANNER_DEBUG", raising=False)
    output = SimpleNamespace(schedule=[object()])
    _patch_service(monkeypatch, service.solve_academic_plan, lambda **kwargs: output)
    _patch_service(
        monkeypatch, service.print_schedule, lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("formatted"))
    )
    _patch_service(
        monkeypatch,
        service.print_group_credit_summary,
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("formatted")),
    )
    inputs = service.PlanInputs(
        groups=[], courses=[], all_courses=[], completed={}, case_name="test", cohort=2025, major="cntt"
    )

    result, elapsed, summary = service.run_solver(
        inputs, PlanRequest(), Horizon(terms=4, terms_per_year=2, min_credits=0, max_credits=20), object()
    )

    assert result is output
    assert elapsed >= 0
    assert summary == ""


def test_run_solver_includes_console_summary_with_debug(monkeypatch):
    monkeypatch.setenv("PLANNER_DEBUG", "1")
    output = SimpleNamespace(schedule=[object()])
    _patch_service(monkeypatch, service.solve_academic_plan, lambda **kwargs: output)
    _patch_service(monkeypatch, service.print_schedule, lambda *args, **kwargs: print("schedule detail"))
    _patch_service(
        monkeypatch, service.print_group_credit_summary, lambda *args, **kwargs: print("credit summary")
    )
    inputs = service.PlanInputs(
        groups=[], courses=[], all_courses=[], completed={}, case_name="test", cohort=2025, major="cntt"
    )

    result, elapsed, summary = service.run_solver(
        inputs, PlanRequest(), Horizon(terms=4, terms_per_year=2, min_credits=0, max_credits=20), object()
    )

    assert result is output
    assert elapsed >= 0
    assert "schedule detail" in summary
    assert "credit summary" in summary