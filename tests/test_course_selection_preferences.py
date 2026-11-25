"""
Unit tests for course selection preferences:
- Global exclusion (exclude course entirely)
- Term exclusion (exclude course from specific term(s))
- Included courses (force course to be chosen)
- Query parameter parsing for exclude and term-exclude
"""

from pathlib import Path
import pytest

from constraints_engine.preprocessor import load_raw_mvp_data
from constraints_engine.solver import solve_academic_plan
from mvp.schema import SolverConfig
from web_app import parse_excluded_courses, parse_course_list, solve_academic_plan_for_frontend

CTDT_KTPM = Path(__file__).resolve().parents[1] / "mvp" / "cn" / "ctdt_cn_ktpm.json"

COMPLETED_CASE2 = {
    "CSC00004": 1, "CSC10012": 1, "MTH00009": 1, "CSC10121": 1,
    "BAA00004": 2, "MTH00058": 2, "CSC10004": 2, "PHY00005": 2,
    "CSC10003": 3, "MTH00005": 3, "MTH00008": 3, "CSC10009": 3,
    "CSC10014": 4, "MTH00006": 4, "CSC10008": 4, "BAA00005": 4,
}


def test_parse_excluded_courses():
    """Verify parsing of query parameters with pure course IDs and term specs."""
    raw = ["CSC13008", "CSC13102:6", "CSC14005=7", "CSC13102:9", ""]
    g_ex, t_ex = parse_excluded_courses(raw)
    assert g_ex == ["CSC13008"]
    assert t_ex == {
        "CSC13102": [6, 9],
        "CSC14005": [7],
    }

    # Combined with comma and semicolon
    g_ex2, t_ex2 = parse_excluded_courses("CSC10001,CSC10002:5;CSC10003:8")
    assert g_ex2 == ["CSC10001"]
    assert t_ex2 == {"CSC10002": [5], "CSC10003": [8]}


def test_term_exclusion_moves_course_to_other_term():
    """
    In KTPM Case 2, CSC13102 is normally placed in Term 7.
    When excluded from Term 7 (and forced with included_courses),
    it must NOT be scheduled in Term 7, but placed in another term.
    """
    groups, courses = load_raw_mvp_data(ctdt_path=CTDT_KTPM)
    cfg = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=list(COMPLETED_CASE2.keys()),
        included_courses=["CSC13102"],
        term_excluded_courses={"CSC13102": [7]},
    )
    out = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=cfg,
        cohort=2025,
        completed_courses=COMPLETED_CASE2,
        constraint_mask="111111111",
        num_terms=12,
        terms_per_year=3,
    )
    assert out.status == "OPTIMAL"
    placed_terms = [
        ts.term for ts in out.schedule
        if any(c.course_id == "CSC13102" for c in ts.courses)
    ]
    assert len(placed_terms) == 1
    assert placed_terms[0] != 7, f"CSC13102 must not be in Term 7, but found in Term {placed_terms[0]}"


def test_global_exclusion_removes_course_completely():
    """Verify global exclusion completely removes course from schedule."""
    groups, courses = load_raw_mvp_data(ctdt_path=CTDT_KTPM)
    cfg = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=list(COMPLETED_CASE2.keys()),
        excluded_courses=["CSC13102"],
    )
    out = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=cfg,
        cohort=2025,
        completed_courses=COMPLETED_CASE2,
        constraint_mask="111111111",
        num_terms=12,
        terms_per_year=3,
    )
    assert out.status in ("OPTIMAL", "FEASIBLE")
    all_scheduled = [
        c.course_id for ts in out.schedule for c in ts.courses
    ]
    assert "CSC13102" not in all_scheduled
    assert "CSC13102" in out.unselected_courses


def test_pin_takes_precedence_over_term_exclude():
    """If a course is pinned to Term 7 and also excluded from Term 7, pin takes precedence."""
    groups, courses = load_raw_mvp_data(ctdt_path=CTDT_KTPM)
    cfg = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=list(COMPLETED_CASE2.keys()),
        pinned_courses={"CSC13102": 7},
        term_excluded_courses={"CSC13102": [7]},
    )
    out = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=cfg,
        cohort=2025,
        completed_courses=COMPLETED_CASE2,
        constraint_mask="111111111",
        num_terms=12,
        terms_per_year=3,
    )
    assert out.status == "OPTIMAL"
    placed_terms = [
        ts.term for ts in out.schedule
        if any(c.course_id == "CSC13102" for c in ts.courses)
    ]
    assert placed_terms == [7]


def test_web_app_term_exclude_integration():
    """Verify solve_academic_plan_for_frontend handles term_excluded_courses."""
    res = solve_academic_plan_for_frontend(
        case="2",
        major="ktpm",
        term_excluded_courses={"CSC13102": [7]},
        included_courses=["CSC13102"],
    )
    assert res["status"] == "OPTIMAL"
    placed_term = None
    for term_data in res["timeline"]:
        for c in term_data["courses"]:
            if c["id"] == "CSC13102":
                placed_term = term_data["term"]
    assert placed_term is not None
    assert placed_term != 7
