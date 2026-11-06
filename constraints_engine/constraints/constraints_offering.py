#!/usr/bin/env python3
"""
RÀNG BUỘC 2 (BIT 1): LỊCH MỞ MÔN KHẢ DỤNG (DOMAIN PRUNING)
Theo Mục 3 trong MATHEMATICAL_FORMULATION.md:
  x_{i, t} <= O_{i, t}, forall i in V, forall t in {0, ..., N_s - 1}
  (Nếu O_{i, t} = 0 -> ép x_{i, t} = 0)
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
    Ràng buộc khả dụng mở môn theo lịch nhà trường.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, O, Nc, Ns).
    """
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

    P = data.get("P") if data is not None else None
    for i in range(Nc):
        # Môn đã học trong quá khứ do constraints_uniqueness quản lý, không khử miền quá khứ
        if P is not None and P[i] == 1:
            continue
        for t in range(Ns):
            if O[i, t] == 0:
                model.Add(x[i, t] == 0)
