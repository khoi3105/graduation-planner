#!/usr/bin/env python3
"""
RÀNG BUỘC 5 (BIT 4): KHUNG CTĐT & ĐIỀU KIỆN TỐT NGHIỆP (CURRICULUM REQUIREMENTS)
Theo Mục 6 trong MATHEMATICAL_FORMULATION.md và đề xuất cải tiến:
  - Phân tách độc lập bộ đếm tín chỉ môn bắt buộc (core_credits) và tự chọn (elective_credits).
  - Môn bắt buộc của nhóm:
      y_i >= M_{g, i}^{must}, forall i in V
  - Tín chỉ nhóm CTĐT:
      core_credits_g + elective_credits_g >= REQ_g
  - Hỗ trợ cờ độ ưu tiên quy tắc (rule_priority): Môn cốt lõi giữ nguyên ràng buộc cứng,
    môn tự chọn có thể chuyển sang mục tiêu mềm (soft objective) khi bài toán vô nghiệm.
  - Tích hợp Học phần tương đương (docs/EQUIVALENT_COURSES_SPEC.md):
    Nếu môn c thuộc nhóm tương đương có target_group = g', sinh viên học c thì W_c tín chỉ
    được quy đổi sang nhóm đích g' và khấu trừ ở nhóm gốc để không tính trùng.
"""

from typing import Any, Dict, Optional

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
    data: Optional[Dict[str, Any]] = None
    y = args[1] if len(args) >= 3 else (args[0] if args else {})
    # Trường hợp 1: (model, x, y, data)
    if len(args) >= 3 and isinstance(args[2], dict):
        y = args[1]
        data = args[2]
    # Trường hợp 2: (model, y, data)
    elif len(args) >= 2 and isinstance(args[1], dict):
        y = args[0]
        data = args[1]
    elif len(args) < 5:
        raise ValueError("add_curriculum_group_constraints: insufficient arguments")

    if data is not None:
        course_credits = data["W"]
        required_courses = data["M_must"]
        elective_courses = data["E_opt"]
        requirements = data["REQ"]
        num_courses = data["Nc"]
        num_groups = data["Ng"]
        target_group = data.get("target_group")
        equivalent_index_groups = data.get("equivalent_index_groups", []) or []
    else:
        # Legacy positional: (model, y, W, M_must, E_opt, REQ, Nc, Ng, target_group)
        y = args[0]
        course_credits = args[1]
        required_courses = args[2]
        elective_courses = args[3]
        requirements = args[4]
        num_courses = args[5] if len(args) > 5 else len(course_credits)
        num_groups = args[6] if len(args) > 6 else len(requirements)
        target_group = args[7] if len(args) > 7 else kwargs.get("target_group")
        equivalent_index_groups = []

    # --- Biến phân bổ tín chỉ cho học phần tương đương & nhóm tự chọn giao nhau ---
    alloc: Dict[int, Dict[int, cp_model.IntVar]] = {}
    for eq in equivalent_index_groups:
        g_target = eq["target_g"]
        for i in eq["members"]:
            # Môn đã thuộc nhóm đích (bắt buộc hoặc tự chọn) -> đã được tính trọn vẹn, không cần phân bổ
            if required_courses[g_target, i] == 1 or elective_courses[g_target, i] == 1:
                continue
            # Chỉ chuyển các môn tự chọn của nhóm khác; môn bắt buộc phải giữ nguyên ở nhóm gốc
            if not any(elective_courses[g, i] == 1 for g in range(num_groups)):
                continue
            if g_target not in alloc.setdefault(i, {}):
                a = model.new_bool_var(f"eq_alloc_{i}_to_{g_target}")
                model.add(a <= y[i])
                alloc[i][g_target] = a

    # Phân bổ độc quyền cho các môn thuộc nhiều nhóm tự chọn (ví dụ CN_BB, CN_TC, CN_TD)
    # đảm bảo mỗi môn chỉ được tính duy nhất vào 1 nhóm và ưu tiên BB -> TC -> TD
    group_to_id = data.get("group_to_id", {}) if data is not None and isinstance(data, dict) else {}
    g_tc = group_to_id.get("CN_TC")
    g_td = group_to_id.get("CN_TD")

    priority_penalties = []
    for i in range(num_courses):
        e_groups = [g for g in range(num_groups) if (required_courses[g, i] == 0 and elective_courses[g, i] == 1)]
        if len(e_groups) > 1:
            for g in e_groups:
                if g not in alloc.setdefault(i, {}):
                    a = model.new_bool_var(f"alloc_{i}_to_{g}")
                    model.add(a <= y[i])
                    alloc[i][g] = a
                    # Ưu tiên thứ tự tích lũy: CN_BB (phạt 0) -> CN_TC (phạt 10) -> CN_TD (phạt 100)
                    if g == g_td:
                        priority_penalties.append(100 * a)
                    elif g == g_tc:
                        priority_penalties.append(10 * a)

    for i, targets in alloc.items():
        model.add(sum(targets.values()) <= y[i])

    if priority_penalties and data is not None and isinstance(data, dict):
        data.setdefault("soft_penalties", []).extend(priority_penalties)
        data["alloc_vars"] = alloc

    options = data if data is not None else kwargs
    soft_curriculum = options.get("soft_curriculum_requirements", False)
    curriculum_penalty = options.get("curriculum_penalty_weight", 5000)

    groups_to_check = [target_group] if target_group is not None else range(num_groups)

    core_counters = {}
    elective_counters = {}

    for g in groups_to_check:
        # 1. Môn bắt buộc của nhóm: Luôn là ràng buộc cứng cao nhất (y_i >= 1)
        core_indices = [i for i in range(num_courses) if required_courses[g, i] == 1]
        for i in core_indices:
            model.add(y[i] >= 1)

        core_credits = sum(int(course_credits[i]) * y[i] for i in core_indices) if core_indices else 0
        core_counters[g] = core_credits

        # 2. Môn tự chọn của nhóm & quy đổi học phần
        elective_indices = [i for i in range(num_courses) if (required_courses[g, i] == 0 and elective_courses[g, i] == 1)]
        # Học phần tương đương chuyển vào từ ngoài danh mục E_opt
        incoming = [(i, targets[g]) for i, targets in alloc.items() if g in targets and i not in elective_indices]

        opt_terms = []
        for i in elective_indices:
            if i in alloc and g in alloc[i]:
                opt_terms.append(int(course_credits[i]) * alloc[i][g])
            else:
                opt_terms.append(int(course_credits[i]) * y[i])
        for i, a in incoming:
            opt_terms.append(int(course_credits[i]) * a)

        elective_credits = sum(opt_terms) if opt_terms else 0
        elective_counters[g] = elective_credits

        # 3. Tổng tín chỉ nhóm học phần
        req_val = int(requirements[g]) if g < len(requirements) else 0
        if req_val > 0 and (core_indices or elective_indices or incoming):
            total_group_credits = core_credits + elective_credits
            if soft_curriculum:
                slack = model.new_int_var(0, req_val, f"curriculum_slack_{g}")
                model.add(total_group_credits + slack >= req_val)
                if data is not None and isinstance(data, dict):
                    data.setdefault("soft_penalties", []).append(slack * int(curriculum_penalty))
            else:
                model.add(total_group_credits >= req_val)

    if data is not None and isinstance(data, dict):
        data["core_credits_by_group"] = core_counters
        data["elective_credits_by_group"] = elective_counters
