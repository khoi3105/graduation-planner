"""Tests for 1-to-1 course code aliases (course_aliases.json & planner/aliases.py)."""
from __future__ import annotations

import json
import pytest

from curriculum.convert_data import load_curriculum_and_offerings
from planner import service
from planner.aliases import (
    ALIASES_FILE,
    AliasGroup,
    build_alias_map,
    clear_alias_cache,
    load_alias_groups,
    parse_alias_groups,
)
from planner.request import PlanRequest
from planner.sources import OFFERINGS_FILE, cohort_offerings_data, resolve_curriculum_path


def test_real_course_aliases_file_is_valid_and_unambiguous():
    groups = load_alias_groups(ALIASES_FILE)
    assert groups
    ctdt_path, _ = resolve_curriculum_path("cntt")
    ctdt_data = json.loads(ctdt_path.read_text(encoding="utf-8"))
    ctdt_ids = {
        hp["ma_hoc_phan"]
        for n in ctdt_data["nhom_hoc_phan"]
        for hp in n["danh_sach_hoc_phan"]
    }
    alias_map = build_alias_map(ctdt_ids, path=ALIASES_FILE)
    assert alias_map.canonicalize_id("MTH00050") == "MTH00058"
    assert alias_map.display_id("MTH00058", 2025) == "MTH00058"
    assert alias_map.display_id("MTH00058", 2026) == "MTH00050"
    assert alias_map.display_id("MTH00058", 2027) == "MTH00050"
    assert alias_map.aliases_for("MTH00058") == ["MTH00050", "MTH00058"]


def test_union_find_merges_transitive_alias_chain():
    groups = parse_alias_groups([
        {"courses": ["NEW01", "MID01"], "display_from_cohort": {"2026": "NEW01"}},
        {"courses": ["MID01", "OLD01"], "note": "Rename chain"},
    ])
    assert len(groups) == 1
    alias_map = build_alias_map({"OLD01"}, groups=groups)
    assert alias_map.canonicalize_id("NEW01") == "OLD01"
    assert alias_map.canonicalize_id("MID01") == "OLD01"
    assert alias_map.canonicalize_term_map({"NEW01": 4, "OLD01": 2}) == {"OLD01": 4}
    assert alias_map.display_id("OLD01", 2026) == "NEW01"
    assert alias_map.display_id("OLD01", 2025) == "OLD01"


def test_alias_map_rejects_ambiguous_group_hitting_two_catalogue_courses():
    group = AliasGroup(courses=("MTH00058", "CTT005", "CSC00008"))
    with pytest.raises(ValueError, match="nhiều hơn 1 mã"):
        build_alias_map({"MTH00058", "CSC00008"}, groups=[group])


def test_parse_alias_groups_rejects_conflicting_display_from_cohort():
    with pytest.raises(ValueError, match="Xung đột display_from_cohort"):
        parse_alias_groups([
            {"courses": ["A", "B"], "display_from_cohort": {"2026": "A"}},
            {"courses": ["B", "C"], "display_from_cohort": {"2026": "C"}},
        ])


def test_offerings_and_dependencies_canonicalize_alias_codes(tmp_path):
    ctdt = {
        "nhom_hoc_phan": [
            {
                "ma_nhom": "DC_TOAN_BB",
                "ten_nhom": "Toán bắt buộc",
                "so_tin_chi_yeu_cau": 8,
                "danh_sach_hoc_phan": [
                    {"ma_hoc_phan": "CSC10012", "ten_hoc_phan": "Cơ sở lập trình", "so_tin_chi": 4},
                    {"ma_hoc_phan": "MTH00058", "ten_hoc_phan": "Toán học tổ hợp", "so_tin_chi": 4},
                ],
            }
        ]
    }
    offerings = [
        {"cohort": 2025, "term": 1, "course_id": "CSC10012", "course_type": "BB"},
        {"cohort": 2026, "term": 2, "course_id": "MTH00050", "course_type": "BB"},
    ]
    deps = [{"source": "CSC10012", "target": "MTH00050"}]

    ctdt_path = tmp_path / "ctdt.json"
    mo_hp_path = tmp_path / "mo_hp.json"
    deps_path = tmp_path / "deps.json"
    ctdt_path.write_text(json.dumps(ctdt), encoding="utf-8")
    mo_hp_path.write_text(json.dumps(offerings), encoding="utf-8")
    deps_path.write_text(json.dumps(deps), encoding="utf-8")

    alias_map = build_alias_map({"CSC10012", "MTH00058"}, path=ALIASES_FILE)
    filtered_rows = cohort_offerings_data(mo_hp_path, 2026, alias_map=alias_map)
    assert any(r["course_id"] == "MTH00058" and r["cohort"] == 2026 for r in filtered_rows)

    _, courses = load_curriculum_and_offerings(
        ctdt_path=ctdt_path,
        mo_hp_path=mo_hp_path,
        dependencies_path=deps_path,
        offering_rows=filtered_rows,
        alias_map=alias_map,
    )
    by_id = {c.id: c for c in courses}
    assert by_id["MTH00058"].terms_offered == [(2, 2026)]
    assert by_id["MTH00058"].prerequisites == ["CSC10012"]


def test_solve_plan_canonicalizes_completed_and_failed_and_sets_display_id():
    service.clear_caches()
    clear_alias_cache()

    req_passed = PlanRequest(
        case="imported",
        major="ktpm",
        cohort=2026,
        program="clc",
        completed=(("CSC00004", 1), ("CSC10012", 1), ("MTH00050", 2)),
        auto_fallback=False,
    )
    plan_passed = service.solve_plan(req_passed)
    assert plan_passed["status"] in ("OPTIMAL", "FEASIBLE")
    assert plan_passed["completed_count"] == 3

    node_passed = next(c for c in plan_passed["courses"] if c["id"] == "MTH00058")
    assert node_passed["display_id"] == "MTH00050"
    assert node_passed["passed"] is True
    assert node_passed["term"] == 2
    assert node_passed["aliases"] == ["MTH00050", "MTH00058"]
    assert {"code": "legacy_course_code", "old_id": "MTH00058", "new_id": "MTH00050"} in node_passed["reasons"]

    # Cohort 2025 keeps official ID MTH00058 and does not emit legacy_course_code reason.
    req_k25 = PlanRequest(
        case="imported",
        major="ktpm",
        cohort=2025,
        program="clc",
        completed=(("CSC00004", 1), ("CSC10012", 1), ("MTH00050", 2)),
        auto_fallback=False,
    )
    plan_k25 = service.solve_plan(req_k25)
    node_k25 = next(c for c in plan_k25["courses"] if c["id"] == "MTH00058")
    assert node_k25["display_id"] == "MTH00058"
    assert all(r["code"] != "legacy_course_code" for r in node_k25["reasons"])

    # Failed alias MTH00050 is canonicalized to MTH00058 and scheduled for retake.
    req_failed = PlanRequest(
        case="imported",
        major="ktpm",
        cohort=2026,
        program="clc",
        completed=(("CSC00004", 1), ("CSC10012", 1)),
        failed=(("MTH00050", 2),),
        auto_fallback=False,
    )
    plan_failed = service.solve_plan(req_failed)
    assert plan_failed["status"] in ("OPTIMAL", "FEASIBLE")
    assert plan_failed["failed_count"] == 1
    node_failed = next(c for c in plan_failed["courses"] if c["id"] == "MTH00058")
    assert node_failed["display_id"] == "MTH00050"
    assert node_failed["failed"] is True
    assert node_failed["failed_term"] == 2
    assert node_failed["term"] is not None and node_failed["term"] > 2
    assert {"code": "legacy_course_code", "old_id": "MTH00058", "new_id": "MTH00050"} in node_failed["reasons"]
    retake_entries = [
        c for t in plan_failed["timeline"] if t["term"] == node_failed["term"] for c in t["courses"] if c["id"] == "MTH00058"
    ]
    assert retake_entries and retake_entries[0]["display_id"] == "MTH00050"
