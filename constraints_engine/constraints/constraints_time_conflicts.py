#!/usr/bin/env python3
"""
RÀNG BUỘC XUNG ĐỘT THỜI KHÓA BIỂU (TIME CONFLICTS & SOFT PENALTIES)
File: ComputationalThinking_Group3/constraints_engine/constraints/constraints_time_conflicts.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Mô tả:
  - Ngăn ngừa xung đột thời khóa biểu giữa hai môn học được xếp trong cùng một học kỳ.
  - Hỗ trợ cả 2 chế độ:
      1. Ràng buộc cứng (Hard constraint): x_{i, t} + x_{j, t} <= 1.
      2. Ràng buộc mềm với hàm phạt (Soft conflict penalty):
         x_{i, t} + x_{j, t} <= 1 + slack_{i, j, t}
         Cho phép solver phá vỡ xung đột có độ ưu tiên thấp/tác động nhỏ khi bài toán rơi vào trạng thái vô nghiệm.
"""

from typing import Dict, List, Tuple, Any, Optional
from ortools.sat.python import cp_model


def add_time_conflict_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    *args,
    **kwargs
):
    """
    Ràng buộc tránh trùng lịch giữa các môn học.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, data).
    
    Tham số trong data / kwargs:
      - time_conflicts: List các cặp (i, j) hoặc bộ ba (i, j, weight) xung đột.
      - soft_time_conflicts: bool (mặc định True - cho phép nới lỏng mềm kèm phạt).
      - conflict_penalty_weight: Trọng số phạt vi phạm xung đột thời khóa biểu (mặc định 2000).
    """
    data = None
    if len(args) >= 2 and isinstance(args[1], dict):
        data = args[1]
    elif len(args) >= 1 and isinstance(args[0], dict):
        data = args[0]
    elif "data" in kwargs:
        data = kwargs["data"]

    conflicts = []
    if data is not None:
        conflicts = data.get("time_conflicts", [])
        Ns = data.get("Ns", 0)
        soft_conflicts = data.get("soft_time_conflicts", True)
        default_penalty = data.get("conflict_penalty_weight", 2000)
    else:
        conflicts = kwargs.get("time_conflicts", [])
        Ns = kwargs.get("Ns", 0)
        soft_conflicts = kwargs.get("soft_time_conflicts", True)
        default_penalty = kwargs.get("conflict_penalty_weight", 2000)

    if not conflicts or Ns <= 0:
        return

    for item in conflicts:
        if len(item) == 2:
            i, j = item
            weight = default_penalty
        elif len(item) >= 3:
            i, j, weight = item[0], item[1], item[2]
        else:
            continue

        for t in range(Ns):
            if soft_conflicts:
                slack = model.NewBoolVar(f"time_conflict_slack_{i}_{j}_{t}")
                model.Add(x[i, t] + x[j, t] <= 1 + slack)
                penalty = slack * int(weight)
                if data is not None:
                    data.setdefault("soft_penalties", []).append(penalty)
            else:
                model.Add(x[i, t] + x[j, t] <= 1)
