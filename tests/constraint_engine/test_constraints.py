"""Focused behavior checks for individual solver constraints."""

import pytest
from ortools.sat.python import cp_model

from constraints_engine.flags import ConstraintBit
from constraints_engine.preprocessor import prepare_academic_data
from constraints_engine.solver import build_cpsat_academic_model
from curriculum.schema import Course, Group, SolverConfig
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


def _milestone_inputs():
    """Three 3-credit courses; the third needs both others first.

    Everything is offered in terms 1-3 (A0000003 from term 2), so offerings,
    prerequisites and credit ceilings alone are satisfiable: A1+A2 in term 1,
    A3 in term 2. Only the milestone can make this infeasible, because at most
    6 credits can be earned before A3 can start.
    """
    group = Group("G_BB", "Required", 9,
                  ["A0000001", "A0000002", "A0000003"])
    all_terms = [(1, 2025), (2, 2025), (3, 2025)]
    courses = [
        Course("A0000001", "First", 3, [], all_terms, "Bắt buộc", group),
        Course("A0000002", "Second", 3, [], all_terms, "Bắt buộc", group),
        Course("A0000003", "Milestone course", 3,
               ["A0000001", "A0000002"], all_terms[1:], "Bắt buộc", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=9,
                          max_terms=3)
    return group, courses, config


def test_milestone_constraint_blocks_course_before_required_credits():
    group, courses, config = _milestone_inputs()

    strict = solve_sample([group], courses, config, milestones=[(2, 7)])
    without_milestone = solve_sample(
        [group], courses, config, milestones=[(2, 7)],
        mask=ConstraintBit.ALL_STRICT & ~ConstraintBit.CREDIT_MILESTONES,
    )

    assert strict.status == "INFEASIBLE"
    assert without_milestone.status in {"OPTIMAL", "FEASIBLE"}


def test_milestone_constraint_allows_course_once_credits_are_reachable():
    group, courses, config = _milestone_inputs()

    output = solve_sample([group], courses, config, milestones=[(2, 6)])

    assert output.status in {"OPTIMAL", "FEASIBLE"}
    term_by_course = {
        course.course_id: term.term
        for term in output.schedule
        for course in term.courses
    }
    assert term_by_course["A0000003"] > max(
        term_by_course["A0000001"], term_by_course["A0000002"]
    )


def test_milestone_constraint_does_not_double_count_completed_with_term():
    group = Group("G_BB", "Required", 9, ["A0000001", "A0000002", "A0000003"])
    all_terms = [(1, 2025), (2, 2025), (3, 2025)]
    courses = [
        Course("A0000001", "First", 3, [], all_terms, "Bắt buộc", group),
        Course("A0000002", "Second", 3, [], all_terms, "Bắt buộc", group),
        Course("A0000003", "Milestone course", 3, [], all_terms, "Bắt buộc", group),
    ]
    # A0000001 (3 TC) passed in Term 1 (with COHORT_SCHEDULE, Term 1 is past so A0000002
    # cannot be scheduled in Term 1) -> pinning A0000003 (requires 5 TC) to Term 2
    # only has 3 real credits before Term 2, so it must be INFEASIBLE (not double-counted as 6 TC).
    config = SolverConfig(
        min_credits_per_term=0,
        max_credits_per_term=9,
        max_terms=3,
        completed_courses={"A0000001": 1},
        pinned_courses={"A0000003": 2},
    )
    mask = ConstraintBit.ALL_STRICT | ConstraintBit.COHORT_SCHEDULE
    strict = solve_sample([group], courses, config, mask=mask, cohort=2026, milestones=[(2, 5)])
    assert strict.status == "INFEASIBLE"

    # Pinning A0000003 to Term 3 allows taking A0000002 (3 TC) in Term 2 -> 6 >= 5 TC.
    config_ok = SolverConfig(
        min_credits_per_term=0,
        max_credits_per_term=9,
        max_terms=3,
        completed_courses={"A0000001": 1},
        pinned_courses={"A0000003": 3},
    )
    feasible = solve_sample([group], courses, config_ok, mask=mask, cohort=2026, milestones=[(2, 5)])
    assert feasible.status in {"OPTIMAL", "FEASIBLE"}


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


def _empty_last_term_inputs():
    """A1 only in term type 1, A2 only in type 2; nobody is offered in type 3.

    With three terms, term index 2 can never hold a course, so its load is 0.
    """
    group = Group("G_BB", "Required", 6, ["A0000001", "A0000002"])
    courses = [
        Course("A0000001", "Term one", 3, [], [(1, 2025)],
               "Bắt buộc", group),
        Course("A0000002", "Term two", 3, [], [(2, 2025)],
               "Bắt buộc", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=3,
                          max_terms=3)
    return [group], courses, config


@pytest.mark.parametrize(
    ("term", "active", "feasible"),
    [
        (0, 1, True),    # non-empty term may be active
        (1, 1, True),
        (2, 0, True),    # empty term may be inactive
        (0, 0, False),   # non-empty term cannot be inactive
        (1, 0, False),
        (2, 1, False),   # empty term cannot be active
    ],
)
def test_is_active_holds_exactly_when_term_has_load(term, active, feasible):
    groups, courses, config = _empty_last_term_inputs()
    bundle = prepare_academic_data(groups, courses, config, num_terms=3)
    model, _, _, _ = build_cpsat_academic_model(bundle)
    model.add(bundle["is_active"][term] == active)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5
    solver.parameters.num_workers = 1
    status = solver.status_name(solver.solve(model))

    if feasible:
        assert status in {"OPTIMAL", "FEASIBLE"}
    else:
        assert status == "INFEASIBLE"
