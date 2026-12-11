"""MTD-03: ranh giới tương lai + hạn chót tốt nghiệp. PENDING_REVIEW (R2).

- add_future_term_boundary_constraints: F = {i : P[i]==0}; cấm x[i,t] khi t < current_term (chỉ không-quá-khứ).
- add_finish_deadline_constraints: chỉ hạn trên; cấm x[i,t] với i thuộc F khi t+1 > T_base.
KHÔNG áp lên môn đã đỗ (P=1). T_base do caller tính từ baseline (replacement_models.baseline_metrics),
không lấy từ len(schedule) hay max_terms. T_base = 0 nghĩa là không còn môn tương lai (không đổi current_term).
"""
from typing import Any, Dict, List, Tuple

from ortools.sat.python import cp_model


def add_future_term_boundary_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
) -> List[str]:
    del y
    opts = data.get("replacement") or {}
    s = int(opts["current_term"])
    if s < 0:
        raise ValueError("current_term phải >= 0")
    num_courses, num_terms, passed = data["Nc"], data["Ns"], data["P"]
    count = 0
    for i in range(num_courses):
        if int(passed[i]) == 1:
            continue
        for t in range(min(s, num_terms)):
            model.add(x[i, t] == 0)
            count += 1
    return [f"FUTURE_BOUNDARY: môn tương lai chỉ từ kỳ {s} ({count} cấm)"]


def add_finish_deadline_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
) -> List[str]:
    del y
    opts = data.get("replacement") or {}
    t_base = int(opts["t_base"])
    if t_base < 0:
        raise ValueError("t_base phải >= 0")
    num_courses, num_terms, passed = data["Nc"], data["Ns"], data["P"]
    count = 0
    for i in range(num_courses):
        if int(passed[i]) == 1:
            continue
        for t in range(num_terms):
            if t + 1 > t_base:
                model.add(x[i, t] == 0)
                count += 1
    return [f"DEADLINE: môn tương lai chỉ trong các kỳ <= {t_base} ({count} cấm)"]
