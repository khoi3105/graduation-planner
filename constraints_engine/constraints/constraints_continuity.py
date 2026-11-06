#!/usr/bin/env python3
"""
RÀNG BUỘC 8 (BIT 7): TÍNH LIÊN TỤC CỦA LỘ TRÌNH HỌC (CONTIGUOUS STUDY)
Đảm bảo sinh viên học các học kỳ liên tục, không bị ngắt quãng bỏ trống kỳ ở giữa:
  is_active_{t} <= is_active_{t - 1}, forall t in {1, ..., N_s - 1}
"""

from typing import Dict, Any, Optional
from ortools.sat.python import cp_model


def add_contiguous_study_constraints(
    model: cp_model.CpModel,
    *args,
    **kwargs
):
    """
    Ràng buộc tính liên tục: nếu kỳ t active thì kỳ t-1 cũng phải active.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, is_active, Ns).
    """
    is_active = {}
    Ns = 0

    # Trường hợp 1: (model, x, y, data)
    if len(args) >= 3 and isinstance(args[2], dict):
        data = args[2]
        is_active = data.get("is_active", {})
        Ns = data.get("Ns", 0)
    # Trường hợp 2: (model, data)
    elif len(args) >= 1 and isinstance(args[0], dict):
        data = args[0]
        is_active = data.get("is_active", {})
        Ns = data.get("Ns", 0)
    # Trường hợp 3: Legacy (model, is_active, Ns)
    elif len(args) >= 2:
        is_active = args[0]
        Ns = args[1]

    if not is_active or Ns <= 1:
        return

    for t in range(1, Ns):
        if t in is_active and (t - 1) in is_active:
            model.Add(is_active[t] <= is_active[t - 1])
