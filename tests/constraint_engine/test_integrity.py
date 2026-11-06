"""Sanity and input-integrity checks for the constraints-engine pipeline."""

from copy import deepcopy
import json
from pathlib import Path
import sys

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st
from ortools.sat.python import cp_model

# Keep the test runnable from both the repository root and CI test runners.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from constraints_engine.objective import build_hierarchical_objective
from constraints_engine.flags import parse_mask
from constraints_engine.flags import ConstraintBit
from constraints_engine.preprocessor import load_raw_mvp_data, prepare_academic_data
from constraints_engine.solver import solve_academic_plan
from constraints_engine.wrapper import ConstraintRegistry, apply_constraints_by_bitmask
from mvp.convert_data import load_curriculum_and_offerings
from mvp.schema import Course, Group, SolverConfig


def _sample_inputs():
    group = Group("G_BB", "Required", 6, ["A0000001", "A0000002"])
    courses = [
        Course("A0000001", "Foundations", 3, [], [(1, 2025), (2, 2025)],
               "Bắt buộc", group),
        Course("A0000002", "Advanced", 3, ["A0000001"], [(2, 2025)],
               "Bắt buộc", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=6,
                          max_terms=2)
    return [group], courses, config


def _assert_bundle_equal(actual, expected):
    assert actual.keys() == expected.keys()
    for key in actual:
        if isinstance(actual[key], np.ndarray):
            np.testing.assert_array_equal(actual[key], expected[key])
        elif key == "G":
            assert set(actual[key].nodes) == set(expected[key].nodes)
            assert set(actual[key].edges) == set(expected[key].edges)
        else:
            assert actual[key] == expected[key], key


def test_convert_data_does_not_modify_source_files(tmp_path):
    curriculum = {
        "nhom_hoc_phan": [{
            "ma_nhom": "G_BB",
            "ten_nhom": "Required",
            "so_tin_chi_yeu_cau": 6,
            "danh_sach_hoc_phan": [{
                "ma_hoc_phan": "A0000001",
                "ten_hoc_phan": "Foundations",
                "so_tin_chi": 3,
            }],
        }]
    }
    offerings = [{"course_id": "A0000001", "term": 1, "cohort": 2025,
                  "course_type": "BB", "course_type_desc": "Bắt buộc"}]
    dependencies = []
    paths = {
        "curriculum": tmp_path / "curriculum.json",
        "offerings": tmp_path / "offerings.json",
        "dependencies": tmp_path / "dependencies.json",
    }
    for key, value in (("curriculum", curriculum), ("offerings", offerings),
                       ("dependencies", dependencies)):
        paths[key].write_text(json.dumps(value), encoding="utf-8")
    before = {key: path.read_bytes() for key, path in paths.items()}

    groups, courses = load_curriculum_and_offerings(
        paths["curriculum"], paths["offerings"], paths["dependencies"]
    )

    assert len(groups) == 1
    assert [course.id for course in courses] == ["A0000001"]
    assert {key: path.read_bytes() for key, path in paths.items()} == before


def test_prepare_academic_data_preserves_course_inputs_and_builds_sane_bundle():
    groups, courses, config = _sample_inputs()
    before = deepcopy((groups, courses, config))

    bundle = prepare_academic_data(groups, courses, config, num_terms=2)

    assert (groups, courses, config) == before
    assert bundle["Nc"] == 2
    assert bundle["Ns"] == 2
    assert bundle["W"].tolist() == [3, 3]
    assert bundle["dag_edges"] == [(0, 1)]
    assert bundle["O"].shape == (2, 2)


def test_wrapper_runs_only_enabled_rule_with_original_arguments():
    calls = []
    model = cp_model.CpModel()
    x = {(0, 0): model.new_bool_var("x")}
    y = {0: model.new_bool_var("y")}
    data = {"value": ["unchanged"]}

    def disabled_rule(received_model, received_x, received_y, received_data):
        calls.append((
            "disabled",
            received_model is model,
            received_x is x,
            received_y is y,
            received_data is data,
        ))

    def enabled_rule(received_model, received_x, received_y, received_data):
        calls.append((
            "enabled",
            received_model is model,
            received_x is x,
            received_y is y,
            received_data is data,
        ))

    registry = ConstraintRegistry()
    registry.append(disabled_rule, name="DISABLED", bit=1)
    registry.append(enabled_rule, name="ENABLED", bit=2)
    before = deepcopy(data)

    applied = apply_constraints_by_bitmask(
        model, x, y, data, mask=2, registry=registry
    )

    assert calls == [("enabled", True, True, True, True)]
    assert applied == ["BIT_1: ENABLED"]
    assert data == before


@given(st.integers(min_value=0, max_value=255))
def test_parse_mask_accepts_equivalent_integer_binary_and_hex_forms(mask):
    assert parse_mask(mask) == mask
    assert parse_mask(format(mask, "08b")) == mask
    assert parse_mask(hex(mask)) == mask


@given(st.integers(min_value=1, max_value=8))
@settings(max_examples=20, deadline=None)
def test_preprocessor_builds_a_dag_for_generated_prerequisite_chain(length):
    group = Group(
        "G_BB",
        "Generated required group",
        length,
        [f"C{i:07d}" for i in range(length)],
    )
    courses = [
        Course(
            f"C{i:07d}",
            f"Course {i}",
            1,
            [f"C{i - 1:07d}"] if i else [],
            [(1, 2025)],
            "Bắt buộc",
            group,
        )
        for i in range(length)
    ]

    bundle = prepare_academic_data(
        [group],
        courses,
        SolverConfig(min_credits_per_term=0, max_credits_per_term=8,
                     max_terms=length),
        num_terms=length,
    )

    assert bundle["Nc"] == length
    assert bundle["dag_edges"] == [(i, i + 1) for i in range(length - 1)]
    assert len(bundle["G"].nodes) == length
    assert len(bundle["G"].edges) == length - 1


def test_objective_builds_without_mutating_bundle():
    groups, courses, config = _sample_inputs()
    bundle = prepare_academic_data(groups, courses, config, num_terms=2)
    before = deepcopy(bundle)
    model = cp_model.CpModel()
    x = {(i, t): model.new_bool_var(f"x_{i}_{t}")
         for i in range(bundle["Nc"]) for t in range(bundle["Ns"])}
    y = {i: model.new_bool_var(f"y_{i}") for i in range(bundle["Nc"])}

    build_hierarchical_objective(model, x, y, bundle)

    _assert_bundle_equal(bundle, before)


def test_solver_returns_ordered_plan_and_preserves_inputs():
    groups, courses, config = _sample_inputs()
    before = deepcopy((groups, courses, config))

    output = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config,
        num_terms=2,
        constraint_mask="00011001",
        time_limit_seconds=5,
        num_workers=1,
    )

    assert output.status in {"OPTIMAL", "FEASIBLE"}
    scheduled = [
        (term.term, [course.course_id for course in term.courses])
        for term in output.schedule
    ]
    assert scheduled == [(1, ["A0000001"]), (2, ["A0000002"])]
    assert (groups, courses, config) == before


@pytest.fixture(scope="module")
def mvp_solution():
    groups, courses = load_raw_mvp_data()
    config = SolverConfig(
        min_credits_per_term=0,
        max_credits_per_term=24,
        max_terms=12,
    )
    output = solve_academic_plan(groups=groups, courses=courses, config=config, constraint_mask="11111111",
                                 time_limit_seconds=15, num_workers=1)
    return groups, courses, output


def test_mvp_curriculum_has_valid_group_membership():
    groups, courses = load_raw_mvp_data()
    course_ids = {course.id for course in courses}

    assert len(groups) == 8
    assert len(course_ids) == len(courses)
    assert all(group.credits_target > 0 for group in groups)
    assert all(set(group.courses) <= course_ids for group in groups)


def test_mvp_solution_covers_every_group_credit_target(mvp_solution):
    groups, courses, output = mvp_solution

    assert output.status in {"OPTIMAL", "FEASIBLE"}
    course_by_id = {course.id: course for course in courses}
    scheduled = [course for term in output.schedule for course in term.courses]
    scheduled_ids = [course.course_id for course in scheduled]
    scheduled_set = set(scheduled_ids)

    assert len(scheduled_ids) == len(scheduled_set)
    assert scheduled_set <= set(course_by_id)
    assert all(
        course.credits == course_by_id[course.course_id].credits
        for course in scheduled
    )
    assert sum(course.credits for course in scheduled) >= sum(
        group.credits_target for group in groups
    )

    credits_by_group = {
        group.id: sum(
            course_by_id[course_id].credits
            for course_id in set(group.courses) & scheduled_set
        )
        for group in groups
    }
    assert all(
        credits_by_group[group.id] >= group.credits_target
        for group in groups
    )


def test_mvp_solution_respects_prerequisites_and_offerings(mvp_solution):
    _, courses, output = mvp_solution
    course_by_id = {course.id: course for course in courses}
    term_by_course = {
        course.course_id: term.term
        for term in output.schedule
        for course in term.courses
    }

    for course_id, term in term_by_course.items():
        course = course_by_id[course_id]
        for prerequisite in course.prerequisites:
            if prerequisite in term_by_course:
                assert term_by_course[prerequisite] < term
        term_type = (term - 1) % 3 + 1
        assert term_type in course.terms


def test_mvp_solution_respects_term_credit_ceiling(mvp_solution):
    _, _, output = mvp_solution

    assert all(term.total_credits <= 24 for term in output.schedule)


def _solve_sample(groups, courses, config, mask=ConstraintBit.ALL_STRICT, **options):
    return solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config,
        num_terms=config.max_terms,
        constraint_mask=mask,
        time_limit_seconds=5,
        num_workers=1,
        **options,
    )


def test_credit_load_constraint_rejects_below_minimum():
    groups, courses, _ = _sample_inputs()
    config = SolverConfig(min_credits_per_term=6, max_credits_per_term=6,
                          max_terms=1)

    constrained = _solve_sample(groups, courses[:1], config,
                                mask=21)  # uniqueness + load + curriculum
    relaxed = _solve_sample(groups, courses[:1], config, mask=17)

    assert constrained.status == "INFEASIBLE"
    assert relaxed.status in {"OPTIMAL", "FEASIBLE"}


def test_passed_course_is_not_scheduled_again():
    groups, courses, _ = _sample_inputs()
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=6,
                          max_terms=2, completed_courses=["A0000001"])

    output = _solve_sample(groups, courses, config, mask=25)
    scheduled_ids = {
        course.course_id
        for term in output.schedule
        for course in term.courses
    }

    assert output.status in {"OPTIMAL", "FEASIBLE"}
    assert scheduled_ids == {"A0000002"}


def test_mutually_exclusive_group_cannot_satisfy_both_choices():
    group = Group("DC_KHXH_TC", "Elective alternatives", 4,
                  ["A0000001", "A0000002"])
    courses = [
        Course("A0000001", "Choice 1", 2, [], [(1, 2025)], "Tự chọn", group),
        Course("A0000002", "Choice 2", 2, [], [(1, 2025)], "Tự chọn", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=4,
                          max_terms=1)

    strict = _solve_sample(groups=[group], courses=courses, config=config)
    without_exclusion = _solve_sample(
        groups=[group],
        courses=courses,
        config=config,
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

    output = _solve_sample(
        [group],
        courses,
        config,
        milestones=[(2, 7)],
    )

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

    strict = _solve_sample([group], courses, config)
    without_continuity = _solve_sample(
        [group],
        courses,
        config,
        mask=ConstraintBit.ALL_STRICT & ~ConstraintBit.CONTIGUOUS_STUDY,
    )

    assert strict.status == "INFEASIBLE"
    assert without_continuity.status in {"OPTIMAL", "FEASIBLE"}
