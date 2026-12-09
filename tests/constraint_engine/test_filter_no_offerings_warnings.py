"""Regression tests for warnings when filter_no_offerings=True forces M_must (TASK-03)."""

import json

from constraints_engine.preprocessor import prepare_academic_data
from curriculum.convert_data import load_curriculum_and_offerings
from curriculum.schema import SolverConfig


def _write_synthetic_curriculum(tmp_path):
    ctdt = {
        "nhom_hoc_phan": [
            {
                "ma_nhom": "G_ALL_DROPPED",
                "ten_nhom": "All dropped group",
                "so_tin_chi_yeu_cau": 4,
                "danh_sach_hoc_phan": [
                    {"ma_hoc_phan": "DROP1", "ten_hoc_phan": "Drop 1", "so_tin_chi": 4},
                    {"ma_hoc_phan": "DROP2", "ten_hoc_phan": "Drop 2", "so_tin_chi": 4},
                ],
            },
            {
                "ma_nhom": "G_SHRUNK",
                "ten_nhom": "Shrunk to mandatory",
                "so_tin_chi_yeu_cau": 4,
                "danh_sach_hoc_phan": [
                    {"ma_hoc_phan": "KEEP1", "ten_hoc_phan": "Keep 1", "so_tin_chi": 4},
                    {"ma_hoc_phan": "MISS1", "ten_hoc_phan": "Miss 1", "so_tin_chi": 4},
                ],
            },
            {
                "ma_nhom": "G_NATURAL_SMALL",
                "ten_nhom": "Naturally mandatory small group",
                "so_tin_chi_yeu_cau": 4,
                "danh_sach_hoc_phan": [
                    {"ma_hoc_phan": "NAT1", "ten_hoc_phan": "Nat 1", "so_tin_chi": 4},
                ],
            },
        ]
    }
    offerings = [
        {"course_id": "KEEP1", "term": 1, "cohort": 2025, "course_type": "TC"},
        {"course_id": "NAT1", "term": 1, "cohort": 2025, "course_type": "TC"},
    ]
    ctdt_path = tmp_path / "ctdt.json"
    mo_hp_path = tmp_path / "mo_hp.json"
    deps_path = tmp_path / "deps.json"
    ctdt_path.write_text(json.dumps(ctdt), encoding="utf-8")
    mo_hp_path.write_text(json.dumps(offerings), encoding="utf-8")
    deps_path.write_text("[]", encoding="utf-8")
    return ctdt_path, mo_hp_path, deps_path


def test_filter_no_offerings_records_dropped_courses_and_emits_warning(tmp_path):
    ctdt_path, mo_hp_path, deps_path = _write_synthetic_curriculum(tmp_path)
    groups, courses = load_curriculum_and_offerings(
        ctdt_path=ctdt_path,
        mo_hp_path=mo_hp_path,
        dependencies_path=deps_path,
        filter_no_offerings=True,
    )
    cfg = SolverConfig(min_credits_per_term=0, max_credits_per_term=20, max_terms=4)
    bundle = prepare_academic_data(groups=groups, courses=courses, config=cfg, num_terms=4)

    dropped = bundle["dropped_due_to_no_offering"]
    assert dropped["G_ALL_DROPPED"] == ["DROP1", "DROP2"]
    assert dropped["G_SHRUNK"] == ["MISS1"]
    assert "G_NATURAL_SMALL" not in dropped

    warnings = bundle["warnings"]
    assert any("G_ALL_DROPPED" in w and "DROP1" in w for w in warnings)
    assert any("G_SHRUNK" in w and "MISS1" in w for w in warnings)
    # Negative check: naturally small group with 0 dropped courses must NOT over-warn
    assert not any("G_NATURAL_SMALL" in w for w in warnings)


def test_filter_no_offerings_false_emits_no_dropped_warnings(tmp_path):
    ctdt_path, mo_hp_path, deps_path = _write_synthetic_curriculum(tmp_path)
    groups, courses = load_curriculum_and_offerings(
        ctdt_path=ctdt_path,
        mo_hp_path=mo_hp_path,
        dependencies_path=deps_path,
        filter_no_offerings=False,
    )
    cfg = SolverConfig(min_credits_per_term=0, max_credits_per_term=20, max_terms=4)
    bundle = prepare_academic_data(groups=groups, courses=courses, config=cfg, num_terms=4)

    assert bundle["dropped_due_to_no_offering"] == {}
    assert bundle["warnings"] == []
