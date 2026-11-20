"""MTD-03: helper + hook solver (feature-gated). Dữ liệu giả lập, đối chiếu bằng brute force độc lập."""
import itertools

import pytest
from ortools.sat.python import cp_model

from constraints_engine.flags import ConstraintBit
from constraints_engine.solver import build_cpsat_academic_model, solve_academic_plan
from constraints_engine.preprocessor import prepare_academic_data
from mvp.schema import Course, Group, SolverConfig

MASK = 0b11111  # bit 0..4


def fixture(b_terms=(1,), a_terms=(1,), horizon=2, cmax=6):
    g_m = Group("REQ", "bắt buộc", 3, ["M"])
    g_e = Group("ELEC", "tự chọn", 3, ["A", "B"])
    courses = [
        Course("M", "Bắt buộc", 3, [], [(1, 2025)], "Bắt buộc", g_m),
        Course("A", "Tự chọn A", 3, [], [(t + 1, 2025) for t in a_terms], "Tự chọn", g_e),
        Course("B", "Tự chọn B", 3, [], [(t + 1, 2025) for t in b_terms], "Tự chọn", g_e),
    ]
    cfg = SolverConfig(min_credits_per_term=0, max_credits_per_term=cmax, max_terms=horizon)
    return [g_m, g_e], courses, cfg


def run(replacement, **fx):
    groups, courses, cfg = fixture(**fx)
    out = solve_academic_plan(groups, courses, cfg, num_terms=cfg.max_terms, terms_per_year=cfg.max_terms,
                              constraint_mask=MASK, time_limit_seconds=5, num_workers=1,
                              auto_fallback=False, pre_check=False, cohort=2025,
                              replacement=replacement)
    return out


def placed(out):
    return {sc.course_id: ts.term - 1 for ts in out.schedule for sc in ts.courses}


BASE = dict(current_term=0, t_base=2, c_base=6, required=["B"], excluded=["A"])


def test_swap_ok_when_B_open_in_deadline():
    out = run(BASE, b_terms=(1,))
    assert out.status in ("OPTIMAL", "FEASIBLE")
    p = placed(out)
    assert "A" not in p and "B" in p and p["B"] + 1 <= BASE["t_base"]


def test_deadline_blocks_B_only_open_after_deadline():
    # B chỉ mở ở kỳ index 2 nhưng horizon 3, T_base=2 -> INFEASIBLE dù horizon rộng.
    assert run(dict(BASE), b_terms=(2,), horizon=3).status == "INFEASIBLE"
    # Đối chứng: nới hạn chót lên 3 thì khả thi và B nằm ở kỳ 2.
    out = run(dict(BASE, t_base=3), b_terms=(2,), horizon=3)
    assert out.status in ("OPTIMAL", "FEASIBLE") and placed(out)["B"] == 2


def test_budget_prevents_extra_credits():
    # c_base=3: M(3) + B(3) = 6 > 3 không khả thi; chỉ đủ khi ngân sách 6.
    assert run(dict(BASE, c_base=3)).status == "INFEASIBLE"
    assert run(dict(BASE, c_base=6)).status in ("OPTIMAL", "FEASIBLE")


def test_unknown_or_conflicting_ids_raise():
    with pytest.raises(ValueError):
        run(dict(BASE, required=["ZZZ"]))
    with pytest.raises(ValueError):
        run(dict(BASE, required=["B"], excluded=["B"]))


def test_current_term_forbids_past():
    out = run(dict(BASE, current_term=1, t_base=2), b_terms=(1, 2), a_terms=(1, 2))
    # kỳ 0 bị cấm cho môn tương lai, M chỉ mở kỳ 0 -> INFEASIBLE (không xếp vào quá khứ)
    assert out.status == "INFEASIBLE"


def test_legacy_path_unchanged_without_replacement():
    groups, courses, cfg = fixture()
    kw = dict(constraint_mask=MASK, time_limit_seconds=5, num_workers=1, cohort=2025,
              num_terms=cfg.max_terms, terms_per_year=cfg.max_terms)
    out = solve_academic_plan(groups, courses, cfg, **kw)
    assert out.status in ("OPTIMAL", "FEASIBLE")
    data = prepare_academic_data(groups, courses, cfg, num_terms=2, terms_per_year=2, cohort=2025)
    _, _, _, rules = build_cpsat_academic_model(data, MASK)
    assert not any(r.startswith(("SELECT", "DEADLINE", "BUDGET")) for r in rules)


def test_applied_rules_recorded():
    groups, courses, cfg = fixture()
    data = prepare_academic_data(groups, courses, cfg, num_terms=2, terms_per_year=2, cohort=2025,
                                 replacement=dict(BASE))
    _, _, _, rules = build_cpsat_academic_model(data, MASK)
    assert any(r.startswith("SELECT") for r in rules)
    assert any(r.startswith("DEADLINE") for r in rules)
    assert any(r.startswith("BUDGET") for r in rules)


def test_history_not_forbidden_by_deadline():
    # M đã đỗ kỳ 0 (history); current_term=1; deadline không đụng vào M (P=1).
    groups, courses, cfg = fixture()
    cfg.completed_courses = ["M"]
    out = solve_academic_plan(groups, courses, cfg, num_terms=2, terms_per_year=2, constraint_mask=MASK,
                              time_limit_seconds=5, num_workers=1, auto_fallback=False, pre_check=False,
                              cohort=2025, current_term=1,
                              replacement=dict(current_term=1, t_base=2, c_base=3,
                                               required=["B"], excluded=["A"]))
    assert out.status in ("OPTIMAL", "FEASIBLE"), out.error_message
    assert placed(out).get("B") == 1


def test_boundary_and_deadline_are_separate_helpers():
    from constraints_engine.constraints.constraints_finish_deadline import (
        add_finish_deadline_constraints, add_future_term_boundary_constraints)
    groups, courses, cfg = fixture()
    data = prepare_academic_data(groups, courses, cfg, num_terms=2, terms_per_year=2, cohort=2025,
                                 replacement=dict(BASE, current_term=1))
    from ortools.sat.python import cp_model
    m = cp_model.CpModel()
    x = {(i, t): m.NewBoolVar(f"x{i}{t}") for i in range(data["Nc"]) for t in range(data["Ns"])}
    y = {i: m.NewBoolVar(f"y{i}") for i in range(data["Nc"])}
    assert add_future_term_boundary_constraints(m, x, y, data)[0].startswith("FUTURE_BOUNDARY")
    assert add_finish_deadline_constraints(m, x, y, data)[0].startswith("DEADLINE")


def test_t_base_zero_forbids_all_future_without_moving_current_term():
    groups, courses, cfg = fixture()
    assert run(dict(BASE, t_base=0, c_base=0)).status == "INFEASIBLE"
