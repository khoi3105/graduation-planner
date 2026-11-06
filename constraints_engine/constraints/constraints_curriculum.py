#!/usr/bin/env python3
"""
RÀNG BUỘC 5 (BIT 4): KHUNG CTĐT & ĐIỀU KIỆN TỐT NGHIỆP (CURRICULUM REQUIREMENTS)
Theo Mục 6 trong MATHEMATICAL_FORMULATION.md:
  - Môn bắt buộc của nhóm:
      y_i >= M_{g, i}^{must}, forall i in V
  - Tín chỉ tự chọn của nhóm:
      sum_{i=0}^{N_c - 1} W_i * E_{g, i}^{opt} * y_i >= REQ_g
"""

from typing import Dict, Optional, Any
import numpy as np
from ortools.sat.python import cp_model


def add_curriculum_group_constraints(
    model: cp_model.CpModel,
    *args,
    **kwargs
):
    """
    Ràng buộc hoàn thành các nhóm học phần trong CTĐT.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, y, W, M_must, E_opt, REQ, ...).
    """
    # Trường hợp 1: (model, x, y, data)
    if len(args) >= 3 and isinstance(args[2], dict):
        y = args[1]
        data = args[2]
        W = data["W"]
        M_must = data["M_must"]
        E_opt = data["E_opt"]
        REQ = data["REQ"]
        Nc = data["Nc"]
        Ng = data["Ng"]
        target_group = data.get("target_group")
    # Trường hợp 2: (model, y, data)
    elif len(args) >= 2 and isinstance(args[1], dict):
        y = args[0]
        data = args[1]
        W = data["W"]
        M_must = data["M_must"]
        E_opt = data["E_opt"]
        REQ = data["REQ"]
        Nc = data["Nc"]
        Ng = data["Ng"]
        target_group = data.get("target_group")
    # Trường hợp 3: legacy positional: (model, y, W, M_must, E_opt, REQ, Nc, Ng, target_group)
    else:
        y = args[0]
        W = args[1]
        M_must = args[2]
        E_opt = args[3]
        REQ = args[4]
        Nc = args[5] if len(args) > 5 else len(W)
        Ng = args[6] if len(args) > 6 else len(REQ)
        target_group = args[7] if len(args) > 7 else kwargs.get("target_group")

    groups_to_check = [target_group] if target_group is not None else range(Ng)

    for g in groups_to_check:
        # 1. Môn bắt buộc của nhóm: y_i >= M_{g, i}^{must}
        for i in range(Nc):
            if M_must[g, i] == 1:
                model.Add(y[i] >= 1)

        # 2. Tín chỉ của từng nhóm phải đủ (>= REQ_g) thì mới tốt nghiệp được
        group_indices = [i for i in range(Nc) if (M_must[g, i] == 1 or E_opt[g, i] == 1)]
        if group_indices and REQ[g] > 0:
            total_group_credits = sum(int(W[i]) * y[i] for i in group_indices)
            model.Add(total_group_credits >= int(REQ[g]))
