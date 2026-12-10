#!/usr/bin/env python3
"""
RÀNG BUỘC 4 (BIT 3): TIÊN QUYẾT THEO THỜI GIAN & NỚI LỎNG (PREREQUISITE DAG & RELAXATION)
Theo Mục 4 trong MATHEMATICAL_FORMULATION.md và đề xuất cải tiến:
  - Với mỗi quan hệ tiên quyết (u -> v) in E_{prereq}:
      + Mặc định (Strict): u phải học và hoàn thành trước kỳ học v:
        x_{v, t} <= sum_{k=0}^{t-1} x_{u, k}
      + Nới lỏng cho phép học lại/học song hành khi trễ tiến độ (allow_prereq_retake):
        x_{v, t} <= sum_{k=0}^{t-1} x_{u, k} + slack_{u, v, t}
        (phạt vi phạm mềm qua soft_penalties để ưu tiên phương án chuẩn).
      + Nới lỏng tiên quyết cho các lộ trình tự chọn (relax_elective_prereqs):
        Bỏ qua hoặc giảm nhẹ trật tự khắt khe đối với các môn thuộc nhóm tự chọn.
"""

from typing import Dict, List, Tuple, Optional, Any, Set
import numpy as np
from ortools.sat.python import cp_model


def add_prerequisite_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data_or_p: Any = None,
    prereq_edges: Optional[List[Tuple[int, int]]] = None,
    coreq_edges: Optional[List[Tuple[int, int]]] = None,
    ns: Optional[int] = None,
    **kwargs
):
    """
    Ràng buộc trật tự tiên quyết DAG và song hành.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, y, P, prereq_edges, ...).
    """
    if data_or_p is None:
        data_or_p = kwargs.pop("data_or_P", None)
    if ns is None:
        ns = kwargs.pop("Ns", None)
    if data_or_p is None:
        raise TypeError("add_prerequisite_constraints() missing required argument: 'data_or_p'")

    data: Optional[Dict[str, Any]] = None
    failed: Any = None
    if isinstance(data_or_p, dict):
        settings = data_or_p
        data = settings
        passed = settings["P"]
        failed = settings.get("F")
        prereq_edges = settings.get("dag_edges") or []
        coreq_edges = settings.get("coreq_edges")
        num_terms = settings["Ns"]
    else:
        passed = data_or_p
        failed = kwargs.get("F")
        prereq_edges = prereq_edges or []
        if ns is None:
            num_terms = len(x) // len(passed) if len(passed) > 0 else 0
        else:
            num_terms = ns

    allow_prereq_retake = (
        data.get("allow_prereq_retake", False) if data is not None else kwargs.get("allow_prereq_retake", False)
    )
    relax_elective_prereqs = (
        data.get("relax_elective_prereqs", False) if data is not None else kwargs.get("relax_elective_prereqs", False)
    )
    prereq_penalty_weight = (
        data.get("prereq_penalty_weight", 1500) if data is not None else kwargs.get("prereq_penalty_weight", 1500)
    )

    elective_indices: Set[int] = set()
    if data is not None:
        if "elective_course_indices" in data:
            elective_indices = set(data["elective_course_indices"])
        elif "M_must" in data:
            required_matrix = data["M_must"]
            for i in range(data["Nc"]):
                if np.sum(required_matrix[:, i]) == 0:
                    elective_indices.add(i)

    def _prereq_satisfied_in_past(prereq_index: int) -> bool:
        return bool(passed[prereq_index] == 1 or (failed is not None and failed[prereq_index] == 1))

    # 1. Ràng buộc tiên quyết (u -> v): u phải xong TRƯỚC kỳ học môn v
    for u, v in prereq_edges:
        if _prereq_satisfied_in_past(u):
            continue  # Đã học (đỗ hoặc từng học/rớt) trong quá khứ -> mở khóa môn v

        # Nếu kích hoạt cờ relax_elective_prereqs và v là môn tự chọn -> nới lỏng quan hệ
        if relax_elective_prereqs and (v in elective_indices):
            continue

        # Điều kiện chọn: Nếu học v thì bắt buộc phải tích lũy u
        model.add(y[u] >= y[v])

        # Ràng buộc trật tự thời gian
        for t in range(num_terms):
            if allow_prereq_retake:
                # Nới lỏng mềm: cho phép đăng ký nếu có bù trừ slack và phạt vào hàm mục tiêu
                slack = model.new_bool_var(f"prereq_slack_{u}_{v}_{t}")
                model.add(x[v, t] <= sum(x[u, k] for k in range(t)) + slack)
                if data is not None and isinstance(data, dict):
                    data.setdefault("soft_penalties", []).append(slack * int(prereq_penalty_weight))
            else:
                # Trật tự chặt chuẩn: x_{v, t} <= sum_{k=0}^{t-1} x_{u, k}
                model.add(x[v, t] <= sum(x[u, k] for k in range(t)))

    # 2. Ràng buộc song hành (u song hành v): u có thể học cùng kỳ hoặc trước kỳ v
    if coreq_edges:
        for u, v in coreq_edges:
            if _prereq_satisfied_in_past(u):
                continue
            model.add(y[u] >= y[v])
            for t in range(num_terms):
                model.add(x[v, t] <= sum(x[u, k] for k in range(t + 1)))
