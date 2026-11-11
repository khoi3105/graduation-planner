#!/usr/bin/env python3
"""
RÀNG BUỘC 9 (BIT 8): LỘ TRÌNH KHÓA ĐÀO TẠO & TIẾN ĐỘ THỜI GIAN (COHORT & TIMELINE SCHEDULE)
File: ComputationalThinking_Group3/constraints_engine/constraints/constraints_cohort_schedule.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Mô tả & Cải tiến:
  - Phân định ranh giới giữa học kỳ quá khứ (đã học) và tương lai (cần quy hoạch).
  - Tự động ép buộc đăng ký các môn bắt buộc của khóa vào đúng kỳ thiết kế (Auto-enforce mandatory cohort courses: x >= 1).
  - Cung cấp cờ cohort_flexibility hỗ trợ nới lỏng linh hoạt cho sinh viên chuyển ngành/liên thông (transfer students).
"""

from typing import Dict, Tuple, Any
from ortools.sat.python import cp_model


def add_cohort_schedule_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any]
):
    """
    Ràng buộc niên chế khóa đào tạo và tiến độ học:
      1. Với các kỳ quá khứ (t < current_term): Môn chưa hoàn thành (P_i = 0) bắt buộc x_{i, t} = 0.
      2. Môn nợ quá khứ (debt_schedule): Phải học lại cùng khóa đàn em.
      3. Tự động ép buộc học môn bắt buộc theo tiến độ chuẩn của khóa (mandatory_cohort_schedule).
      4. Hỗ trợ toggle cohort_flexibility nới lỏng tiến độ cho sinh viên chuyển tiếp / chuyển ngành.
    """
    Nc = data["Nc"]
    Ns = data["Ns"]
    P = data["P"]
    current_term = data.get("current_term", 0)
    cohort_flexibility = data.get("cohort_flexibility", False)
    mandatory_cohort_schedule = data.get("mandatory_cohort_schedule", {})
    cohort_flex_penalty = data.get("cohort_flex_penalty", 500)

    # 1. Ranh giới quá khứ: Môn chưa học không được xếp vào các kỳ quá khứ t < current_term
    if current_term > 0:
        for i in range(Nc):
            if P[i] == 0:
                for t in range(min(current_term, Ns)):
                    model.Add(x[i, t] == 0)

        # 2. Quy tắc môn nợ quá khứ: Nếu sinh viên có môn chưa học từ các kỳ trước,
        # bắt buộc phải học lại vào thời điểm khóa nhỏ tuổi hơn (khóa đàn em) học môn đó
        debt_schedule = data.get("debt_schedule", {})
        for c_idx, target_t in debt_schedule.items():
            if target_t < Ns:
                model.Add(sum(x[c_idx, t] for t in range(target_t + 1)) == 1)

    # 3. Tự động ép buộc đăng ký môn bắt buộc theo tiến độ khóa đào tạo
    if mandatory_cohort_schedule:
        for c_idx, des_t in mandatory_cohort_schedule.items():
            if c_idx >= Nc or des_t >= Ns or des_t < current_term:
                continue
            if P[c_idx] == 1:
                continue

            if not cohort_flexibility:
                # Ép buộc cứng môn bắt buộc vào đúng kỳ thiết kế: x_{c, des_t} >= 1
                model.Add(x[c_idx, des_t] >= 1)
            else:
                # Nới lỏng linh hoạt cho sinh viên chuyển ngành (transfer students):
                # Cho phép xếp vào kỳ khác kèm phạt mềm
                slack = model.NewBoolVar(f"cohort_flex_slack_{c_idx}")
                model.Add(x[c_idx, des_t] + slack >= y[c_idx])
                data.setdefault("soft_penalties", []).append(slack * int(cohort_flex_penalty))
