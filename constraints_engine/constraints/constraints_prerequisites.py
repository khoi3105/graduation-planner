#!/usr/bin/env python3
"""
RÀNG BUỘC 4 (BIT 3): TIÊN QUYẾT THEO THỜI GIAN (CAUSAL TEMPORAL CONSTRAINTS)
Theo Mục 4 trong MATHEMATICAL_FORMULATION.md:
  Với mỗi (u, v) in E_{prereq}:
    - Nếu P_u = 0:
        y_v <= y_u (hoặc y_u >= y_v)
        x_{v, t} <= sum_{k=0}^{t-1} x_{u, k}, forall t in {0, ..., N_s - 1}
        (Tại t = 0: x_{v, 0} = 0)
    - Nếu P_u = 1: Đã hoàn thành quá khứ -> Tự động thỏa mãn.
"""

from typing import Dict, List, Tuple, Optional, Any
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
    if isinstance(data_or_P, dict):
        data = data_or_P
        P = data["P"]
        prereq_edges = data.get("dag_edges", [])
        coreq_edges = data.get("coreq_edges")
        Ns = data["Ns"]
    else:
        P = data_or_P
        prereq_edges = prereq_edges or []
        if Ns is None:
            Ns = len(x) // len(P) if len(P) > 0 else 0

    # 1. Ràng buộc tiên quyết (u -> v): u phải xong TRƯỚC kỳ học môn v
    for u, v in prereq_edges:
        if P[u] == 1:
            continue  # Đã hoàn thành trong quá khứ

        # Điều kiện chọn: Nếu học v thì bắt buộc phải học u
        model.Add(y[u] >= y[v])

        # Ràng buộc thời gian: x_{v, t} <= sum_{k=0}^{t-1} x_{u, k}
        for t in range(Ns):
            model.Add(x[v, t] <= sum(x[u, k] for k in range(t)))

    # 2. Ràng buộc song hành (u song hành v): u có thể học cùng kỳ hoặc trước kỳ v
    if coreq_edges:
        for u, v in coreq_edges:
            if P[u] == 1:
                continue
            model.Add(y[u] >= y[v])
            for t in range(Ns):
                model.Add(x[v, t] <= sum(x[u, k] for k in range(t + 1)))
