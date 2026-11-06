"""Sanity and input-integrity checks for the constraints-engine pipeline."""

from copy import deepcopy
import json
from pathlib import Path
import sys

import numpy as np
from ortools.sat.python import cp_model

# Keep the test runnable from both the repository root and CI test runners.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from constraints_engine.objective import build_hierarchical_objective
from constraints_engine.preprocessor import prepare_academic_data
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


def test_wrapper_selects_only_enabled_rules_without_mutating_inputs():
    calls = []

    def rule_zero(model, x, y, data):
        calls.append("zero")

    def rule_one(model, x, y, data):
        calls.append("one")

    registry = ConstraintRegistry()
    registry.append(rule_zero, name="ZERO", bit=1)
    registry.append(rule_one, name="ONE", bit=2)
    data = {"value": ["unchanged"]}
    before = deepcopy(data)
    model = cp_model.CpModel()

    applied = apply_constraints_by_bitmask(
        model, {}, {}, data, mask=2, registry=registry
    )

    assert calls == ["one"]
    assert applied == ["BIT_1: ONE"]
    assert data == before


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
