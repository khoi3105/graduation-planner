"""Pipeline-stage integrity tests."""

import json
from copy import deepcopy

from ortools.sat.python import cp_model

from constraints_engine.objective import build_hierarchical_objective
from constraints_engine.preprocessor import prepare_academic_data
from constraints_engine.wrapper import ConstraintRegistry, apply_constraints_by_bitmask
from curriculum.convert_data import load_curriculum_and_offerings
from tests.constraint_engine.support import assert_bundle_equal, sample_inputs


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
    paths = {
        "curriculum": tmp_path / "curriculum.json",
        "offerings": tmp_path / "offerings.json",
        "dependencies": tmp_path / "dependencies.json",
    }
    for key, value in (("curriculum", curriculum), ("offerings", offerings),
                       ("dependencies", [])):
        paths[key].write_text(json.dumps(value), encoding="utf-8")
    before = {key: path.read_bytes() for key, path in paths.items()}

    groups, courses = load_curriculum_and_offerings(
        paths["curriculum"], paths["offerings"], paths["dependencies"]
    )

    assert len(groups) == 1
    assert [course.id for course in courses] == ["A0000001"]
    assert {key: path.read_bytes() for key, path in paths.items()} == before


def test_prepare_academic_data_preserves_inputs_and_builds_sane_bundle():
    groups, courses, config = sample_inputs()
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
        calls.append(("disabled", received_model is model,
                      received_x is x, received_y is y,
                      received_data is data))

    def enabled_rule(received_model, received_x, received_y, received_data):
        calls.append(("enabled", received_model is model,
                      received_x is x, received_y is y,
                      received_data is data))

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


def test_objective_builds_without_mutating_bundle():
    groups, courses, config = sample_inputs()
    bundle = prepare_academic_data(groups, courses, config, num_terms=2)
    before = deepcopy(bundle)
    model = cp_model.CpModel()
    x = {(i, t): model.new_bool_var(f"x_{i}_{t}")
         for i in range(bundle["Nc"]) for t in range(bundle["Ns"])}
    y = {i: model.new_bool_var(f"y_{i}") for i in range(bundle["Nc"])}

    build_hierarchical_objective(model, x, y, bundle)

    assert_bundle_equal(bundle, before)
