"""MTD-03: ngân sách tín chỉ tương lai. PENDING_REVIEW (R2).

sum_{i: P=0} W[i] * x[i,t] <= C_base (C_base = tổng TC baseline P=0). Độc lập với trọng số sở thích.
Dùng W (tín chỉ thực học), không dùng tín chỉ công nhận.
"""
from typing import Any, Dict, List, Tuple

from ortools.sat.python import cp_model


def add_future_credit_budget_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
) -> List[str]:
    del y
    opts = data.get("replacement") or {}
    if opts.get("allow_extra_future_credits"):
        return []
    c_base = int(opts["c_base"])
    if c_base < 0:
        raise ValueError("c_base phải >= 0")
    num_courses, num_terms = data["Nc"], data["Ns"]
    passed, credit_values = data["P"], data["W"]
    future = [(i, t) for i in range(num_courses) if int(passed[i]) == 0 for t in range(num_terms)]
    model.add(sum(int(credit_values[i]) * x[i, t] for i, t in future) <= c_base)
    return [f"BUDGET: tổng TC tương lai <= {c_base}"]
