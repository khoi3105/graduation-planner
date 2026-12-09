#!/usr/bin/env python3
"""
HÀM MỤC TIÊU ĐA TẦNG & GIẢI HÒA (HIERARCHICAL OBJECTIVE WITH TIE-BREAKING)
File: ComputationalThinking_Group3/constraints_engine/objective.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Hiện thực hóa toàn diện Mục "HÀM MỤC TIÊU ĐA TẦNG & GIẢI HÒA" trong MATHEMATICAL_FORMULATION.md:
  min Z = M_1 * Z_{chính} + M_2 * Z_{balance} + Z_{tie-breaker}
  với M_1 = 10000, M_2 = 100, M_3 = 1.
"""

from typing import Dict, Tuple, Optional, Any

import numpy as np
from ortools.sat.python import cp_model


def build_hierarchical_objective(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
    w1: Optional[int] = None,
    w2: Optional[int] = None,
    C_ideal: Optional[int] = None,
    M1: Optional[int] = None,
    M2: Optional[int] = None,
    enable_balance: Optional[bool] = None,
    enable_tie_breaker: Optional[bool] = None,
    **kwargs
):
    """
    Xây dựng hàm mục tiêu phân tầng tuyến tính có trọng số (Hierarchical Linear Scalarization):
      1. Z_{chính}: Phạt dời môn chuỗi găng (d_i) và môn hiếm mở (rarity).
      2. Z_{balance}: Cân bằng tải lượng tín chỉ quanh mức lý tưởng C_{ideal}.
      3. Z_{tie-breaker}: Phá vỡ tính đối xứng bằng thứ tự định danh (Lexicographical).
    """
    if kwargs:
        data.update(kwargs)

    w1 = w1 if w1 is not None else data.get("w1", 10)
    w2 = w2 if w2 is not None else data.get("w2", 5)
    C_ideal = C_ideal if C_ideal is not None else data.get("C_ideal", data.get("C_max", getattr(data.get("config", None), "max_credits_per_term", 20)))
    M1 = M1 if M1 is not None else data.get("M1", 10000)
    M2 = M2 if M2 is not None else data.get("M2", 100)
    enable_balance = enable_balance if enable_balance is not None else data.get("enable_balance", True)
    enable_tie_breaker = enable_tie_breaker if enable_tie_breaker is not None else data.get("enable_tie_breaker", True)

    Nc = data["Nc"]
    Ns = data["Ns"]
    W = data["W"]
    O = data["O"]
    P = data["P"]
    d = data["d"]  # Vector độ sâu phụ thuộc d_i = |Descendants(i)| + 1

    # =========================================================================
    # 1. TẦNG 1: MỤC TIÊU CHÍNH (Z_{chính}) - PHẠT DỜI MÔN SÂU & MÔN HIẾM
    # =========================================================================
    # alpha_i = [w1 * d_i + w2 * (Ns - sum_k O_{i, k} + 1)] * W_i
    z_main_terms = []

    for i in range(Nc):
        if P[i] == 1:
            continue  # Đã hoàn thành trong quá khứ

        open_count = int(np.sum(O[i, :])) if O.shape[0] > i else Ns
        rarity_score = max(1, Ns - open_count + 1)
        alpha_i = int((w1 * int(d[i]) + w2 * rarity_score) * int(W[i]))

        for t in range(Ns):
            time_factor = int(t + 1)
            cost = time_factor * alpha_i
            z_main_terms.append(cost * x[i, t])

    # =========================================================================
    # 2. TẦNG 2: MỤC TIÊU PHỤ (Z_{balance}) - CÂN BẰNG TẢI LƯỢNG TÍN CHỈ
    # =========================================================================
    # Tuyến tính hóa: dev_t >= sum W_i x_{i,t} - C_{ideal}
    #                 dev_t >= C_{ideal} - sum W_i x_{i,t}
    # (Nếu học kỳ không kích hoạt - đã tốt nghiệp: dev_t = 0)
    z_balance_terms = []
    if enable_balance:
        is_active = data.get("is_active")
        is_senior = data.get("is_senior")
        c_max = data.get("C_max", getattr(data.get("config", None), "max_credits_per_term", 20))
        exempt_senior = bool(is_senior) and int(C_ideal) >= int(c_max) and int(M1) >= int(M2)
        # Cận trên đúng: |load - C_ideal| <= max(C_ideal, tổng tín chỉ) (H10: bỏ trần cứng 50)
        dev_ub = max(int(C_ideal), int(sum(int(w) for w in W)))

        def term_load(t):
            # Biểu thức tải tín chỉ mới cho MỖI ràng buộc: phép toán số học trên một LinearExpr dùng chung
            # có thể sửa trực tiếp toán hạng (quan sát được khi module được biên dịch Cython), làm sai các
            # ràng buộc phía sau (vd. C_ideal bị cộng đôi thành 12).
            return sum(int(W[i]) * x[i, t] for i in range(Nc))

        for t in range(Ns):
            dev_t = model.NewIntVar(0, dev_ub, f"dev_term_{t}")

            if is_active and t in is_active:
                if is_senior and exempt_senior and t in is_senior:
                    # Kỳ active chưa đủ 100 TC: phạt độ lệch so với C_ideal (đẩy tải lên sát trần)
                    model.Add(dev_t >= term_load(t) - int(C_ideal)).OnlyEnforceIf([is_active[t], is_senior[t].Not()])
                    model.Add(dev_t >= int(C_ideal) - term_load(t)).OnlyEnforceIf([is_active[t], is_senior[t].Not()])
                    # Kỳ đã tích lũy >= 100 TC (senior): không phạt tải nhẹ (cho phép học < 6 TC)
                    model.Add(dev_t == 0).OnlyEnforceIf(is_senior[t])
                else:
                    model.Add(dev_t >= term_load(t) - int(C_ideal)).OnlyEnforceIf(is_active[t])
                    model.Add(dev_t >= int(C_ideal) - term_load(t)).OnlyEnforceIf(is_active[t])
                model.Add(dev_t == 0).OnlyEnforceIf(is_active[t].Not())
            else:
                model.Add(dev_t >= term_load(t) - int(C_ideal))
                model.Add(dev_t >= int(C_ideal) - term_load(t))
            z_balance_terms.append(dev_t)

    # =========================================================================
    # 3. TẦNG 3: GIẢI HÒA TRIỆT ĐỂ (Z_{tie-breaker}) - PHÁ VỠ TÍNH ĐỐI XỨNG
    # =========================================================================
    # Z_{tie-breaker} = sum_{i=0}^{N_c - 1} i * y_i
    z_tie_breaker_terms = []
    if enable_tie_breaker:
        for i in range(Nc):
            if P[i] == 0:
                z_tie_breaker_terms.append(int(i) * y[i])

    # =========================================================================
    # TỔNG HỢP TUYẾN TÍNH HIERARCHICAL SCALARIZATION (KÈM SOFT PENALTIES):
    # min Z = M1 * Z_{chính} + M2 * Z_{balance} + Z_{tie-breaker} + Z_{soft_penalties}
    # =========================================================================
    soft_penalties = data.get("soft_penalties", [])
    soft_penalty_sum = sum(soft_penalties) if soft_penalties else 0

    total_objective = (
        int(M1) * sum(z_main_terms) +
        int(M2) * sum(z_balance_terms) +
        sum(z_tie_breaker_terms) +
        soft_penalty_sum
    )

    model.Minimize(total_objective)
