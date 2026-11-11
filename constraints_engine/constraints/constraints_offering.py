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

from typing import Dict, Tuple, Any, Optional
import numpy as np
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
    data = None
    # Trường hợp 1: (model, x, y, data)
    if len(args) >= 2 and isinstance(args[1], dict):
        data = args[1]
        O = data["O"]
        Nc = data["Nc"]
        Ns = data["Ns"]
    # Trường hợp 2: (model, x, data)
    elif len(args) >= 1 and isinstance(args[0], dict):
        data = args[0]
        O = data["O"]
        Nc = data["Nc"]
        Ns = data["Ns"]
    # Trường hợp 3: (model, x, O, Nc, Ns)
    elif len(args) >= 3:
        O = args[0]
        Nc = args[1]
        Ns = args[2]
    elif "data" in kwargs:
        data = kwargs["data"]
        O, Nc, Ns = data["O"], data["Nc"], data["Ns"]
    else:
        raise ValueError("add_course_offering_constraints: Không thể nhận diện tham số O/data")

    P = data.get("P") if data is not None else kwargs.get("P")
    O_must = data.get("O_must") if data is not None else kwargs.get("O_must")
    soft_offering_penalty = (
        data.get("soft_offering_penalty") if data is not None else kwargs.get("soft_offering_penalty")
    )
    relax_offering = (
        data.get("relax_offering", False) if data is not None else kwargs.get("relax_offering", False)
    )

    for i in range(Nc):
        # Môn đã học trong quá khứ do constraints_uniqueness quản lý, không khử miền quá khứ
        if P is not None and P[i] == 1:
            continue

        for t in range(Ns):
            # 1. Ràng buộc O_must: Ép buộc học môn bắt buộc tại kỳ được chỉ định
            if O_must is not None:
                must_val = 0
                if isinstance(O_must, dict):
                    must_val = O_must.get((i, t), 0)
                elif hasattr(O_must, "__getitem__"):
                    try:
                        must_val = O_must[i, t] if hasattr(O_must, "shape") else O_must[i][t]
                    except (IndexError, KeyError):
                        must_val = 0
                if must_val == 1:
                    model.Add(x[i, t] >= 1)

            # 2. Khử miền hoặc nới lỏng mềm có hàm phạt khi môn không mở (O[i, t] == 0)
            if O[i, t] == 0:
                if relax_offering or (soft_offering_penalty is not None):
                    slack = model.NewBoolVar(f"offering_slack_{i}_{t}")
                    model.Add(x[i, t] <= slack)
                    penalty_weight = int(soft_offering_penalty if soft_offering_penalty is not None else 1000)
                    if data is not None and isinstance(data, dict):
                        data.setdefault("soft_penalties", []).append(slack * penalty_weight)
                else:
                    model.Add(x[i, t] == 0)
