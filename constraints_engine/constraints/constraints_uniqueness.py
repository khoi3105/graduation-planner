#!/usr/bin/env python3
"""
RÀNG BUỘC 1 (BIT 0): TIỀN XỬ LÝ & TUYẾN TÍNH HÓA TRẠNG THÁI MÔN HỌC (PASS & UNIQUENESS)
Theo Mục 2 trong MATHEMATICAL_FORMULATION.md:
  - Trường hợp 1: Môn đã đỗ (P_i = 1):
      y_i = 1
      x_{i, t} = 0, forall t in {0, ..., N_s - 1}
  - Trường hợp 2: Môn chưa học (P_i = 0):
      y_i = sum_{t=0}^{N_s - 1} x_{i, t}
      sum_{t=0}^{N_s - 1} x_{i, t} <= 1
"""

from typing import Dict, Tuple, Any, Optional
import numpy as np
from ortools.sat.python import cp_model


def add_passed_and_uniqueness_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data_or_P: Any,
    Nc: Optional[int] = None,
    Ns: Optional[int] = None
):
    """
    Ràng buộc trạng thái đỗ và tính duy nhất của môn học.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, y, P, Nc, Ns).
    """
    if isinstance(data_or_P, dict):
        P = data_or_P["P"]
        Nc = data_or_P["Nc"]
        Ns = data_or_P["Ns"]
    else:
        P = data_or_P
        Nc = Nc if Nc is not None else len(P)
        Ns = Ns if Ns is not None else len(x) // Nc

    for i in range(Nc):
        if P[i] == 1:
            # Môn đã hoàn thành trong quá khứ: y_i = 1, không xếp lại ở bất kỳ kỳ nào
            model.Add(y[i] == 1)
            for t in range(Ns):
                model.Add(x[i, t] == 0)
        else:
            # Môn chưa hoàn thành: y_i bằng tổng số lần xuất hiện (tối đa 1 lần)
            model.Add(sum(x[i, t] for t in range(Ns)) == y[i])
