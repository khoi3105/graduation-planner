#!/usr/bin/env python3
"""
RÀNG BUỘC 6 (BIT 5): CỤM MÔN THAY THẾ / LOẠI TRỪ LẪN NHAU (MUTUAL EXCLUSION - SOS1)
Theo Mục 7 trong MATHEMATICAL_FORMULATION.md:
  Với mỗi nhóm S_{alt} subset V:
    sum_{i in S_{alt}} y_i <= 1
  (Ví dụ: Bộ ba môn KHXH đại cương BAA00005, BAA00006, BAA00007 chỉ được chọn tối đa 1 môn).
"""

from typing import Dict, List, Optional, Any
from ortools.sat.python import cp_model


def add_mutually_exclusive_constraints(
    model: cp_model.CpModel,
    *args,
    **kwargs
):
    """
    Ràng buộc loại trừ lẫn nhau giữa các môn trong cùng cụm thay thế.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, y, exclusive_groups).
    """
    max_courses = kwargs.get("max_courses", 1)

    # (model, x, y, data)
    if len(args) >= 3 and isinstance(args[2], dict):
        y = args[1]
        data = args[2]
        mutually_exclusive_groups = data.get("exclusive_groups", [])
    # (model, y, data)
    elif len(args) >= 2 and isinstance(args[1], dict):
        y = args[0]
        data = args[1]
        mutually_exclusive_groups = data.get("exclusive_groups", [])
    # Legacy: (model, y, exclusive_groups, max_courses)
    else:
        y = args[0]
        mutually_exclusive_groups = args[1] if len(args) > 1 else kwargs.get("mutually_exclusive_groups", [])
        if len(args) > 2:
            max_courses = args[2]

    if not mutually_exclusive_groups:
        return

    for group in mutually_exclusive_groups:
        if group and len(group) > 1:
            model.Add(sum(y[i] for i in group) <= max_courses)
