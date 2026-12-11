"""Regression H10: dev_t không được bị chặn cứng ở 50 (gây INFEASIBLE giả khi tải kỳ lớn)."""
import numpy as np
from ortools.sat.python import cp_model

from constraints_engine.objective import build_hierarchical_objective


def _solve_single_heavy_term(credit_count: int):
    model = cp_model.CpModel()
    x = {(0, 0): model.new_bool_var("x00")}
    y = {0: model.new_bool_var("y0")}
    model.add(x[0, 0] == 1)  # môn nặng bắt buộc học ở kỳ duy nhất
    model.add(y[0] == x[0, 0])
    data = {
        "Nc": 1, "Ns": 1, "W": np.array([credit_count]),
        "O": np.ones((1, 1), dtype=int), "P": np.zeros(1, dtype=int),
        "d": np.array([1]),
    }
    build_hierarchical_objective(model, x, y, data, C_ideal=20)
    solver = cp_model.CpSolver()
    return solver.solve(model), solver


def test_dev_t_not_capped_at_50():
    # |83 - 20| = 63 > 50: trước khi sửa, bài toán này INFEASIBLE.
    status, _ = _solve_single_heavy_term(83)
    assert status == cp_model.OPTIMAL


def test_dev_t_value_is_exact_above_old_cap():
    status, solver = _solve_single_heavy_term(83)
    assert status == cp_model.OPTIMAL
    # M2 * dev = 100 * 63 phải có mặt trong mục tiêu (không bị cắt cụt ở 50).
    assert solver.objective_value >= 100 * 63
