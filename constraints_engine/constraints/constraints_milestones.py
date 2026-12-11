#!/usr/bin/env python3
"""
RÀNG BUỘC 7 (BIT 6): MỐC TÍN CHỈ TÍCH LŨY TỐI THIỂU (CREDIT MILESTONES)
Áp dụng cho các học phần chốt chặn (Khóa luận tốt nghiệp >= 80 TC, Thực tập >= 65 TC):
  earned_before_t = passed_credits + sum_{i} sum_{k < t} W_i * x_{i, k}
  earned_before_t >= min_accumulated_credits (Chỉ kích hoạt nếu x_{v, t} == 1)
"""

from typing import Dict, Tuple

from ortools.sat.python import cp_model


def add_milestone_credit_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    *args,
    **kwargs
):
    """
    Ràng buộc mốc tín chỉ tích lũy trước khi học một môn cụ thể.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, y, W, P, milestones, Nc, Ns).
    """
    del y
    if len(args) >= 1 and isinstance(args[0], dict):
        data = args[0]
        course_credits = data["W"]
        passed = data["P"]
        num_courses = data["Nc"]
        num_terms = data["Ns"]
        milestones = data.get("milestones", [])
        completed_term_map = data.get("completed_term_map", {})
    else:
        course_credits = args[0]
        passed = args[1]
        milestones = args[2] if len(args) > 2 else kwargs.get("milestones", [])
        num_courses = args[3] if len(args) > 3 else len(course_credits)
        num_terms = args[4] if len(args) > 4 else (len(x) // num_courses if num_courses > 0 else 0)
        completed_term_map = kwargs.get("completed_term_map", {})

    if not milestones:
        return

    # Với các môn đã có trong completed_term_map (0 <= t_past < Ns), x[i, t_past] == 1 nên
    # sum_{k < t} W[i] * x[i, k] đã tự động tính cho mọi kỳ tương lai t > t_past (tránh cộng trùng 2 lần).
    passed_without_term = sum(
        int(course_credits[i]) for i in range(num_courses)
        if passed[i] == 1 and (i not in completed_term_map or not (0 <= completed_term_map[i] < num_terms))
    )

    for v, min_acc in milestones:
        for t in range(num_terms):
            earned_before_t = passed_without_term + sum(
                int(course_credits[i]) * x[i, k] for i in range(num_courses) for k in range(t)
            )
            model.add(earned_before_t >= int(min_acc)).only_enforce_if(x[v, t])
