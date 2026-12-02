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
    data_or_P: Any,
    prereq_edges: Optional[List[Tuple[int, int]]] = None,
    coreq_edges: Optional[List[Tuple[int, int]]] = None,
    Ns: Optional[int] = None,
    **kwargs
):
    """
    Ràng buộc trật tự tiên quyết DAG và song hành.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, y, P, prereq_edges, ...).
    """
    data = None
    if isinstance(data_or_P, dict):
        data = data_or_P
        P = data["P"]
        F = data.get("F")
        prereq_edges = data.get("dag_edges", [])
        coreq_edges = data.get("coreq_edges")
        Ns = data["Ns"]
    else:
        P = data_or_P
        F = kwargs.get("F")
        prereq_edges = prereq_edges or []
        if Ns is None:
            Ns = len(x) // len(P) if len(P) > 0 else 0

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
            M_must = data["M_must"]
            for i in range(data["Nc"]):
                if np.sum(M_must[:, i]) == 0:
                    elective_indices.add(i)

    def _prereq_satisfied_in_past(u: int) -> bool:
        return bool(P[u] == 1 or (F is not None and F[u] == 1))

    # 1. Ràng buộc tiên quyết (u -> v): u phải xong TRƯỚC kỳ học môn v
    for u, v in prereq_edges:
        if _prereq_satisfied_in_past(u):
            continue  # Đã học (đỗ hoặc từng học/rớt) trong quá khứ -> mở khóa môn v

        # Nếu kích hoạt cờ relax_elective_prereqs và v là môn tự chọn -> nới lỏng quan hệ
        if relax_elective_prereqs and (v in elective_indices):
            continue

        # Điều kiện chọn: Nếu học v thì bắt buộc phải tích lũy u
        model.Add(y[u] >= y[v])

        # Ràng buộc trật tự thời gian
        for t in range(Ns):
            if allow_prereq_retake:
                # Nới lỏng mềm: cho phép đăng ký nếu có bù trừ slack và phạt vào hàm mục tiêu
                slack = model.NewBoolVar(f"prereq_slack_{u}_{v}_{t}")
                model.Add(x[v, t] <= sum(x[u, k] for k in range(t)) + slack)
                if data is not None and isinstance(data, dict):
                    data.setdefault("soft_penalties", []).append(slack * int(prereq_penalty_weight))
            else:
                # Trật tự chặt chuẩn: x_{v, t} <= sum_{k=0}^{t-1} x_{u, k}
                model.Add(x[v, t] <= sum(x[u, k] for k in range(t)))

    # 2. Ràng buộc song hành (u song hành v): u có thể học cùng kỳ hoặc trước kỳ v
    if coreq_edges:
        for u, v in coreq_edges:
            if _prereq_satisfied_in_past(u):
                continue
            model.Add(y[u] >= y[v])
            for t in range(Ns):
                model.Add(x[v, t] <= sum(x[u, k] for k in range(t + 1)))
