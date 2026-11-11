#!/usr/bin/env python3
"""
MODULE ĐỊNH NGHĨA CỜ RÀNG BUỘC NHỊ PHÂN (BITMASK CONSTRAINT FLAGS)
File: ComputationalThinking_Group3/constraints_engine/flags.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3
"""

from enum import IntFlag
from typing import Union


class ConstraintBit(IntFlag):
    """
    Mỗi bit đại diện cho một ràng buộc toán học độc lập trong mô hình CP-SAT:
      - Bit 0 (1)  : PASS_AND_UNIQUENESS      (Môn đã đỗ & xếp duy nhất)
      - Bit 1 (2)  : OFFERING_SCHEDULE        (Lịch mở môn của trường - Ma trận O & O_must)
      - Bit 2 (4)  : CREDIT_LOAD_LIMITS       (Tải tín chỉ sàn/trần mỗi kỳ & Sàn mềm)
      - Bit 3 (8)  : PREREQUISITE_DAG         (Đồ thị tiên quyết DAG u -> v & Nới lỏng)
      - Bit 4 (16) : CURRICULUM_REQUIREMENTS  (Khung 8 nhóm CTĐT & chỉ tiêu REQ)
      - Bit 5 (32) : MUTUALLY_EXCLUSIVE       (Cụm môn thay thế loại trừ - SOS1)
      - Bit 6 (64) : CREDIT_MILESTONES        (Mốc tích lũy tín chỉ - KLTN/TTDN)
      - Bit 7 (128): CONTIGUOUS_STUDY         (Tính liên tục của lộ trình & Summer gap)
      - Bit 8 (256): COHORT_SCHEDULE          (Ràng buộc khóa đào tạo & Ghim nợ môn & Auto-enforce)
      - Bit 9 (512): TIME_CONFLICTS          (Tránh trùng lịch học & Phạt mềm xung đột)
    """
    NONE                    = 0
    PASS_AND_UNIQUENESS     = 1 << 0  # Bit 0 (1)  : P_i=1 -> y_i=1, x_it=0; P_i=0 -> sum x_it = y_i <= 1
    OFFERING_SCHEDULE       = 1 << 1  # Bit 1 (2)  : x_it <= O_it & x_it >= O_must_it
    CREDIT_LOAD_LIMITS      = 1 << 2  # Bit 2 (4)  : C_min <= sum W_i x_it <= C_max
    PREREQUISITE_DAG        = 1 << 3  # Bit 3 (8)  : y_v <= y_u, x_vt <= sum_{k<t} x_uk
    CURRICULUM_REQUIREMENTS = 1 << 4  # Bit 4 (16) : y_i >= M_gi, sum W_i E_gi y_i >= REQ_g
    MUTUALLY_EXCLUSIVE      = 1 << 5  # Bit 5 (32) : sum_{i in S_alt} y_i <= 1 (Bộ 3 KHXH)
    CREDIT_MILESTONES       = 1 << 6  # Bit 6 (64) : Tích lũy trước kỳ t >= Milestone
    CONTIGUOUS_STUDY        = 1 << 7  # Bit 7 (128): active_t <= active_{t-1}
    COHORT_SCHEDULE         = 1 << 8  # Bit 8 (256): Phân định khóa sinh viên & ghim môn đã học
    TIME_CONFLICTS          = 1 << 9  # Bit 9 (512): Tránh trùng lịch học giữa các môn

    # =========================================================================
    # CÁC BỘ PRESET NHỊ PHÂN TIÊU CHUẨN (STANDARD PRESETS)
    # =========================================================================
    ALL_STRICT              = 0b11111111   # 255: Bật toàn bộ 8 ràng buộc cơ sở
    ALL_STRICT_WITH_COHORT  = 0b111111111  # 511: Bật toàn bộ 9 ràng buộc (Bao gồm khóa sinh viên)
    ALL_WITH_TIME_CONFLICTS = 0b1111111111 # 1023: Toàn bộ 10 ràng buộc bao gồm xung đột thời khóa biểu
    WITHOUT_OFFERING        = 0b11111101   # 253: Tắt lịch mở môn (chẩn đoán Infeasible do trường)
    WITHOUT_CREDIT_LOAD     = 0b11111011   # 251: Tắt tải tín chỉ (chẩn đoán nghẽn trần tín chỉ)
    WITHOUT_PREREQUISITES   = 0b11110111   # 247: Tắt tiên quyết DAG (chẩn đoán chuỗi găng)
    WITHOUT_CURRICULUM      = 0b11101111   # 239: Tắt chỉ tiêu CTĐT (chẩn đoán nhóm môn)
    RELAXED_FOR_DIAGNOSIS   = 0b00111001   #  57: Chỉ giữ Đã đỗ, Tiên quyết, CTĐT
    SANDBOX_IDEAL           = 0b00111101   #  61: Lộ trình tự do lý tưởng (không phụ thuộc mở lớp)


def parse_mask(mask: Union[int, str, ConstraintBit]) -> int:
    """
    Chuẩn hóa đầu vào bitmask (chuỗi nhị phân '11111111', int, hex, hoặc ConstraintBit)
    về dạng số nguyên hợp lệ.
    """
    if isinstance(mask, (int, ConstraintBit)):
        return int(mask)
    if isinstance(mask, str):
        cleaned = mask.strip().replace(" ", "")
        if cleaned.startswith(("0x", "0X")):
            return int(cleaned, 16)
        if cleaned.startswith(("0b", "0B")):
            return int(cleaned, 2)
        if all(c in "01" for c in cleaned):
            return int(cleaned, 2)
        return int(cleaned, 10)
    return int(mask)
