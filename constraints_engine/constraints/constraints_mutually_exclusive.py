#!/usr/bin/env python3
"""
RÀNG BUỘC 6 (BIT 5): CỤM MÔN THAY THẾ / LOẠI TRỪ LẪN NHAU (MUTUAL EXCLUSION - SOS1)
Theo Mục 7 trong MATHEMATICAL_FORMULATION.md:
  Với mỗi nhóm S_{alt} subset V:
    sum_{i in S_{alt}} y_i <= 1
  (Ví dụ: Bộ ba môn KHXH đại cương BAA00005, BAA00006, BAA00007 chỉ được chọn tối đa 1 môn).

MỞ RỘNG (Nhiệm vụ 1 - Học phần tương đương, xem docs/EQUIVALENT_COURSES_SPEC.md mục 2.1):
  Với mỗi nhóm tương đương E_k trong data["equivalent_index_groups"]:
    sum_{c in E_k} y_c <= 1
  Sinh viên chỉ được tích lũy tối đa 1 môn trong nhóm tương đương, tránh tính trùng tín chỉ 2 lần.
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
    data: Dict[str, Any] = {}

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

    for group in mutually_exclusive_groups or []:
        if group and len(group) > 1:
            model.Add(sum(y[i] for i in group) <= max_courses)

    # SOS1 cho các nhóm học phần tương đương (chỉ khi có dữ liệu từ preprocessor)
    for eq in data.get("equivalent_index_groups", []) or []:
        members = eq["members"]
        if len(members) > 1:
            model.Add(sum(y[i] for i in members) <= 1)
