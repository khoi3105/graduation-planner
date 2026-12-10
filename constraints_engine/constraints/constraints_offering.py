#!/usr/bin/env python3
"""
RÀNG BUỘC 2 (BIT 1): LỊCH MỞ MÔN KHẢ DỤNG (DOMAIN PRUNING & MUST-TAKE OFFERING)
Theo Mục 3 trong MATHEMATICAL_FORMULATION.md và đề xuất cải tiến:
  1. Giới hạn mở môn (Offering caps):
     x_{i, t} <= O_{i, t}, forall i in V, forall t in {0, ..., N_s - 1}
     (Hỗ trợ nới lỏng mềm kèm phạt vi phạm soft_offering_penalty khi cần giải cứu bài toán vô nghiệm).
  2. Môn bắt buộc phải học theo lịch mở (O_must):
     x_{i, t} >= O_must_{i, t} khi môn học được yêu cầu trong chương trình đào tạo.
"""

from typing import Any, Dict, Tuple

from ortools.sat.python import cp_model


def add_course_offering_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    *args,
    **kwargs
):
    """
    Ràng buộc khả dụng mở môn theo lịch nhà trường và lịch học bắt buộc.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, O, Nc, Ns).
    """
    data: Dict[str, Any] = {}
    has_data = False
    offerings: Any
    num_courses: int
    num_terms: int
    # Trường hợp 1: (model, x, y, data)
    if len(args) >= 2 and isinstance(args[1], dict):
        settings = args[1]
        data = settings
        has_data = True
        offerings = settings["O"]
        num_courses = settings["Nc"]
        num_terms = settings["Ns"]
    # Trường hợp 2: (model, x, data)
    elif len(args) >= 1 and isinstance(args[0], dict):
        settings = args[0]
        data = settings
        has_data = True
        offerings = settings["O"]
        num_courses = settings["Nc"]
        num_terms = settings["Ns"]
    # Trường hợp 3: (model, x, O, Nc, Ns)
    elif len(args) >= 3:
        offerings = args[0]
        num_courses = args[1]
        num_terms = args[2]
    elif "data" in kwargs:
        settings = kwargs["data"]
        if not isinstance(settings, dict):
            raise ValueError("add_course_offering_constraints: data phải là dict")
        data = settings
        has_data = True
        offerings, num_courses, num_terms = settings["O"], settings["Nc"], settings["Ns"]
    else:
        raise ValueError("add_course_offering_constraints: Không thể nhận diện tham số O/data")

    options = data if has_data else kwargs
    passed: Any = options.get("P")
    required_offerings: Any = options.get("O_must")
    soft_offering_penalty: Any = options.get("soft_offering_penalty")
    relax_offering = bool(options.get("relax_offering", False))

    for i in range(num_courses):
        # Môn đã học trong quá khứ do constraints_uniqueness quản lý, không khử miền quá khứ
        if passed is not None and passed[i] == 1:
            continue

        for t in range(num_terms):
            # 1. Ràng buộc O_must: Ép buộc học môn bắt buộc tại kỳ được chỉ định
            if required_offerings is not None:
                must_val = 0
                if isinstance(required_offerings, dict):
                    must_val = required_offerings.get((i, t), 0)
                elif hasattr(required_offerings, "__getitem__"):
                    try:
                        must_val = required_offerings[i, t] if hasattr(required_offerings, "shape") else required_offerings[i][t]
                    except (IndexError, KeyError):
                        must_val = 0
                if must_val == 1:
                    model.add(x[i, t] >= 1)

            # 2. Khử miền hoặc nới lỏng mềm có hàm phạt khi môn không mở (O[i, t] == 0)
            if offerings[i, t] == 0:
                if relax_offering or (soft_offering_penalty is not None):
                    slack = model.new_bool_var(f"offering_slack_{i}_{t}")
                    model.add(x[i, t] <= slack)
                    penalty_weight = int(soft_offering_penalty if soft_offering_penalty is not None else 1000)
                    if has_data:
                        data.setdefault("soft_penalties", []).append(slack * penalty_weight)
                else:
                    model.add(x[i, t] == 0)
