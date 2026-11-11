#!/usr/bin/env python3
"""
HÀM WRAPPER & BỘ ĐĂNG KÝ RÀNG BUỘC THEO MÔ HÌNH PLUGIN (DYNAMIC RULE REGISTRY)
File: ComputationalThinking_Group3/constraints_engine/wrapper.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Kiến trúc mở rộng Plug-and-Play:
  - Cho phép inject ràng buộc mới vào hệ thống cực kỳ đơn giản: REGISTRY.append(...)
  - Tự động gán bit nhị phân lũy thừa của 2 tiếp theo nếu không chỉ định.
  - Mỗi ràng buộc tuân thủ chữ ký chuẩn: func(model, x, y, data: Dict[str, Any])
  - Bật bit trong mask -> Thực thi; Tắt bit hoặc không truyền -> Mặc định TẮT 100%.
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple, Any, Union, Callable, Optional
from ortools.sat.python import cp_model

from .flags import ConstraintBit, parse_mask
from .constraints import (
    add_passed_and_uniqueness_constraints,
    add_course_offering_constraints,
    add_credit_load_constraints,
    add_prerequisite_constraints,
    add_curriculum_group_constraints,
    add_mutually_exclusive_constraints,
    add_milestone_credit_constraints,
    add_contiguous_study_constraints,
    add_cohort_schedule_constraints,
    add_time_conflict_constraints,
)


@dataclass
class RegisteredRule:
    """Đặc tả thông tin của một luật ràng buộc được đăng ký trong hệ thống."""
    bit: int                # Trọng số nhị phân (1, 2, 4, 8, 16, 32, 64, 128, 256, ...)
    bit_index: int          # Chỉ số vị trí bit (0, 1, 2, 3, ...)
    name: str               # Tên định danh (vd: 'PASS_AND_UNIQUENESS')
    func: Callable          # Hàm thực thi: func(model, x, y, data)
    description: str = ""   # Mô tả luật


class ConstraintRegistry:
    """
    Bộ đăng ký ràng buộc động (Plug-and-Play Rule Registry).
    Cho phép inject / append bất kỳ luật mới nào vào hệ thống mà không cần sửa code cũ.
    """
    def __init__(self):
        self._rules: List[RegisteredRule] = []
        self._by_name: Dict[str, RegisteredRule] = {}
        self._by_bit: Dict[int, RegisteredRule] = {}

    def append(
        self,
        func: Callable,
        name: Optional[str] = None,
        bit: Optional[int] = None,
        description: str = ""
    ) -> "ConstraintRegistry":
        """
        Inject một ràng buộc mới vào hệ thống.
        
        Args:
            func: Hàm ràng buộc với chữ ký: func(model, x, y, data)
            name: Tên luật (mặc định lấy theo func.__name__)
            bit: Giá trị bit tùy chọn. Nếu để None, tự động cấp phát bit = 1 << len(self._rules)
            description: Mô tả ý nghĩa của luật
            
        Returns:
            self để hỗ trợ gọi chuỗi (Chaining: registry.append(...).append(...))
        """
        bit_index = len(self._rules) if bit is None else (bit.bit_length() - 1)
        assigned_bit = (1 << bit_index) if bit is None else bit
        rule_name = name or func.__name__

        rule = RegisteredRule(
            bit=assigned_bit,
            bit_index=bit_index,
            name=rule_name,
            func=func,
            description=description
        )
        self._rules.append(rule)
        self._by_name[rule_name] = rule
        self._by_bit[assigned_bit] = rule
        return self

    # Alias tiện dụng
    register = append

    def get_rules(self) -> List[RegisteredRule]:
        """Trả về danh sách toàn bộ các luật đã đăng ký theo thứ tự bit."""
        return list(self._rules)

    def get_rule_by_bit(self, bit: int) -> Optional[RegisteredRule]:
        return self._by_bit.get(bit)

    def get_rule_by_name(self, name: str) -> Optional[RegisteredRule]:
        return self._by_name.get(name)

    def total_mask(self) -> int:
        """Trả về mã bitmask bật toàn bộ các luật đã đăng ký."""
        total = 0
        for r in self._rules:
            total |= r.bit
        return total

    def __len__(self) -> int:
        return len(self._rules)

    def __iter__(self):
        return iter(self._rules)


# =============================================================================
# KHỞI TẠO BỘ ĐĂNG KÝ TOÀN CỤC & NẠP SẴN 8 LUẬT CƠ SỞ THEO THỨ TỰ BIT 0 -> 7
# =============================================================================
REGISTRY = ConstraintRegistry()

REGISTRY.append(
    add_passed_and_uniqueness_constraints,
    name="PASS_AND_UNIQUENESS",
    bit=int(ConstraintBit.PASS_AND_UNIQUENESS),
    description="Môn đã đỗ (P_i=1) không xếp lại; môn chưa đỗ xếp tối đa 1 lần"
)

REGISTRY.append(
    add_course_offering_constraints,
    name="OFFERING_SCHEDULE",
    bit=int(ConstraintBit.OFFERING_SCHEDULE),
    description="Khử biến theo lịch mở môn nhà trường: x_it <= O_it"
)

REGISTRY.append(
    add_credit_load_constraints,
    name="CREDIT_LOAD_LIMITS",
    bit=int(ConstraintBit.CREDIT_LOAD_LIMITS),
    description="Giới hạn sàn và trần tín chỉ học kỳ: C_min <= sum W_i x_it <= C_max"
)

REGISTRY.append(
    add_prerequisite_constraints,
    name="PREREQUISITE_DAG",
    bit=int(ConstraintBit.PREREQUISITE_DAG),
    description="Quan hệ tiên quyết thời gian DAG: x_vt <= sum_{k<t} x_uk"
)

REGISTRY.append(
    add_curriculum_group_constraints,
    name="CURRICULUM_REQUIREMENTS",
    bit=int(ConstraintBit.CURRICULUM_REQUIREMENTS),
    description="Hoàn thành môn bắt buộc và đủ số tín chỉ tự chọn 8 nhóm CTĐT"
)

REGISTRY.append(
    add_mutually_exclusive_constraints,
    name="MUTUALLY_EXCLUSIVE",
    bit=int(ConstraintBit.MUTUALLY_EXCLUSIVE),
    description="Cụm môn thay thế loại trừ lẫn nhau: sum y_i <= 1"
)

REGISTRY.append(
    add_milestone_credit_constraints,
    name="CREDIT_MILESTONES",
    bit=int(ConstraintBit.CREDIT_MILESTONES),
    description="Mốc tích lũy tín chỉ tối thiểu để làm đồ án / thực tập"
)

REGISTRY.append(
    add_contiguous_study_constraints,
    name="CONTIGUOUS_STUDY",
    bit=int(ConstraintBit.CONTIGUOUS_STUDY),
    description="Lộ trình học liên tục, không ngắt quãng giữa chừng"
)

REGISTRY.append(
    add_cohort_schedule_constraints,
    name="COHORT_SCHEDULE",
    bit=int(ConstraintBit.COHORT_SCHEDULE),
    description="Phân định khóa sinh viên & ghim môn đã học vào đúng học kỳ quá khứ"
)

REGISTRY.append(
    add_time_conflict_constraints,
    name="TIME_CONFLICTS",
    bit=int(ConstraintBit.TIME_CONFLICTS),
    description="Tránh trùng lịch học giữa các môn và phạt vi phạm mềm"
)


# =============================================================================
# HÀM WRAPPER TRUNG TÂM: ĐIỀU PHỐI BẬT/TẮT QUA MÃ NHỊ PHÂN
# =============================================================================
def apply_constraints_by_bitmask(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
    mask: Union[int, str, ConstraintBit] = ConstraintBit.ALL_STRICT,
    registry: Optional[ConstraintRegistry] = None,
    **options
) -> List[str]:
    """
    HÀM WRAPPER DUY NHẤT: Bật/tắt các ràng buộc độc lập thông qua bitmask nhị phân.
    
    Quy tắc:
      - Duyệt qua toàn bộ các luật trong registry.
      - Nếu bit tương ứng được bật (mask & rule.bit != 0): Thực thi func(model, x, y, data).
      - Nếu bit không được bật: Mặc định TẮT hoàn toàn, không thực thi.
    """
    reg = registry or REGISTRY
    mask_val = parse_mask(mask)
    applied_rules = []

    # Cập nhật options tùy biến vào data nếu có
    if options:
        data.update(options)

    for rule in reg.get_rules():
        if mask_val & rule.bit:
            rule.func(model, x, y, data)
            applied_rules.append(f"BIT_{rule.bit_index}: {rule.name}")

    return applied_rules
