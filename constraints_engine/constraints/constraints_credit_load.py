#!/usr/bin/env python3
"""
RÀNG BUỘC 3 (BIT 2): GIỚI HẠN TẢI LƯỢNG HỌC KỲ (SEMESTER WORKLOAD BOUNDED INNER PRODUCT)
Theo Mục 5 trong MATHEMATICAL_FORMULATION.md:
  C_{min}^{sem} <= sum_{i=0}^{N_c - 1} W_i * x_{i, t} <= C_{max}^{sem}, forall t in {0, ..., N_s - 1}
"""

from typing import Dict, Tuple, Any, Optional
import numpy as np
from ortools.sat.python import cp_model


def add_credit_load_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    *args,
    **kwargs
) -> Dict[int, cp_model.IntVar]:
    """
    Ràng buộc sàn và trần tín chỉ cho từng học kỳ.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, W, Nc, Ns, C_min, C_max, ...).
    Trả về dict is_active[t] và tự động lưu vào data["is_active"].
    """
    data = None
    if len(args) >= 2 and isinstance(args[1], dict):
        # (model, x, y, data)
        data = args[1]
    elif len(args) >= 1 and isinstance(args[0], dict):
        # (model, x, data)
        data = args[0]
    elif "data" in kwargs:
        data = kwargs["data"]

    if data is not None:
        W = data["W"]
        Nc = data["Nc"]
        Ns = data["Ns"]
        cfg = data.get("config")
        C_min = data.get("C_min", getattr(cfg, "min_credits_per_term", 10))
        current_term = data.get("current_term", 0) if data is not None else 0
        C_max = data.get("C_max", getattr(cfg, "max_credits_per_term", 20))
        term_credit_limits = data.get("term_credit_limits")
        allow_zero_load_after_grad = data.get("allow_zero_load_after_grad", True)
        P = data.get("P")
        senior_threshold = data.get("senior_credit_threshold", 100)
        senior_min_credits = data.get("senior_min_credits", 1)
    else:
        # Legacy positional: (model, x, W, Nc, Ns, C_min, C_max, ...)
        current_term = 0
        W = args[0]
        Nc = args[1]
        Ns = args[2]
        C_min = args[3] if len(args) > 3 else kwargs.get("C_min", 14)
        C_max = args[4] if len(args) > 4 else kwargs.get("C_max", 20)
        term_credit_limits = args[5] if len(args) > 5 else kwargs.get("term_credit_limits")
        allow_zero_load_after_grad = args[6] if len(args) > 6 else kwargs.get("allow_zero_load_after_grad", True)
        P = kwargs.get("P")
        senior_threshold = kwargs.get("senior_credit_threshold", 100)
        senior_min_credits = kwargs.get("senior_min_credits", 1)

    passed_credits = sum(int(W[i]) for i in range(Nc) if P is not None and P[i] == 1)
    is_active = {}
    is_senior = {}
    if data is not None and isinstance(data, dict):
        data["is_active"] = is_active
        data["is_senior"] = is_senior
    for t in range(Ns):
        is_active[t] = model.NewBoolVar(f"is_active_{t}")
        is_senior[t] = model.NewBoolVar(f"is_senior_{t}")
        sem_load = sum(int(W[i]) * x[i, t] for i in range(Nc))

        # Đối với học kỳ quá khứ (t < current_term): đã diễn ra trong thực tế, không ép trần/sàn
        if t < current_term:
            model.Add(sem_load >= 1).OnlyEnforceIf(is_active[t])
            model.Add(sem_load == 0).OnlyEnforceIf(is_active[t].Not())
            continue

        if term_credit_limits and t in term_credit_limits:
            min_c, max_c = term_credit_limits[t]
        else:
            min_c, max_c = C_min, C_max

        # Trần tín chỉ cho học kỳ tương lai
        model.Add(sem_load <= int(max_c))

        active_min = max(1, int(min_c))
        enable_senior = (senior_threshold is not None) and (int(min_c) > int(senior_min_credits))

        if enable_senior:
            # Ràng buộc ngưỡng tích lũy >= 100 TC được phép đăng ký dưới 6 TC/kỳ:
            earned_before_t = passed_credits + sum(int(W[i]) * x[i, k] for i in range(Nc) for k in range(t))
            model.Add(earned_before_t >= int(senior_threshold)).OnlyEnforceIf(is_senior[t])
            model.Add(earned_before_t <= int(senior_threshold) - 1).OnlyEnforceIf(is_senior[t].Not())

        if allow_zero_load_after_grad:
            if enable_senior:
                # Kỳ active chưa đủ 100 TC: sem_load >= active_min (ví dụ >= 10 TC)
                model.Add(sem_load >= active_min).OnlyEnforceIf([is_active[t], is_senior[t].Not()])
                # Kỳ active đã tích lũy >= 100 TC: cho phép đăng ký dưới 6 TC (tối thiểu >= senior_min_credits)
                model.Add(sem_load >= int(senior_min_credits)).OnlyEnforceIf([is_active[t], is_senior[t]])
            else:
                model.Add(sem_load >= active_min).OnlyEnforceIf(is_active[t])
            # Kỳ inactive: sem_load == 0
            model.Add(sem_load == 0).OnlyEnforceIf(is_active[t].Not())
        else:
            if enable_senior:
                model.Add(sem_load >= active_min).OnlyEnforceIf(is_senior[t].Not())
                model.Add(sem_load >= int(senior_min_credits)).OnlyEnforceIf(is_senior[t])
            else:
                model.Add(sem_load >= active_min)
            model.Add(is_active[t] == 1)

    if data is not None and isinstance(data, dict):
        data["is_active"] = is_active
        data["is_senior"] = is_senior

    return is_active
