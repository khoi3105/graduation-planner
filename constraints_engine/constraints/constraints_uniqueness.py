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

from ortools.sat.python import cp_model


def add_passed_and_uniqueness_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data_or_p: Any = None,
    nc: Optional[int] = None,
    ns: Optional[int] = None,
    **legacy_kwargs: Any,
):
    """
    Ràng buộc trạng thái đỗ và tính duy nhất của môn học.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, x, y, P, Nc, Ns).
    """
    completed_term_map = {}
    if data_or_p is None:
        data_or_p = legacy_kwargs.pop("data_or_P", None)
    if nc is None:
        nc = legacy_kwargs.pop("Nc", None)
    if ns is None:
        ns = legacy_kwargs.pop("Ns", None)
    if legacy_kwargs:
        unexpected = next(iter(legacy_kwargs))
        raise TypeError(f"add_passed_and_uniqueness_constraints() got an unexpected keyword argument {unexpected!r}")
    if data_or_p is None:
        raise TypeError("add_passed_and_uniqueness_constraints() missing required argument: 'data_or_p'")

    if isinstance(data_or_p, dict):
        passed = data_or_p["P"]
        num_courses = data_or_p["Nc"]
        num_terms = data_or_p["Ns"]
        completed_term_map = data_or_p.get("completed_term_map", {})
    else:
        passed = data_or_p
        num_courses = nc if nc is not None else len(passed)
        num_terms = ns if ns is not None else (len(x) // num_courses if num_courses else 0)

    for i in range(num_courses):
        if passed[i] == 1:
            model.add(y[i] == 1)
            # Nếu môn đã hoàn thành có học kỳ cụ thể trong quá khứ -> Ghim đúng vào kỳ đó
            if i in completed_term_map and 0 <= completed_term_map[i] < num_terms:
                t_past = completed_term_map[i]
                model.add(x[i, t_past] == 1)
                for t in range(num_terms):
                    if t != t_past:
                        model.add(x[i, t] == 0)
            else:
                # Không ghim vào kỳ nào: x_{i, t} = 0 với mọi t
                for t in range(num_terms):
                    model.add(x[i, t] == 0)
        else:
            # Môn chưa hoàn thành: y_i bằng tổng số lần xuất hiện (tối đa 1 lần)
            model.add(sum(x[i, t] for t in range(num_terms)) == y[i])
