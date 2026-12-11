"""Tests for failed-course handling (unlocks prerequisites, requires retake)."""
from __future__ import annotations

from constraints_engine import solve_academic_plan
from constraints_engine.conflict_analyzer import fast_pre_check
from constraints_engine.flags import ConstraintBit
from constraints_engine.preprocessor import prepare_academic_data
from curriculum.schema import Course, Group, SolverConfig
from planner.graph import CourseGraph
from planner.request import PlanRequest
from planner.service import solve_plan


def _two_course_setup():
    group = Group(
        id="G1",
        description="Core",
        credits_target=8,
        courses=["A", "B"],
    )
    c_a = Course(
        id="A",
        name="Course A",
        credits=4,
        prerequisites=[],
        terms_offered=[(1, 2026), (2, 2026), (3, 2026)],
        type_code="BB",
        group=group,
    )
    c_b = Course(
        id="B",
        name="Course B",
        credits=4,
        prerequisites=["A"],
        terms_offered=[(1, 2026), (2, 2026), (3, 2026)],
        type_code="BB",
        group=group,
    )
    return [group], [c_a, c_b]


def test_failed_prereq_unlocks_dependent_and_requires_retake():
    groups, courses = _two_course_setup()
    # A failed in term 1 -> current_term becomes 1, B unlocked for term 2, A retaken in term 3
    cfg = SolverConfig(
        min_credits_per_term=4,
        max_credits_per_term=8,
        max_terms=3,
        completed_courses={},
        failed_courses={"A": 1},
        pinned_courses={"B": 2, "A": 3},
    )
    out = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=cfg,
        cohort=2026,
        num_terms=3,
        terms_per_year=3,
        constraint_mask=ConstraintBit.ALL_STRICT | ConstraintBit.COHORT_SCHEDULE,
        auto_fallback=False,
    )
    assert out.status in ("OPTIMAL", "FEASIBLE")
    placed = {sc.course_id: ts.term for ts in out.schedule for sc in ts.courses}
    assert placed["B"] == 2
    assert placed["A"] == 3


def test_failed_course_not_counted_as_passed_and_completed_wins():
    groups, courses = _two_course_setup()
    bundle = prepare_academic_data(
        groups=groups,
        courses=courses,
        config=SolverConfig(
            min_credits_per_term=4,
            max_credits_per_term=8,
            max_terms=3,
            completed_courses={"A": 2},
            failed_courses={"A": 1},
        ),
        cohort=2026,
        num_terms=3,
        terms_per_year=3,
    )
    idx_a = bundle["course_to_id"]["A"]
    assert bundle["P"][idx_a] == 1
    assert bundle["F"][idx_a] == 0


def test_fast_precheck_allows_same_term_when_prereq_failed():
    groups, courses = _two_course_setup()
    cfg = SolverConfig(
        min_credits_per_term=4,
        max_credits_per_term=8,
        max_terms=2,
        completed_courses={},
        failed_courses={"A": 1},
    )
    bundle = prepare_academic_data(
        groups=groups,
        courses=courses,
        config=cfg,
        cohort=2026,
        num_terms=2,
        terms_per_year=3,
    )
    assert bundle["current_term"] == 1
    assert fast_pre_check(bundle, ConstraintBit.ALL_STRICT | ConstraintBit.COHORT_SCHEDULE) is None

    out = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=cfg,
        cohort=2026,
        num_terms=2,
        terms_per_year=3,
        constraint_mask=ConstraintBit.ALL_STRICT | ConstraintBit.COHORT_SCHEDULE,
        auto_fallback=False,
    )
    assert out.status in ("OPTIMAL", "FEASIBLE")
    placed = {sc.course_id: ts.term for ts in out.schedule for sc in ts.courses}
    assert placed == {"A": 2, "B": 2}


def test_course_graph_earliest_unlocked_by_failed():
    _, courses = _two_course_setup()
    graph = CourseGraph(courses, completed=(), failed=("A",))
    assert graph.earliest("B") == 1


def test_plan_request_and_solve_plan_with_failed_course():
    req = PlanRequest.from_query({
        "case": ["3"],
        "cohort": ["2026"],
        "major": ["cntt"],
        "failed": ["CSC10012:1"],
    })
    assert req.failed == (("CSC10012", 1),)
    res = solve_plan(req)
    assert res["status"] in ("OPTIMAL", "FEASIBLE")
    assert res["failed_count"] == 1

    by_id = {c["id"]: c for c in res["courses"]}
    csc10012 = by_id["CSC10012"]
    assert csc10012["failed"] is True
    assert csc10012["failed_term"] == 1
    assert csc10012["passed"] is False
    assert csc10012["term"] is not None and csc10012["term"] >= 2
    assert any(r["code"] == "retake_failed" for r in csc10012["reasons"])


def test_failed_course_can_defer_retake_when_next_offering_term_excluded():
    req = PlanRequest.from_query({
        "cohort": ["2026"],
        "completed": ["CSC00004:1,MTH00009:1,CSC10121:1"],
        "failed": ["CSC10012:1"],
        "exclude": ["CSC10012:4"],
    })
    res = solve_plan(req)
    assert res["status"] in ("OPTIMAL", "FEASIBLE")
    by_id = {c["id"]: c for c in res["courses"]}
    csc10012 = by_id["CSC10012"]
    assert csc10012["failed"] is True
    assert csc10012["term"] is not None and csc10012["term"] > 4
    # Dependent course CSC10004 can still be scheduled before CSC10012's deferred retake
    assert by_id["CSC10004"]["term"] is not None and by_id["CSC10004"]["term"] < csc10012["term"]


def test_json_test_cases_4_and_5_load_failed_courses():
    from tests.cases import get_test_case_failed, list_test_cases

    case_ids = [c["id"] for c in list_test_cases()]
    assert "4" in case_ids and "5" in case_ids
    assert get_test_case_failed("4") == {"CSC10012": 1, "CSC10004": 2}
    assert get_test_case_failed("5") == {
        "CSC00004": 1,
        "CSC10012": 1,
        "MTH00009": 1,
        "CSC10121": 1,
    }

    res4 = solve_plan(PlanRequest(case="4"))
    assert res4["status"] in ("OPTIMAL", "FEASIBLE")
    assert res4["failed_count"] == 2
    by_id4 = {c["id"]: c for c in res4["courses"]}
    assert by_id4["CSC10012"]["failed"] is True and by_id4["CSC10012"]["failed_term"] == 1
    assert by_id4["CSC10004"]["failed"] is True and by_id4["CSC10004"]["failed_term"] == 2
    assert by_id4["CSC10012"]["term"] is not None and by_id4["CSC10012"]["term"] >= 4
    assert by_id4["CSC10004"]["term"] is not None and by_id4["CSC10004"]["term"] >= 4

    res5 = solve_plan(PlanRequest(case="5"))
    assert res5["status"] in ("OPTIMAL", "FEASIBLE")
    assert res5["failed_count"] == 4
    by_id5 = {c["id"]: c for c in res5["courses"]}
    for cid in ("CSC00004", "CSC10012", "MTH00009", "CSC10121"):
        assert by_id5[cid]["failed"] is True
        assert by_id5[cid]["failed_term"] == 1
        assert by_id5[cid]["term"] is not None and by_id5[cid]["term"] >= 2


def test_graduation_milestone_blocks_early_thesis_when_real_credits_under_110():
    # Case 2 has 58 TC passed in Terms 1-4 -> before Term 5 real earned is 58 (< 110),
    # and even before Term 7 max reachable is 58 + 40 = 98 (< 110).
    for early_term in (5, 7):
        res_early = solve_plan(
            PlanRequest(case="2", fast_track=True, pinned=(("CSC10251", early_term),))
        )
        assert res_early["status"] == "INFEASIBLE"

    # Case 4 has 31 TC passed + 8 TC failed -> before Term 7 max reachable is 31 + 60 = 91 (< 110).
    res_case4_early = solve_plan(
        PlanRequest(case="4", fast_track=True, pinned=(("CSC10251", 7),))
    )
    assert res_case4_early["status"] == "INFEASIBLE"

    # Case 2 at Term 8 (58 + 3*20 = 118 >= 110) is reachable and feasible.
    res_ok = solve_plan(
        PlanRequest(case="2", fast_track=True, pinned=(("CSC10251", 8),))
    )
    assert res_ok["status"] in ("OPTIMAL", "FEASIBLE")
