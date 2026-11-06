"""Focused behavior checks for individual solver constraints."""

import pytest

from constraints_engine.flags import ConstraintBit
from mvp.schema import Course, Group, SolverConfig

from tests.constraint_engine.support import sample_inputs, solve_sample


def test_solver_returns_ordered_plan_and_preserves_inputs():
    groups, courses, config = sample_inputs()
    before = (list(groups), list(courses), config)

    output = solve_sample(groups, courses, config, mask=25)

    assert output.status in {"OPTIMAL", "FEASIBLE"}
    scheduled = [
        (term.term, [course.course_id for course in term.courses])
        for term in output.schedule
    ]
    assert scheduled == [(1, ["A0000001"]), (2, ["A0000002"])]
    assert (groups, courses, config) == before


def test_credit_load_constraint_rejects_below_minimum():
    group = Group("G_BB", "Required", 3, ["A0000001"])
    courses = [Course("A0000001", "Foundations", 3, [], [(1, 2025)],
                      "Bắt buộc", group)]
    config = SolverConfig(min_credits_per_term=6, max_credits_per_term=6,
                          max_terms=1)

    constrained = solve_sample([group], courses, config, mask=21)
    relaxed = solve_sample([group], courses, config, mask=17)

    assert constrained.status == "INFEASIBLE"
    assert relaxed.status in {"OPTIMAL", "FEASIBLE"}


def test_passed_course_is_pinned_to_its_recorded_term():
    groups, courses, _ = sample_inputs()
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=6,
                          max_terms=2, completed_courses=["A0000001"])

    output = solve_sample(groups, courses, config, mask=25)
    terms_by_course = {
        course.course_id: [term.term]
        for term in output.schedule
        for course in term.courses
    }

    assert output.status in {"OPTIMAL", "FEASIBLE"}
    assert terms_by_course["A0000001"] == [1]
    assert len(terms_by_course["A0000002"]) == 1


def test_mutually_exclusive_group_cannot_satisfy_both_choices():
    group = Group("DC_KHXH_TC", "Elective alternatives", 4,
                  ["A0000001", "A0000002"])
    courses = [
        Course("A0000001", "Choice 1", 2, [], [(1, 2025)], "Tự chọn", group),
        Course("A0000002", "Choice 2", 2, [], [(1, 2025)], "Tự chọn", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=4,
                          max_terms=1)

    strict = solve_sample([group], courses, config)
    without_exclusion = solve_sample(
        [group], courses, config,
        mask=ConstraintBit.ALL_STRICT & ~ConstraintBit.MUTUALLY_EXCLUSIVE,
    )

    assert strict.status == "INFEASIBLE"
    assert without_exclusion.status in {"OPTIMAL", "FEASIBLE"}


def test_milestone_constraint_blocks_course_before_required_credits():
    group = Group("G_BB", "Required", 9,
                  ["A0000001", "A0000002", "A0000003"])
    courses = [
        Course("A0000001", "First", 3, [], [(1, 2025)], "Bắt buộc", group),
        Course("A0000002", "Second", 3, [], [(1, 2025)], "Bắt buộc", group),
        Course("A0000003", "Milestone course", 3,
               ["A0000001", "A0000002"], [(1, 2025)], "Bắt buộc", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=9,
                          max_terms=3)

    output = solve_sample([group], courses, config, milestones=[(2, 7)])

    assert output.status == "INFEASIBLE"


@pytest.mark.xfail(
    strict=True,
    reason="is_active is not currently linked to nonzero term load",
)
def test_continuity_constraint_rejects_an_intermediate_empty_term():
    group = Group("G_BB", "Required", 6, ["A0000001", "A0000002"])
    courses = [
        Course("A0000001", "Term one", 3, [], [(1, 2025)],
               "Bắt buộc", group),
        Course("A0000002", "Term three", 3, [], [(3, 2025)],
               "Bắt buộc", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=3,
                          max_terms=3)

    strict = solve_sample([group], courses, config)
    without_continuity = solve_sample(
        [group], courses, config,
        mask=ConstraintBit.ALL_STRICT & ~ConstraintBit.CONTIGUOUS_STUDY,
    )

    assert strict.status == "INFEASIBLE"
    assert without_continuity.status in {"OPTIMAL", "FEASIBLE"}
