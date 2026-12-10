#!/usr/bin/env python3
"""
MÔ-ĐUN TRỢ GIÚP: DIỆN MIỄN GIẢM SINH VIÊN NĂM CUỐI (SENIOR EXEMPTION HELPER)
File: ComputationalThinking_Group3/constraints_engine/constraints/constraints_senior_exemption.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Chức năng:
  - Cung cấp hàm trợ giúp tạo biến điều kiện diện miễn giảm cho sinh viên năm cuối (>= 100 TC).
  - Áp dụng cơ chế khởi tạo biến lười (Lazy Variable Creation):
    Chỉ khởi tạo biến phụ trợ `is_senior[t]` khi cờ senior thực sự được bật,
    giúp giảm kích thước mô hình CP-SAT và tái sử dụng nhất quán giữa các mô-đun.
"""

from typing import Dict, Tuple, Any, Optional
from ortools.sat.python import cp_model


def get_senior_exemption_variables(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    data: Dict[str, Any],
) -> Dict[int, cp_model.IntVar]:
    """
    Tạo hoặc truy xuất từ điển is_senior[t] theo cơ chế khởi tạo lười (Lazy Variable Creation).
    
    Quy tắc:
      1. Nếu is_senior đã tồn tại và đã được khởi tạo trong data, trả về ngay.
      2. Nếu enable_senior_exemption bị tắt hoặc không thỏa mãn điều kiện senior, trả về dict rỗng (không cấp phát biến).
      3. Chỉ khi thỏa mãn điều kiện, cấp phát biến BoolVar `is_senior_{t}` và liên kết với tổng tín chỉ tích lũy.
    """
    if "is_senior" in data and isinstance(data["is_senior"], dict) and len(data["is_senior"]) > 0:
        return data["is_senior"]

    cfg = data.get("config")
    min_credits = data.get("C_min", getattr(cfg, "min_credits_per_term", 10))
    senior_threshold = data.get("senior_credit_threshold", 100)
    senior_min_credits = data.get("senior_min_credits", 1)
    enable_senior_flag = data.get("enable_senior_exemption", True)

    is_senior: Dict[int, cp_model.IntVar] = {}
    if senior_threshold is None:
        data["is_senior"] = is_senior
        return is_senior

    threshold = int(senior_threshold)
    enable_senior = enable_senior_flag and int(min_credits) > int(senior_min_credits)
    if not enable_senior:
        data["is_senior"] = is_senior
        return is_senior

    num_courses = data["Nc"]
    num_terms = data["Ns"]
    credit_values = data["W"]
    passed = data.get("P")
    completed_term_map = data.get("completed_term_map", {})

    # Tín chỉ các môn đã hoàn thành nhưng KHÔNG được ghim vào kỳ cụ thể nào trong biến x.
    # Với các môn đã có trong completed_term_map, x[i, t_past] == 1 nên sum_{k<t} W[i]*x[i,k]
    # sẽ tự động tính đúng khi t > t_past (tránh cộng trùng 2 lần).
    passed_without_term = sum(
        int(credit_values[i]) for i in range(num_courses)
        if passed is not None and passed[i] == 1 and (i not in completed_term_map or not (0 <= completed_term_map[i] < num_terms))
    )

    for t in range(num_terms):
        is_senior[t] = model.new_bool_var(f"is_senior_{t}")
        earned_before_t = passed_without_term + sum(int(credit_values[i]) * x[i, k] for i in range(num_courses) for k in range(t))
        model.add(earned_before_t >= threshold).only_enforce_if(is_senior[t])
        model.add(earned_before_t <= threshold - 1).only_enforce_if(is_senior[t].Not())

    data["is_senior"] = is_senior
    return is_senior


def get_term_senior_exemption_var(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    t: int,
    data: Dict[str, Any],
) -> Optional[cp_model.IntVar]:
    """Truy xuất biến is_senior cho một học kỳ cụ thể (nếu có)."""
    vars_dict = get_senior_exemption_variables(model, x, data)
    return vars_dict.get(t)
