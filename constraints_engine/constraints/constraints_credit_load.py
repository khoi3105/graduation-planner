#!/usr/bin/env python3
"""
RÀNG BUỘC 3 (BIT 2): GIỚI HẠN TẢI LƯỢNG HỌC KỲ (SEMESTER WORKLOAD BOUNDED INNER PRODUCT)
Theo Mục 5 trong MATHEMATICAL_FORMULATION.md và đề xuất cải tiến:
  - Giữ nguyên trần tín chỉ cứng (Hard maximum):
      sum_{i=0}^{N_c - 1} W_i * x_{i, t} <= C_{max}^{sem}
  - Hỗ trợ sàn tín chỉ mềm (Soft minimum load objective):
      sum_{i=0}^{N_c - 1} W_i * x_{i, t} + underload_t >= C_{min}^{sem}
      với underload_t được phạt trong hàm mục tiêu khi học kỳ bị thiếu tải.
  - Sử dụng helper constraints_senior_exemption để cấp phát biến lười (Lazy Variable Creation).
"""

from typing import Any, Dict, Optional, Tuple

from ortools.sat.python import cp_model

from .constraints_senior_exemption import get_senior_exemption_variables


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
    data: Optional[Dict[str, Any]] = None
    weights: Any
    num_courses: int
    num_terms: int
    if len(args) >= 2 and isinstance(args[1], dict):
        # (model, x, y, data)
        data = args[1]
    elif len(args) >= 1 and isinstance(args[0], dict):
        # (model, x, data)
        data = args[0]
    elif "data" in kwargs:
        data = kwargs["data"]

    if data is not None:
        weights = data["W"]
        num_courses = data["Nc"]
        num_terms = data["Ns"]
        cfg = data.get("config")
        min_credits = data.get("C_min", getattr(cfg, "min_credits_per_term", 10))
        current_term = data.get("current_term", 0)
        max_credits = data.get("C_max", getattr(cfg, "max_credits_per_term", 20))
        term_credit_limits = data.get("term_credit_limits")
        allow_zero_load_after_grad = data.get("allow_zero_load_after_grad", True)
        senior_min_credits = data.get("senior_min_credits", 1)
        soft_min_load = data.get("soft_min_load", False) or data.get("soft_credit_load", False)
        underload_penalty = data.get("soft_underload_penalty", 500)
    else:
        # Legacy positional: (model, x, W, Nc, Ns, C_min, C_max, ...)
        current_term = 0
        weights = args[0]
        num_courses = args[1]
        num_terms = args[2]
        min_credits = args[3] if len(args) > 3 else kwargs.get("C_min", 14)
        max_credits = args[4] if len(args) > 4 else kwargs.get("C_max", 20)
        term_credit_limits = args[5] if len(args) > 5 else kwargs.get("term_credit_limits")
        allow_zero_load_after_grad = args[6] if len(args) > 6 else kwargs.get("allow_zero_load_after_grad", True)
        senior_min_credits = kwargs.get("senior_min_credits", 1)
        soft_min_load = kwargs.get("soft_min_load", False) or kwargs.get("soft_credit_load", False)
        underload_penalty = kwargs.get("soft_underload_penalty", 500)

    # Khởi tạo lười các biến senior thông qua shared helper nếu có data
    is_senior: Dict[int, cp_model.IntVar] = {}
    if data is not None and isinstance(data, dict):
        is_senior = get_senior_exemption_variables(model, x, data)

    is_active: Dict[int, cp_model.IntVar] = {}
    if data is not None and isinstance(data, dict):
        data["is_active"] = is_active

    for t in range(num_terms):
        is_active[t] = model.new_bool_var(f"is_active_{t}")
        sem_load = sum(int(weights[i]) * x[i, t] for i in range(num_courses))

        # Đối với học kỳ quá khứ (t < current_term): đã diễn ra trong thực tế, không ép trần/sàn
        if t < current_term:
            model.add(sem_load >= 1).only_enforce_if(is_active[t])
            model.add(sem_load == 0).only_enforce_if(is_active[t].Not())
            continue

        if term_credit_limits and t in term_credit_limits:
            min_c, max_c = term_credit_limits[t]
        else:
            min_c, max_c = min_credits, max_credits

        # 1. Trần tín chỉ cứng cho học kỳ tương lai (Hard Maximum)
        model.add(sem_load <= int(max_c))

        active_min = max(1, int(min_c))
        has_senior_for_t = (t in is_senior)

        # 2. Xử lý sàn tín chỉ (Soft hoặc Hard)
        if soft_min_load:
            # Sàn mềm: tạo biến underload và phạt trong hàm mục tiêu
            underload_t = model.new_int_var(0, int(active_min), f"underload_{t}")
            if has_senior_for_t:
                model.add(sem_load + underload_t >= active_min).only_enforce_if([is_active[t], is_senior[t].Not()])
                model.add(sem_load >= int(senior_min_credits)).only_enforce_if([is_active[t], is_senior[t]])
            else:
                model.add(sem_load + underload_t >= active_min).only_enforce_if(is_active[t])
            
            if data is not None and isinstance(data, dict):
                data.setdefault("soft_penalties", []).append(underload_t * int(underload_penalty))

            if allow_zero_load_after_grad:
                model.add(sem_load == 0).only_enforce_if(is_active[t].Not())
            else:
                model.add(is_active[t] == 1)
        else:
            # Sàn cứng chuẩn (Hard minimum load)
            if allow_zero_load_after_grad:
                if has_senior_for_t:
                    # Kỳ active chưa đủ 100 TC: sem_load >= active_min
                    model.add(sem_load >= active_min).only_enforce_if([is_active[t], is_senior[t].Not()])
                    # Kỳ active đã tích lũy >= 100 TC: tối thiểu >= senior_min_credits
                    model.add(sem_load >= int(senior_min_credits)).only_enforce_if([is_active[t], is_senior[t]])
                else:
                    model.add(sem_load >= active_min).only_enforce_if(is_active[t])
                # Kỳ inactive: sem_load == 0
                model.add(sem_load == 0).only_enforce_if(is_active[t].Not())
            else:
                if has_senior_for_t:
                    model.add(sem_load >= active_min).only_enforce_if(is_senior[t].Not())
                    model.add(sem_load >= int(senior_min_credits)).only_enforce_if(is_senior[t])
                else:
                    model.add(sem_load >= active_min)
                model.add(is_active[t] == 1)

    return is_active
