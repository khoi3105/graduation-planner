#!/usr/bin/env python3
"""
RÀNG BUỘC 9 (BIT 8): LỘ TRÌNH KHÓA ĐÀO TẠO & TIẾN ĐỘ THỜI GIAN (COHORT & TIMELINE SCHEDULE)
File: ComputationalThinking_Group3/constraints_engine/constraints/constraints_cohort_schedule.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Mô tả & Cải tiến:
  - Phân định ranh giới giữa học kỳ quá khứ (đã học) và tương lai (cần quy hoạch).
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
    """
    del y
    num_courses = data["Nc"]
    num_terms = data["Ns"]
    passed = data["P"]
    current_term = data.get("current_term", 0)

    # 1. Ranh giới quá khứ: Môn chưa học không được xếp vào các kỳ quá khứ t < current_term
    if current_term > 0:
        for i in range(num_courses):
            if passed[i] == 0:
                for t in range(min(current_term, num_terms)):
                    model.add(x[i, t] == 0)

        # 2. Quy tắc môn nợ quá khứ: Nếu sinh viên có môn chưa học từ các kỳ trước,
        # bắt buộc phải học lại vào thời điểm khóa nhỏ tuổi hơn (khóa đàn em) học môn đó
        # (nếu sinh viên chủ động cấm kỳ đó hoặc ghim sang kỳ muộn hơn, dời sang kỳ mở lớp hợp lệ tiếp theo).
        debt_schedule = data.get("debt_schedule", {})
        id_to_course = data.get("id_to_course", {})
        offerings = data.get("O")
        excluded = set(data.get("excluded_courses") or [])
        term_excluded = data.get("term_excluded_courses") or {}
        pinned = data.get("pinned_courses") or {}

        for c_idx, target_t in debt_schedule.items():
            cid = id_to_course.get(c_idx)
            if cid in excluded:
                continue
            if cid in pinned:
                target_t = max(target_t, int(pinned[cid]) - 1)
            banned = {int(t) for t in term_excluded.get(cid, [])} if cid else set()
            while target_t < num_terms and (
                (target_t + 1) in banned or (offerings is not None and offerings[c_idx, target_t] == 0)
            ):
                target_t += 1
            if target_t < num_terms:
                model.add(sum(x[c_idx, t] for t in range(target_t + 1)) == 1)
