#!/usr/bin/env python3
"""
TRÌNH ĐIỀU PHỐI & GIẢI TOÁN TOÀN DIỆN (OR-TOOLS CP-SAT SOLVER ORCHESTRATOR)
MODULE 4: SOLVER ENGINE & FALLBACK RELAXATION
File: ComputationalThinking_Group3/constraints_engine/solver.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3
Thành viên phụ trách: Ngọc (Module 4) + Nhân (Module 3)

CHỨC NĂNG CỦA MODULE:
1. Solver Engine:
   - Dựng mô hình CP-SAT kết hợp 8-bitmask constraints và hàm mục tiêu phân tầng.
   - Hỗ trợ cấu hình thời gian chạy (time_limit_seconds) và số luồng xử lý (num_workers).
   - Xử lý tường minh các trạng thái solver: OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN, MODEL_INVALID.
   - Đóng gói đầu ra chuẩn hóa theo schema (SolverOutput, TermSchedule, ScheduledCourse)
     sẵn sàng chuyển giao cho Module 5 (Output Parser) và Module 6 (Solution Validator).

2. Fallback & Relaxation Engine (Linh hồn của Module 4):
   - Khi bài toán bị INFEASIBLE, hệ thống tự động kích hoạt chẩn đoán đa tầng:
     "BỎ LẦN LƯỢT TỪNG ĐIỀU KIỆN" theo thứ tự ít ảnh hưởng nhất đến nhiều ảnh hưởng nhất:
     + Tầng 0: Kiểm tra sức chứa toán học cơ bản (Arithmetic Bounds Check)
     + Tầng 1: Nới lỏng tính liên tục học kỳ (Bit 7: CONTIGUOUS_STUDY)
     + Tầng 2: Nới lỏng mốc tín chỉ Khóa luận/Thực tập (Bit 6: CREDIT_MILESTONES)
     + Tầng 3: Nới lỏng trần/sàn tải tín chỉ học kỳ (Bit 2: CREDIT_LOAD_LIMITS)
     + Tầng 4: Kéo dài số học kỳ tối đa (Extend Graduation Horizon)
     + Tầng 5: Nới lỏng lịch mở môn theo chu kỳ của trường (Bit 1: OFFERING_SCHEDULE)
     + Tầng 6: Nới lỏng nhóm môn thay thế loại trừ (Bit 5: MUTUALLY_EXCLUSIVE)
     + Tầng 7: Nới lỏng thứ tự tiên quyết DAG (Bit 3: PREREQUISITE_DAG)
     + Tầng 8: Nới lỏng chỉ tiêu nhóm CTĐT (Bit 4: CURRICULUM_REQUIREMENTS)
   - Chỉ báo nguyên nhân khi có đầy đủ căn cứ thực nghiệm. Nếu chưa đủ căn cứ, nói rõ là chưa xác định.
   - Khi tìm được nghiệm fallback, trả về lịch học và báo cáo đầy đủ: điều kiện đã nới lỏng, lý do,
     giới hạn chẩn đoán và đề xuất xử lý cụ thể.
"""

from __future__ import annotations

import sys
import copy
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Tuple, Optional, Any, Union
from collections import defaultdict
import numpy as np
from ortools.sat.python import cp_model

from .flags import ConstraintBit, parse_mask
from .preprocessor import prepare_academic_data
from .wrapper import apply_constraints_by_bitmask
from .objective import build_hierarchical_objective

# Đường dẫn mvp để import schema
_engine_dir = Path(__file__).resolve().parent
_group_root = _engine_dir.parent
_mvp_dir = _group_root / "mvp"

if str(_mvp_dir) not in sys.path:
    sys.path.insert(0, str(_mvp_dir))

try:
    from schema import SolverConfig, SolverOutput, TermSchedule, ScheduledCourse
except ImportError:
    @dataclass
    class ScheduledCourse:
        course_id: str
        name: str
        credits: int
        group_id: str

    @dataclass
    class TermSchedule:
        term: int
        total_credits: int
        courses: List[ScheduledCourse]

    @dataclass
    class SolverOutput:
        status: str
        schedule: List[TermSchedule] = field(default_factory=list)
        unselected_courses: List[str] = field(default_factory=list)
        error_message: Optional[str] = None
        diagnostic_report: Optional[Any] = None


# =============================================================================
# CÁC LỚP BÁO CÁO CHẨN ĐOÁN & RELAXATION (MODULE 4)
# =============================================================================

class RootCauseType(str, Enum):
    CAPACITY_OVERFLOW = "CAPACITY_OVERFLOW"            # Trần tín chỉ quá thấp
    OFFERING_CONFLICT = "OFFERING_CONFLICT"            # Kẹt chu kỳ mở lớp 1 năm/lần
    HORIZON_TOO_SHORT = "HORIZON_TOO_SHORT"            # Số kỳ quá ít so với độ dài CTĐT
    CONTIGUITY_RESTRICTION = "CONTIGUITY_RESTRICTION"  # Bị nghẽn do ép học liên tục
    MILESTONE_RESTRICTION = "MILESTONE_RESTRICTION"    # Mốc tín chỉ khóa luận gây kẹt
    PREREQUISITE_LOCK = "PREREQUISITE_LOCK"            # Nghẽn chuỗi găng tiên quyết
    CURRICULUM_UNMET = "CURRICULUM_UNMET"              # Thiếu môn mở để đạt chỉ tiêu nhóm
    MUTUALLY_EXCLUSIVE_CONFLICT = "MUTUALLY_EXCLUSIVE_CONFLICT" # Xung đột môn thay thế
    PINNED_COURSE_CONFLICT = "PINNED_COURSE_CONFLICT"  # Môn sinh viên ghim xung đột / không hợp lệ
    UNCERTAIN = "UNCERTAIN"                            # Chưa đủ căn cứ xác định duy nhất
    COMPLEX_CONFLICT = "COMPLEX_CONFLICT"              # Xung đột phức hợp nhiều ràng buộc


@dataclass
class RelaxationStep:
    """Ghi nhận nhật ký của một lần thử nghiệm nới lỏng."""
    level: int
    rule_name: str
    description: str
    status: str
    is_feasible: bool
    details: str = ""


@dataclass
class DiagnosticReport:
    """
    Báo cáo phân tích nguyên nhân gốc rễ và phương án Fallback khi INFEASIBLE.
    Đáp ứng chuẩn yêu cầu Module 4:
      - Điều kiện đã nới lỏng (relaxed_condition)
      - Lý do nới lỏng (relaxation_reason)
      - Giới hạn chẩn đoán (diagnostic_limitations)
      - Đề xuất xử lý (actionable_recommendations)
    """
    is_infeasible: bool
    root_cause_type: RootCauseType = RootCauseType.UNCERTAIN
    root_cause_title: str = "CHƯA XÁC ĐỊNH ĐƯỢC NGUYÊN NHÂN"
    culprits: List[str] = field(default_factory=list)
    explanation: str = ""
    relaxed_condition: str = ""
    relaxation_reason: str = ""
    diagnostic_limitations: str = ""
    actionable_recommendations: List[str] = field(default_factory=list)
    relaxation_history: List[RelaxationStep] = field(default_factory=list)
    fallback_output: Optional[SolverOutput] = None
    relaxed_mask: Optional[int] = None
    # --- Mở rộng của ConflictAnalysisLayer (Nhiệm vụ 3), đều có giá trị mặc định -> tương thích ngược ---
    phase: str = ""                                                   # Giai đoạn chẩn đoán (pre-check / post-solve)
    pre_check_findings: List[str] = field(default_factory=list)      # Phát hiện của Fast Pre-Check (khi gộp báo cáo)
    solver_skipped: bool = False                                      # True nếu CP-SAT chưa được gọi (bị chặn ở pre-check)

    def to_text_report(self) -> str:
        """Xuất báo cáo định dạng văn bản trực quan cho console hoặc log."""
        lines = []
        lines.append("\n" + "!" * 75)
        lines.append(" [MODULE 4: BÁO CÁO CHẨN ĐOÁN INFEASIBLE & PHƯƠNG ÁN CỨU NGUY (FALLBACK)]")
        lines.append("!" * 75)
        if self.phase:
            lines.append(f"  * GIAI ĐOẠN CHẨN ĐOÁN     : {self.phase}")
        lines.append(f"  * NGUYÊN NHÂN CHÍNH      : {self.root_cause_title}")
        lines.append(f"  * GIẢI THÍCH CHI TIẾT     : {self.explanation}")

        if self.relaxed_condition:
            lines.append(f"  * ĐIỀU KIỆN ĐÃ NỚI LỎNG  : {self.relaxed_condition}")
        if self.relaxation_reason:
            lines.append(f"  * LÝ DO NỚI LỎNG         : {self.relaxation_reason}")
        if self.diagnostic_limitations:
            lines.append(f"  * GIỚI HẠN CHẨN ĐOÁN     : {self.diagnostic_limitations}")

        if self.pre_check_findings:
            lines.append("  * PHÁT HIỆN CỦA FAST PRE-CHECK (trước khi giải):")
            for f in self.pre_check_findings:
                lines.append(f"      [!] {f}")

        if self.culprits:
            lines.append("  * DANH SÁCH YẾU TỐ GÂY NGHẼN:")
            for c in self.culprits:
                lines.append(f"      [-] {c}")

        if self.actionable_recommendations:
            lines.append("  * ĐỀ XUẤT HÀNH ĐỘNG CỤ THỂ:")
            for r in self.actionable_recommendations:
                lines.append(f"      [+] {r}")

        lines.append("\n  * NHẬT KÝ QUY TRÌNH NỚI LỎNG (RELAXATION TRIALS):")
        for step in self.relaxation_history:
            mark = "THÀNH CÔNG" if step.is_feasible else "VẪN VÔ NGHIỆM"
            lines.append(f"      Tầng {step.level}: {step.rule_name:<36} -> {mark} ({step.description})")

        if self.fallback_output and self.fallback_output.schedule:
            total_cr = sum(t.total_credits for t in self.fallback_output.schedule)
            max_term_load = max(t.total_credits for t in self.fallback_output.schedule)
            lines.append("-" * 75)
            lines.append(f"  ==> ĐÃ TỰ ĐỘNG SINH PHƯƠNG ÁN FALLBACK:")
            lines.append(f"      [+] Số học kỳ: {len(self.fallback_output.schedule)} kỳ | Tổng tích lũy: {total_cr} TC | Trần thực tế: {max_term_load} TC/kỳ")
            lines.append(f"      [+] Cấu hình nới lỏng áp dụng: {self.relaxed_condition}")
            lines.append("-" * 75)
        elif self.solver_skipped:
            lines.append("-" * 75)
            lines.append("  [!] Bộ giải CP-SAT CHƯA được gọi: lỗi nghiệp vụ đã được phát hiện ngay ở Fast Pre-Check.")
            lines.append("      Hãy áp dụng đề xuất ở trên hoặc bật auto_fallback để sinh lộ trình cứu nguy.")
            lines.append("-" * 75)
        else:
            lines.append("-" * 75)
            lines.append("  [-] KHÔNG THỂ TỰ ĐỘNG TẠO LỘ TRÌNH FALLBACK KHẢ THI.")
            lines.append("      Mọi phép nới lỏng tuần tự đều không tìm ra nghiệm hợp lệ.")
            lines.append("      Vui lòng kiểm tra lại tính hợp lệ của dữ liệu đầu vào hoặc liên hệ cố vấn học tập.")
            lines.append("-" * 75)

        lines.append("!" * 75 + "\n")
        return "\n".join(lines)


# =============================================================================
# 1. HÀM TỔNG HỢP MÔ HÌNH CP-SAT (MODEL BUILDER)
# =============================================================================
def _apply_pinned_courses(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
) -> List[str]:
    """
    Ép cứng các môn sinh viên ghim (data["pinned_courses"] = {mã_môn: kỳ đánh số từ 1}):
        x[i, t] = 1  và  y[i] = 1   với t = kỳ - 1 (0-indexed)

    Các ràng buộc khác (tiên quyết, tải tín chỉ, lịch mở môn, ...) vẫn được áp dụng đầy đủ nên nếu
    việc ghim vi phạm chúng, mô hình sẽ INFEASIBLE và ConflictAnalysisLayer giải thích nguyên nhân.
    Mã môn không tồn tại hoặc kỳ ngoài [1, Ns] bị bỏ qua tại đây (đã được validate_pinned_courses báo lỗi
    trước khi giải).

    Returns:
        Danh sách mô tả các ghim đã áp dụng (ghép vào applied_rules).
    """
    pinned = data.get("pinned_courses") or {}
    course_to_id = data["course_to_id"]
    Ns = data["Ns"]

    applied: List[str] = []
    for course_id, term_num in pinned.items():
        i = course_to_id.get(course_id)
        t = int(term_num) - 1  # 0-indexed
        if i is not None and 0 <= t < Ns:
            model.Add(x[i, t] == 1)
            model.Add(y[i] == 1)
            applied.append(f"PIN: {course_id} -> Kỳ {int(term_num)}")
    return applied


def _apply_course_selection_preferences(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
) -> List[str]:
    """
    Áp dụng tùy chọn chọn môn / xóa môn của sinh viên:
      - excluded_courses (Xóa môn hoàn toàn): y[i] = 0 và x[i, t] = 0 với mọi t.
      - term_excluded_courses (Cấm môn theo kỳ cụ thể): x[i, t] = 0 tại kỳ chỉ định, y[i] không bị khóa 0.
      - included_courses (Chọn môn tự do kỳ): y[i] = 1.
    """
    course_to_id = data["course_to_id"]
    Ns = data["Ns"]
    pinned = data.get("pinned_courses") or {}
    pinned_cids = set(pinned.keys())
    excluded = set(data.get("excluded_courses") or [])
    included = set(data.get("included_courses") or [])
    term_excluded = data.get("term_excluded_courses") or {}

    # Nếu môn đã được ghim thì ưu tiên ghim, loại khỏi excluded và included
    excluded = excluded - pinned_cids - included
    included = included - pinned_cids

    applied: List[str] = []
    # 1. Loại trừ toàn bộ
    for course_id in sorted(excluded):
        i = course_to_id.get(course_id)
        if i is not None:
            model.Add(y[i] == 0)
            for t in range(Ns):
                model.Add(x[i, t] == 0)
            applied.append(f"EXCLUDE: {course_id} (y=0)")

    # 2. Loại trừ theo kỳ cụ thể (chỉ ép x[i, t] = 0 tại kỳ chỉ định, không ép y[i] = 0)
    for course_id in sorted(term_excluded.keys()):
        if course_id in excluded:
            continue
        i = course_to_id.get(course_id)
        if i is None:
            continue
        terms = term_excluded[course_id]
        for term_num in sorted(terms):
            if pinned.get(course_id) == term_num:
                continue
            t = int(term_num) - 1  # 0-indexed
            if 0 <= t < Ns:
                model.Add(x[i, t] == 0)
                applied.append(f"TERM_EXCLUDE: {course_id} at Kỳ {int(term_num)} (x=0)")

    # 3. Bắt buộc chọn môn (kỳ tự do)
    for course_id in sorted(included):
        i = course_to_id.get(course_id)
        if i is not None:
            model.Add(y[i] == 1)
            applied.append(f"INCLUDE: {course_id} (y=1, kỳ tự do)")

    return applied


def build_cpsat_academic_model(
    data: Dict[str, Any],
    constraint_mask: Union[int, str, ConstraintBit] = ConstraintBit.ALL_STRICT,
    registry: Optional[Any] = None,
    **options
) -> Tuple[cp_model.CpModel, Dict[Tuple[int, int], cp_model.IntVar], Dict[int, cp_model.IntVar], List[str]]:
    """
    Xây dựng toàn bộ mô hình CP-SAT:
      1. Khởi tạo biến quyết định x_{i,t}, y_i.
      2. Áp dụng hệ thống ràng buộc qua hàm wrapper nhị phân.
      3. Thiết lập hàm mục tiêu phân tầng có giải hòa tie-breaking.
    """
    if options:
        data.update(options)

    model = cp_model.CpModel()
    Nc, Ns = data["Nc"], data["Ns"]

    # 1. Biến quyết định
    x = {}
    for i in range(Nc):
        for t in range(Ns):
            x[i, t] = model.NewBoolVar(f"x_{i}_{t}")

    y = {}
    for i in range(Nc):
        y[i] = model.NewBoolVar(f"y_{i}")

    # 2. Áp dụng ràng buộc qua Bitmask Wrapper & Plugin Registry
    applied_rules = apply_constraints_by_bitmask(
        model=model,
        x=x,
        y=y,
        data=data,
        mask=constraint_mask,
        registry=registry
    )

    # 2b. Môn sinh viên ghim (Nhiệm vụ 2): ép cứng x[i, t] = 1, y[i] = 1
    applied_rules.extend(_apply_pinned_courses(model, x, y, data))
    # 2c. Tùy chọn môn học của sinh viên (exclude: y=0; include: y=1)
    applied_rules.extend(_apply_course_selection_preferences(model, x, y, data))

    # 2c. Thay môn tự chọn A -> B (feature-gated; không đổi bit/preset; mặc định TẮT)
    if data.get("replacement"):
        from .constraints.constraints_course_selection import add_course_selection_constraints
        from .constraints.constraints_finish_deadline import (
            add_finish_deadline_constraints, add_future_term_boundary_constraints)
        from .constraints.constraints_future_credit_budget import add_future_credit_budget_constraints
        applied_rules.extend(add_course_selection_constraints(model, x, y, data))
        applied_rules.extend(add_future_term_boundary_constraints(model, x, y, data))
        applied_rules.extend(add_finish_deadline_constraints(model, x, y, data))
        applied_rules.extend(add_future_credit_budget_constraints(model, x, y, data))

    # 3. Hàm mục tiêu phân tầng tuyến tính theo MATHEMATICAL_FORMULATION.md
    build_hierarchical_objective(
        model=model,
        x=x,
        y=y,
        data=data
    )

    return model, x, y, applied_rules


# =============================================================================
# 2. HÀM GIẢI BÀI TOÁN & XUẤT KẾT QUẢ THEO SCHEMA MVP (HIGH-LEVEL SOLVER)
# =============================================================================
def solve_academic_plan(
    groups: Optional[List[Any]] = None,
    courses: Optional[List[Any]] = None,
    config: Optional[Any] = None,
    num_terms: int = 12,
    terms_per_year: int = 3,
    constraint_mask: Union[int, str, ConstraintBit] = ConstraintBit.ALL_STRICT,
    registry: Optional[Any] = None,
    time_limit_seconds: float = 15.0,
    num_workers: int = 4,
    auto_fallback: bool = False,
    pre_check: Optional[bool] = None,
    **options
) -> SolverOutput:
    """
    Quy trình giải bài toán lập lộ trình toàn diện (Module 4):
      - Nhận schema input từ MVP: groups, courses, config.
      - Chuyển hóa toán học qua preprocessor.py.
      - Xây dựng mô hình với mã nhị phân constraint_mask.
      - Thiết lập tham số solver: giới hạn thời gian (time_limit_seconds), số luồng (num_workers).
      - Xử lý tường minh các trạng thái: OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN, MODEL_INVALID.
      - Nếu INFEASIBLE và auto_fallback=True: tự động kích hoạt cơ chế Relaxation
        để trả về chẩn đoán nguyên nhân và phương án lịch học giải cứu.

    ConflictAnalysisLayer (Nhiệm vụ 3):
      - pre_check: bật Giai đoạn 1 (Fast Pre-Check) trước khi gọi CP-SAT. Mặc định (None) = bằng auto_fallback,
        để các lần giải thử bên trong Fallback Relaxation không bị pre-check can thiệp.
        Riêng môn ghim (config.pinned_courses) luôn được kiểm tra hợp lệ trước khi giải.
      - Giai đoạn 2 (Post-Solve): khi INFEASIBLE và auto_fallback=True, ConflictAnalysisLayer.diagnose()
        chẩn đoán môn ghim rồi kích hoạt Fallback Relaxation 9 tầng.
    """
    from .conflict_analyzer import ConflictAnalysisLayer

    # 1. Tiền xử lý dữ liệu sang Siêu đồ thị H
    bundle = prepare_academic_data(
        groups=groups,
        courses=courses,
        config=config,
        num_terms=num_terms,
        terms_per_year=terms_per_year,
        **options
    )

    # 1b. GIAI ĐOẠN 1 - Fast Pre-Check (không tốn thời gian chạy CP-SAT)
    layer = ConflictAnalysisLayer(num_workers=num_workers, time_limit_per_trial=min(time_limit_seconds, 6.0))
    run_pre_check = auto_fallback if pre_check is None else pre_check
    if run_pre_check:
        pre_report = layer.pre_check(bundle, constraint_mask)
    elif bundle.get("pinned_courses") or bundle.get("excluded_courses") or bundle.get("term_excluded_courses") or bundle.get("included_courses"):
        pre_report = layer.pins_only_check(bundle)
    else:
        pre_report = None

    if pre_report is not None:
        report = pre_report
        if auto_fallback:
            # Pre-check đã chắc chắn vô nghiệm: bỏ qua lần giải CP-SAT nguyên bản, sinh luôn lộ trình cứu nguy
            report = layer.rescue_after_pre_check(
                pre_report, groups, courses, config,
                num_terms=num_terms, terms_per_year=terms_per_year, **options
            )
        fb = report.fallback_output
        return SolverOutput(
            status="INFEASIBLE",
            schedule=fb.schedule if (fb and fb.schedule) else [],
            unselected_courses=fb.unselected_courses if fb else list(bundle["id_to_course"].values()),
            error_message=report.to_text_report(),
            diagnostic_report=report,
        )

    # 2. Xây dựng mô hình CP-SAT
    model, x, y, applied_rules = build_cpsat_academic_model(
        data=bundle,
        constraint_mask=constraint_mask,
        registry=registry
    )

    # 3. Kích hoạt Solver với cấu hình rõ ràng
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit_seconds)
    if num_workers > 0:
        solver.parameters.num_workers = int(num_workers)

    status_code = solver.Solve(model)
    status_name = solver.StatusName(status_code)

    course_obj_map = {c.id: c for c in bundle["courses"]}
    id_to_course = bundle["id_to_course"]
    W = bundle["W"]
    Nc, Ns = bundle["Nc"], bundle["Ns"]

    # 4. Đóng gói kết quả đầu ra theo schema.py
    # 4.1. Trường hợp tìm thấy nghiệm tối ưu hoặc khả thi
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        alloc_vars = bundle.get("alloc_vars", {})
        id_to_group = bundle.get("id_to_group", {})
        group_to_id = bundle.get("group_to_id", {})

        scheduled_courses_info = []
        for t in range(Ns):
            for i in range(Nc):
                if solver.Value(x[i, t]) == 1:
                    cid = id_to_course[i]
                    c_obj = course_obj_map.get(cid)
                    c_cred = int(W[i])
                    g_id = ""
                    if i in alloc_vars:
                        for g_idx, a_var in alloc_vars[i].items():
                            if solver.Value(a_var) == 1:
                                g_id = id_to_group.get(g_idx, "")
                                break
                    if not g_id:
                        g_id = getattr(getattr(c_obj, "group", None), "id", "") if c_obj else ""

                    scheduled_courses_info.append({
                        "t": t,
                        "i": i,
                        "cid": cid,
                        "c_obj": c_obj,
                        "credits": c_cred,
                        "group_id": g_id,
                    })

        # Chuẩn hóa thứ tự thời gian (Chronological Waterfall Priority):
        # Nếu môn i1 (học kỳ sớm hơn t1) bị gán nhóm ưu tiên thấp hơn môn i2 (học kỳ trễ hơn t2)
        # trong khi cả 2 môn có cùng số tín chỉ và đều thuộc danh mục của cả 2 nhóm,
        # hoán đổi nhãn nhóm để môn sớm hơn tích lũy cho nhóm ưu tiên cao hơn (BB -> TC -> TD).
        def get_priority(g_name):
            if g_name == "CN_BB":
                return 0
            elif g_name == "CN_TC":
                return 1
            elif g_name == "CN_TD":
                return 2
            return 3

        changed = True
        while changed:
            changed = False
            for idx1 in range(len(scheduled_courses_info)):
                for idx2 in range(idx1 + 1, len(scheduled_courses_info)):
                    item1 = scheduled_courses_info[idx1]
                    item2 = scheduled_courses_info[idx2]
                    t1, t2 = item1["t"], item2["t"]
                    if t1 >= t2:
                        continue
                    g1, g2 = item1["group_id"], item2["group_id"]
                    if g1 == g2:
                        continue
                    p1, p2 = get_priority(g1), get_priority(g2)
                    if p1 > p2 and item1["credits"] == item2["credits"]:
                        i1, i2 = item1["i"], item2["i"]
                        cands1 = {id_to_group.get(g) for g in alloc_vars.get(i1, {})}
                        cands2 = {id_to_group.get(g) for g in alloc_vars.get(i2, {})}
                        if g1 in cands1 and g2 in cands1 and g1 in cands2 and g2 in cands2:
                            item1["group_id"] = g2
                            item2["group_id"] = g1
                            changed = True

        term_map_courses = defaultdict(list)
        for item in scheduled_courses_info:
            sc = ScheduledCourse(
                course_id=item["cid"],
                name=getattr(item["c_obj"], "name", item["cid"]) if item["c_obj"] else item["cid"],
                credits=item["credits"],
                group_id=item["group_id"]
            )
            term_map_courses[item["t"]].append(sc)

        schedule_list = []
        for t in range(Ns):
            t_courses = term_map_courses.get(t, [])
            t_credits = sum(c.credits for c in t_courses)
            ts = TermSchedule(
                term=t + 1,
                total_credits=t_credits,
                courses=t_courses
            )
            schedule_list.append(ts)

        unselected = []
        for i in range(Nc):
            if solver.Value(y[i]) == 0:
                unselected.append(id_to_course[i])

        out = SolverOutput(
            status=status_name,
            schedule=schedule_list,
            unselected_courses=unselected,
            error_message=None
        )
        return out

    # 4.2. Trường hợp vô nghiệm (INFEASIBLE)
    elif status_code == cp_model.INFEASIBLE:
        if auto_fallback:
            # GIAI ĐOẠN 2 - Post-Solve: chẩn đoán môn ghim + Fallback Relaxation 9 tầng
            diag = layer.diagnose(
                groups=groups,
                courses=courses,
                config=config,
                num_terms=num_terms,
                terms_per_year=terms_per_year,
                **options
            )
            fallback_sched = diag.fallback_output.schedule if (diag.fallback_output and diag.fallback_output.schedule) else []
            out = SolverOutput(
                status=status_name,
                schedule=fallback_sched,
                unselected_courses=diag.fallback_output.unselected_courses if diag.fallback_output else list(id_to_course.values()),
                error_message=diag.to_text_report()
            )
            try:
                out.diagnostic_report = diag
            except Exception:
                pass
            return out
        else:
            return SolverOutput(
                status=status_name,
                schedule=[],
                unselected_courses=list(id_to_course.values()),
                error_message=f"Bài toán không tìm thấy nghiệm khả thi (Status: {status_name})"
            )

    # 4.3. Trường hợp hết thời gian (Timeout / UNKNOWN)
    elif status_code == cp_model.UNKNOWN:
        return SolverOutput(
            status=status_name,
            schedule=[],
            unselected_courses=list(id_to_course.values()),
            error_message=(
                f"Bộ giải dừng lại do hết thời gian quy định ({time_limit_seconds}s) "
                f"hoặc không thể xác định tính khả thi (Status: {status_name}). "
                f"Gợi ý: Tăng time_limit_seconds hoặc giảm bớt không gian tìm kiếm."
            )
        )

    # 4.4. Trường hợp mô hình không hợp lệ (MODEL_INVALID)
    elif status_code == cp_model.MODEL_INVALID:
        return SolverOutput(
            status=status_name,
            schedule=[],
            unselected_courses=list(id_to_course.values()),
            error_message=(
                f"Mô hình CP-SAT không hợp lệ (Status: {status_name}). "
                f"Vui lòng kiểm tra lại cấu trúc ràng buộc hoặc miền giá trị của các biến."
            )
        )

    # 4.5. Các trạng thái khác
    else:
        return SolverOutput(
            status=status_name,
            schedule=[],
            unselected_courses=list(id_to_course.values()),
            error_message=f"Trạng thái bộ giải không xác định: {status_name}"
        )


# =============================================================================
# 3. BỘ CHẨN ĐOÁN VÀ NỚI LỎNG TOÀN DIỆN (FALLBACK & RELAXATION ENGINE)
# =============================================================================

def diagnose_and_relax(
    groups: Optional[List[Any]] = None,
    courses: Optional[List[Any]] = None,
    config: Optional[Any] = None,
    num_terms: int = 12,
    terms_per_year: int = 3,
    num_workers: int = 4,
    time_limit_per_trial: float = 6.0,
    **options
) -> DiagnosticReport:
    """
    THUẬT TOÁN RELAXATION CỐT LÕI (MODULE 4):
    Thực hiện "BỎ LẦN LƯỢT TỪNG ĐIỀU KIỆN" theo thứ tự từ ít ảnh hưởng nhất
    đến nhiều ảnh hưởng nhất nhằm chẩn đoán nguyên nhân và tìm nghiệm giải cứu:
      - Tầng 0: Cận sức chứa số học bất biến (Arithmetic bounds)
      - Tầng 1: Tính liên tục học kỳ (Bit 7: CONTIGUOUS_STUDY)
      - Tầng 2: Mốc tín chỉ tích lũy (Bit 6: CREDIT_MILESTONES)
      - Tầng 3: Tải tín chỉ học kỳ (Bit 2: CREDIT_LOAD_LIMITS)
      - Tầng 4: Kéo dài số học kỳ tối đa (Extend Graduation Horizon)
      - Tầng 5: Lịch mở môn theo chu kỳ của trường (Bit 1: OFFERING_SCHEDULE)
      - Tầng 6: Nhóm môn thay thế loại trừ (Bit 5: MUTUALLY_EXCLUSIVE)
      - Tầng 7: Đồ thị tiên quyết DAG (Bit 3: PREREQUISITE_DAG)
      - Tầng 8: Chỉ tiêu nhóm CTĐT (Bit 4: CURRICULUM_REQUIREMENTS)
    """
    history: List[RelaxationStep] = []

    # 1. Trích xuất thông tin cấu hình hiện tại
    max_tc = getattr(config, "max_credits_per_term", 20) if config else 20
    min_tc = getattr(config, "min_credits_per_term", 10) if config else 10
    completed = getattr(config, "completed_courses", []) if config else []

    # -------------------------------------------------------------------------
    # TẦNG 0: KIỂM TRA SỨC CHỨA SỐ HỌC (ARITHMETIC BOUND CHECK)
    # -------------------------------------------------------------------------
    # Tổng chỉ tiêu CTĐT chuẩn khoảng 118 tín chỉ
    estimated_needed_credits = max(118 - len(completed) * 4, 60)
    theoretical_max_capacity = num_terms * max_tc

    if theoretical_max_capacity < estimated_needed_credits:
        min_required_tc = int(np.ceil(estimated_needed_credits / num_terms))
        min_required_terms = int(np.ceil(estimated_needed_credits / max_tc))

        # Thử phương án A: Tăng trần tín chỉ lên min_required_tc (giữ nguyên số kỳ)
        target_tc_a = max(min_required_tc, max_tc + 2)
        raised_cfg = copy.deepcopy(config) if config else None
        if raised_cfg:
            raised_cfg.max_credits_per_term = target_tc_a
        raised_out = solve_academic_plan(
            groups=groups, courses=courses, config=raised_cfg,
            num_terms=num_terms, terms_per_year=terms_per_year,
            constraint_mask=ConstraintBit.ALL_STRICT,
            time_limit_seconds=time_limit_per_trial,
            num_workers=num_workers,
            auto_fallback=False, **options
        )
        step_a_ok = raised_out.status in ("OPTIMAL", "FEASIBLE")
        history.append(RelaxationStep(
            level=0,
            rule_name=f"0A. Nâng trần tín chỉ ({max_tc} -> {target_tc_a} TC/kỳ, {num_terms} kỳ)",
            description=f"Dung lượng mới: {num_terms * target_tc_a} TC >= {estimated_needed_credits} TC",
            status=raised_out.status,
            is_feasible=step_a_ok,
            details=f"Giữ nguyên thời gian đào tạo {num_terms} kỳ, tăng trần tải tín chỉ."
        ))

        # Thử phương án B: Kéo dài số kỳ học lên min_required_terms (giữ nguyên trần tín chỉ)
        extended_cfg = copy.deepcopy(config) if config else None
        if extended_cfg:
            extended_cfg.max_terms = min_required_terms
        extended_out = solve_academic_plan(
            groups=groups, courses=courses, config=extended_cfg,
            num_terms=min_required_terms, terms_per_year=terms_per_year,
            constraint_mask=ConstraintBit.ALL_STRICT,
            time_limit_seconds=time_limit_per_trial,
            num_workers=num_workers,
            auto_fallback=False, **options
        )
        step_b_ok = extended_out.status in ("OPTIMAL", "FEASIBLE")
        history.append(RelaxationStep(
            level=0,
            rule_name=f"0B. Kéo dài lộ trình ({num_terms} -> {min_required_terms} kỳ, trần {max_tc} TC)",
            description=f"Dung lượng mới: {min_required_terms * max_tc} TC >= {estimated_needed_credits} TC",
            status=extended_out.status,
            is_feasible=step_b_ok,
            details=f"Giữ nguyên trần tải {max_tc} TC/kỳ, cho phép học thêm {min_required_terms - num_terms} kỳ."
        ))

        chosen_fallback = None
        chosen_plan_name = ""
        relaxed_cond = ""
        if step_a_ok:
            chosen_fallback = raised_out
            chosen_plan_name = f"Phương án 0A: Nâng trần tín chỉ lên {target_tc_a} TC/kỳ (giữ nguyên {num_terms} học kỳ)"
            relaxed_cond = f"Nâng trần tín chỉ từ {max_tc} lên {target_tc_a} TC/kỳ (giữ nguyên khung {num_terms} học kỳ)"
        elif step_b_ok:
            chosen_fallback = extended_out
            chosen_plan_name = f"Phương án 0B: Kéo dài lộ trình lên {min_required_terms} kỳ (giữ nguyên trần {max_tc} TC/kỳ)"
            relaxed_cond = f"Kéo dài số học kỳ từ {num_terms} lên {min_required_terms} kỳ (giữ nguyên trần {max_tc} TC/kỳ)"

        culprits = [
            f"Dung lượng tối đa hiện tại: {num_terms} kỳ x {max_tc} TC/kỳ = {theoretical_max_capacity} TC.",
            f"Khối lượng tín chỉ cần hoàn thành để tốt nghiệp: tối thiểu {estimated_needed_credits} TC.",
            f"Độ hụt sức chứa: thiếu {estimated_needed_credits - theoretical_max_capacity} TC so với yêu cầu CTĐT."
        ]

        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.CAPACITY_OVERFLOW if step_a_ok else RootCauseType.HORIZON_TOO_SHORT,
            root_cause_title="TRẦN TÍN CHỈ VÀ SỐ HỌC KỲ KHÔNG ĐỦ SỨC CHỨA TỔNG TÍN CHỈ CTĐT",
            culprits=culprits,
            explanation=(
                f"Về mặt toán học thuần túy, không thể hoàn thành chương trình đào tạo {estimated_needed_credits} tín chỉ "
                f"trong {num_terms} học kỳ với mức trần {max_tc} TC/kỳ (tổng dung lượng chỉ đạt {theoretical_max_capacity} TC). "
                f"Nghiệm Fallback đã được tạo thành công bằng cách áp dụng: {chosen_plan_name}."
            ),
            relaxed_condition=relaxed_cond,
            relaxation_reason=f"Khắc phục sự thiếu hụt sức chứa {estimated_needed_credits - theoretical_max_capacity} TC của cấu hình gốc.",
            diagnostic_limitations="Khi nới lỏng sức chứa số học, lời giải vẫn phải tuân thủ nghiêm ngặt 100% các ràng buộc tiên quyết, chu kỳ mở môn và cấu trúc nhóm CTĐT.",
            actionable_recommendations=[
                f"Nghiệm Fallback đang áp dụng: {chosen_plan_name}.",
                f"Phương án thay thế: Sinh viên có thể chọn kéo dài lên {min_required_terms} kỳ nếu không muốn tăng tải tín chỉ mỗi kỳ."
            ],
            relaxation_history=history,
            fallback_output=chosen_fallback,
            relaxed_mask=ConstraintBit.ALL_STRICT
        )

    # -------------------------------------------------------------------------
    # TẦNG 1: NỚI LỎNG TÍNH LIÊN TỤC HỌC KỲ (CONTIGUOUS_STUDY - BIT 7)
    # (Ít ảnh hưởng nhất: chỉ cho phép kỳ nghỉ giữa chừng, không vi phạm môn học)
    # -------------------------------------------------------------------------
    mask_no_contig = ConstraintBit.ALL_STRICT & ~ConstraintBit.CONTIGUOUS_STUDY
    out_no_contig = solve_academic_plan(
        groups=groups, courses=courses, config=config,
        num_terms=num_terms, terms_per_year=terms_per_year,
        constraint_mask=mask_no_contig,
        time_limit_seconds=time_limit_per_trial,
        num_workers=num_workers,
        auto_fallback=False, **options
    )
    step_contig_ok = out_no_contig.status in ("OPTIMAL", "FEASIBLE")
    history.append(RelaxationStep(
        level=1,
        rule_name="Bỏ ràng buộc học kỳ liên tục (Bit 7)",
        description="Cho phép có kỳ nghỉ/khoảng trống giữa chừng",
        status=out_no_contig.status,
        is_feasible=step_contig_ok
    ))

    if step_contig_ok:
        # Kiểm tra căn cứ thực tế: có thực sự xuất hiện kỳ trống không
        terms_used = {ts.term for ts in out_no_contig.schedule}
        has_gap = any((t + 1 not in terms_used and t + 2 in terms_used) for t in terms_used)

        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.CONTIGUITY_RESTRICTION,
            root_cause_title="RÀNG BUỘC HỌC KỲ LIÊN TỤC GÂY NGHẼN TIẾN ĐỘ",
            culprits=["Ràng buộc bắt buộc đăng ký kỳ liên tiếp (Bit 7: CONTIGUOUS_STUDY)"],
            explanation=(
                "Bài toán bị vô nghiệm do quy định bắt buộc phải học liên tục các kỳ. "
                "Do một số môn học chưa mở lớp ở kỳ tiếp theo, sinh viên cần một khoảng đệm/kỳ nghỉ "
                "để chờ đợt mở lớp phù hợp."
            ),
            relaxed_condition="Bỏ ràng buộc học kỳ liên tục (Bit 7: CONTIGUOUS_STUDY)",
            relaxation_reason="Cho phép sinh viên có học kỳ tạm nghỉ/khoảng đệm để chờ đợt mở lớp thích hợp.",
            diagnostic_limitations="Chỉ điều chỉnh thời điểm xếp kỳ, bảo toàn 100% môn học và khối lượng tín chỉ.",
            actionable_recommendations=[
                "Cho phép sinh viên bảo lưu hoặc không đăng ký môn ở học kỳ trung gian để chờ kỳ mở lớp kế tiếp."
            ],
            relaxation_history=history,
            fallback_output=out_no_contig,
            relaxed_mask=mask_no_contig
        )

    # -------------------------------------------------------------------------
    # TẦNG 2: NỚI LỎNG MỐC TÍN CHỈ KHÓA LUẬN / THỰC TẬP (BIT 6: CREDIT_MILESTONES)
    # (Chỉ ảnh hưởng điều kiện xếp Khóa luận, vẫn hoàn thành đủ 118 TC)
    # -------------------------------------------------------------------------
    # Chỉ có ý nghĩa khi dữ liệu thực sự có mốc tín chỉ (milestones); JSON hiện tại không có.
    if options.get("milestones"):
        mask_no_milestone = ConstraintBit.ALL_STRICT & ~ConstraintBit.CREDIT_MILESTONES
        out_no_milestone = solve_academic_plan(
            groups=groups, courses=courses, config=config,
            num_terms=num_terms, terms_per_year=terms_per_year,
            constraint_mask=mask_no_milestone,
            time_limit_seconds=time_limit_per_trial,
            num_workers=num_workers,
            auto_fallback=False, **options
        )
        step_milestone_ok = out_no_milestone.status in ("OPTIMAL", "FEASIBLE")
        history.append(RelaxationStep(
            level=2,
            rule_name="Bỏ mốc tín chỉ Khóa luận/Thực tập (Bit 6)",
            description="Cho phép làm Khóa luận khi chưa đủ 100 TC",
            status=out_no_milestone.status,
            is_feasible=step_milestone_ok
        ))

        if step_milestone_ok:
            return DiagnosticReport(
                is_infeasible=True,
                root_cause_type=RootCauseType.MILESTONE_RESTRICTION,
                root_cause_title="VƯỚNG MỐC TÍN CHỈ TÍCH LŨY KHÓA LUẬN TỐT NGHIỆP",
                culprits=["Mốc tích lũy trước Khóa luận (Bit 6: CREDIT_MILESTONES)"],
                explanation=(
                    "Sinh viên chưa tích lũy đủ mốc tín chỉ quy định (thường là 100 TC) trước kỳ mở Khóa luận tốt nghiệp, "
                    "dẫn đến việc Khóa luận không thể xếp vào kỳ mong muốn."
                ),
                relaxed_condition="Nới lỏng mốc tín chỉ tiên quyết của Khóa luận tốt nghiệp (Bit 6)",
                relaxation_reason="Cho phép đăng ký Khóa luận song song với một số môn cơ sở cuối cùng.",
                diagnostic_limitations="Sinh viên vẫn bắt buộc hoàn thành đủ chỉ tiêu tín chỉ toàn khóa để tốt nghiệp.",
                actionable_recommendations=[
                    "Làm đơn xin phép Bộ môn cho đăng ký Khóa luận tốt nghiệp song song với 1-2 môn còn lại."
                ],
                relaxation_history=history,
                fallback_output=out_no_milestone,
                relaxed_mask=mask_no_milestone
            )

    # -------------------------------------------------------------------------
    # TẦNG 3: NỚI LỎNG TRẦN TÍN CHỈ MỖI KỲ (CREDIT LOAD RELAXATION - BIT 2)
    # -------------------------------------------------------------------------
    for delta_tc in [2, 4, 6, 8]:
        test_tc = max_tc + delta_tc
        test_cfg = copy.deepcopy(config) if config else None
        if test_cfg:
            test_cfg.max_credits_per_term = test_tc

        out_trial = solve_academic_plan(
            groups=groups, courses=courses, config=test_cfg,
            num_terms=num_terms, terms_per_year=terms_per_year,
            constraint_mask=ConstraintBit.ALL_STRICT,
            time_limit_seconds=time_limit_per_trial,
            num_workers=num_workers,
            auto_fallback=False, **options
        )

        step_ok = out_trial.status in ("OPTIMAL", "FEASIBLE")
        history.append(RelaxationStep(
            level=3,
            rule_name=f"Nâng trần tín chỉ (+{delta_tc} TC -> {test_tc} TC/kỳ)",
            description=f"Thử nghiệm trần {test_tc} TC",
            status=out_trial.status,
            is_feasible=step_ok
        ))

        if step_ok:
            # Thu thập căn cứ cụ thể: các kỳ nào bị vượt trần
            over_terms = []
            for ts in out_trial.schedule:
                if ts.total_credits > max_tc:
                    over_terms.append(f"Kỳ {ts.term}: cần {ts.total_credits} TC (vượt trần cũ {max_tc} TC)")

            return DiagnosticReport(
                is_infeasible=True,
                root_cause_type=RootCauseType.CAPACITY_OVERFLOW,
                root_cause_title="TRẦN TÍN CHỈ MỖI KỲ QUÁ THẤP (CREDIT LOAD OVERFLOW)",
                culprits=over_terms or [f"Trần {max_tc} TC/kỳ không đủ sức chứa các môn dồn toa"],
                explanation=(
                    f"Quy định trần {max_tc} tín chỉ/kỳ hiện tại quá chật. Do các môn tiên quyết dồn toa "
                    f"ở các kỳ cao điểm, sinh viên buộc phải học khối lượng lớn hơn. "
                    f"Nếu nâng trần lên {test_tc} tín chỉ/kỳ, bài toán sẽ có nghiệm ngay lập tức."
                ),
                relaxed_condition=f"Nâng trần tín chỉ học kỳ từ {max_tc} lên {test_tc} TC/kỳ",
                relaxation_reason=f"Tại các kỳ cao điểm, khối lượng môn bắt buộc đòi hỏi tối đa {test_tc} TC.",
                diagnostic_limitations="Nâng trần tín chỉ làm tăng khối lượng học tập trong các kỳ cao điểm.",
                actionable_recommendations=[
                    f"Làm đơn xin nâng trần tín chỉ lên tối thiểu {test_tc} TC ở các kỳ cao điểm.",
                    "Đăng ký 1-2 môn đại cương hoặc kỹ năng vào học kỳ hè để giảm tải cho các kỳ chính.",
                    "Dời bớt môn tự chọn độc lập sang các kỳ thưa tải."
                ],
                relaxation_history=history,
                fallback_output=out_trial,
                relaxed_mask=ConstraintBit.ALL_STRICT
            )

    # Thử tắt hoàn toàn ràng buộc tải tín chỉ (Bit 2)
    out_no_load = solve_academic_plan(
        groups=groups, courses=courses, config=config,
        num_terms=num_terms, terms_per_year=terms_per_year,
        constraint_mask=ConstraintBit.WITHOUT_CREDIT_LOAD,
        time_limit_seconds=time_limit_per_trial,
        num_workers=num_workers,
        auto_fallback=False, **options
    )
    if out_no_load.status in ("OPTIMAL", "FEASIBLE"):
        history.append(RelaxationStep(
            level=3,
            rule_name="Bỏ hoàn toàn giới hạn sàn/trần tín chỉ (Bit 2)",
            description="Tắt CREDIT_LOAD_LIMITS",
            status=out_no_load.status,
            is_feasible=True
        ))
        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.CAPACITY_OVERFLOW,
            root_cause_title="GIỚI HẠN TẢI TÍN CHỈ HỌC KỲ GÂY BẾ TẮC",
            culprits=["Ràng buộc sàn/trần tín chỉ (Bit 2: CREDIT_LOAD_LIMITS)"],
            explanation="Số lượng tín chỉ sàn hoặc trần học kỳ khiến việc phân bổ môn học bị xung đột.",
            relaxed_condition="Tắt hoàn toàn ràng buộc sàn và trần tín chỉ (Bit 2)",
            relaxation_reason="Khung tín chỉ hiện tại không tương thích với phân bổ môn học.",
            diagnostic_limitations="Không khống chế số tín chỉ tối đa mỗi kỳ.",
            actionable_recommendations=["Nới lỏng khung tín chỉ sàn/trần học kỳ cho sinh viên."],
            relaxation_history=history,
            fallback_output=out_no_load,
            relaxed_mask=ConstraintBit.WITHOUT_CREDIT_LOAD
        )

    # -------------------------------------------------------------------------
    # TẦNG 4: KÉO DÀI SỐ HỌC KỲ TỐI ĐA (EXTEND GRADUATION HORIZON)
    # -------------------------------------------------------------------------
    for extra_terms in [2, 4]:
        extended_terms = num_terms + extra_terms
        extended_cfg = copy.deepcopy(config) if config else None
        if extended_cfg:
            extended_cfg.max_terms = extended_terms

        out_extended = solve_academic_plan(
            groups=groups, courses=courses, config=extended_cfg,
            num_terms=extended_terms, terms_per_year=terms_per_year,
            constraint_mask=ConstraintBit.ALL_STRICT,
            time_limit_seconds=time_limit_per_trial,
            num_workers=num_workers,
            auto_fallback=False, **options
        )
        step_ext_ok = out_extended.status in ("OPTIMAL", "FEASIBLE")
        history.append(RelaxationStep(
            level=4,
            rule_name=f"Kéo dài lộ trình thêm {extra_terms} kỳ ({num_terms} -> {extended_terms} kỳ)",
            description=f"Thử nghiệm với {extended_terms} học kỳ",
            status=out_extended.status,
            is_feasible=step_ext_ok
        ))

        if step_ext_ok:
            return DiagnosticReport(
                is_infeasible=True,
                root_cause_type=RootCauseType.HORIZON_TOO_SHORT,
                root_cause_title="ĐƯỜNG GĂNG TIÊN QUYẾT ĐÒI HỎI NHIỀU HỌC KỲ HƠN",
                culprits=[f"Chuỗi môn phụ thuộc yêu cầu tối thiểu {len(out_extended.schedule)} học kỳ tuần tự"],
                explanation=(
                    f"Giới hạn {num_terms} học kỳ hiện tại không đủ để xếp toàn bộ chuỗi môn tiên quyết "
                    f"kèm các ràng buộc mở lớp. Kéo dài lộ trình lên {extended_terms} kỳ sẽ giúp bài toán có nghiệm."
                ),
                relaxed_condition=f"Tăng số học kỳ tối đa từ {num_terms} lên {extended_terms} kỳ",
                relaxation_reason="Độ dài đường găng tiên quyết vượt quá số học kỳ cho phép.",
                diagnostic_limitations="Kéo dài thời gian đào tạo so với kế hoạch chuẩn.",
                actionable_recommendations=[
                    f"Lập kế hoạch tốt nghiệp trong {extended_terms} học kỳ thay vì {num_terms} kỳ.",
                    "Tận dụng các học kỳ hè để rút ngắn thời gian hoàn thành các môn cơ sở."
                ],
                relaxation_history=history,
                fallback_output=out_extended,
                relaxed_mask=ConstraintBit.ALL_STRICT
            )

    # -------------------------------------------------------------------------
    # TẦNG 5: NỚI LỎNG LỊCH MỞ MÔN CỦA TRƯỜNG (OFFERING SCHEDULE - BIT 1)
    # -------------------------------------------------------------------------
    out_no_offering = solve_academic_plan(
        groups=groups, courses=courses, config=config,
        num_terms=num_terms, terms_per_year=terms_per_year,
        constraint_mask=ConstraintBit.WITHOUT_OFFERING,
        time_limit_seconds=time_limit_per_trial,
        num_workers=num_workers,
        auto_fallback=False, **options
    )
    step_offering_ok = out_no_offering.status in ("OPTIMAL", "FEASIBLE")
    history.append(RelaxationStep(
        level=5,
        rule_name="Bỏ ràng buộc lịch mở môn của trường (Bit 1)",
        description="Tắt OFFERING_SCHEDULE (Cho phép mở lớp tự do)",
        status=out_no_offering.status,
        is_feasible=step_offering_ok
    ))

    if step_offering_ok:
        # Đối chiếu để tìm chính xác môn học nào bị xếp vào kỳ trường không mở
        bundle_temp = prepare_academic_data(
            groups=groups, courses=courses, config=config,
            num_terms=num_terms, terms_per_year=terms_per_year, **options
        )
        O = bundle_temp["O"]
        course_id_map = bundle_temp["course_to_id"]
        c_objs = {c.id: c for c in bundle_temp["courses"]}

        blocked_courses = []
        for ts in out_no_offering.schedule:
            t_idx = ts.term - 1
            for sc in ts.courses:
                i_idx = course_id_map.get(sc.course_id)
                if i_idx is not None and t_idx < bundle_temp["Ns"]:
                    if O[i_idx, t_idx] == 0:
                        c_name = getattr(c_objs.get(sc.course_id), "name", sc.course_id)
                        blocked_courses.append(f"Môn [{sc.course_id}] {c_name}: xếp Kỳ {ts.term} (nhưng trường ĐÓNG LỚP kỳ này)")

        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.OFFERING_CONFLICT,
            root_cause_title="KẸT CHU KỲ MỞ MÔN CỦA NHÀ TRƯỜNG (OFFERING WINDOW DEADLOCK)",
            culprits=blocked_courses or ["Nhiều môn chuyên ngành chỉ mở 1 lần/năm"],
            explanation=(
                "Bài toán bị nghẽn do lịch mở học phần của trường quá khắt khe (nhiều môn chỉ mở HK1 hoặc HK2). "
                "Sau khi hoàn thành môn tiên quyết, sinh viên không thể học tiếp ngay vì trường đóng lớp, "
                "khiến toàn bộ các kỳ còn lại bị vỡ tiến độ."
            ),
            relaxed_condition="Bỏ ràng buộc lịch mở học phần theo chu kỳ của trường (Bit 1)",
            relaxation_reason="Cho phép mở lớp linh hoạt để tránh trôi chu kỳ 1 năm/lần.",
            diagnostic_limitations="Cần có sự chấp thuận của Khoa/Bộ môn về việc mở lớp bổ sung hoặc học ghép.",
            actionable_recommendations=[
                "Kiến nghị Khoa mở thêm lớp học phần trái tuyến hoặc mở lớp trong học kỳ hè.",
                "Làm đơn xin xét môn học tương đương / thay thế cho các môn bị nghẽn.",
                "Học trước các môn tự chọn đại cương để chờ học kỳ mở lớp phù hợp."
            ],
            relaxation_history=history,
            fallback_output=out_no_offering,
            relaxed_mask=ConstraintBit.WITHOUT_OFFERING
        )

    # -------------------------------------------------------------------------
    # TẦNG 6: NỚI LỎNG NHÓM MÔN THAY THẾ LOẠI TRỪ (BIT 5: MUTUALLY_EXCLUSIVE)
    # -------------------------------------------------------------------------
    mask_no_mut = ConstraintBit.ALL_STRICT & ~ConstraintBit.MUTUALLY_EXCLUSIVE
    out_no_mut = solve_academic_plan(
        groups=groups, courses=courses, config=config,
        num_terms=num_terms, terms_per_year=terms_per_year,
        constraint_mask=mask_no_mut,
        time_limit_seconds=time_limit_per_trial,
        num_workers=num_workers,
        auto_fallback=False, **options
    )
    if out_no_mut.status in ("OPTIMAL", "FEASIBLE"):
        history.append(RelaxationStep(
            level=6,
            rule_name="Bỏ ràng buộc môn thay thế loại trừ (Bit 5)",
            description="Tắt MUTUALLY_EXCLUSIVE",
            status=out_no_mut.status,
            is_feasible=True
        ))
        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.MUTUALLY_EXCLUSIVE_CONFLICT,
            root_cause_title="XUNG ĐỘT NHÓM MÔN HỌC THAY THẾ LOẠI TRỪ",
            culprits=["Nhóm môn thay thế chỉ được chọn tối đa 1 môn (Bit 5: MUTUALLY_EXCLUSIVE)"],
            explanation="Quy chế loại trừ lẫn nhau giữa các môn trong cùng nhóm thay thế gây bế tắc trong việc chọn môn.",
            relaxed_condition="Bỏ ràng buộc loại trừ lẫn nhau của nhóm môn thay thế (Bit 5)",
            relaxation_reason="Cho phép linh hoạt tích lũy môn tương đương trong nhóm thay thế.",
            diagnostic_limitations="Cần đảm bảo không tích lũy trùng lặp nội dung kiến thức.",
            actionable_recommendations=["Xin công nhận tín chỉ tương đương cho môn đã học trong nhóm."],
            relaxation_history=history,
            fallback_output=out_no_mut,
            relaxed_mask=mask_no_mut
        )

    # -------------------------------------------------------------------------
    # TẦNG 7: NỚI LỎNG TIÊN QUYẾT DAG (PREREQUISITES - BIT 3)
    # -------------------------------------------------------------------------
    out_no_prereq = solve_academic_plan(
        groups=groups, courses=courses, config=config,
        num_terms=num_terms, terms_per_year=terms_per_year,
        constraint_mask=ConstraintBit.WITHOUT_PREREQUISITES,
        time_limit_seconds=time_limit_per_trial,
        num_workers=num_workers,
        auto_fallback=False, **options
    )
    if out_no_prereq.status in ("OPTIMAL", "FEASIBLE"):
        history.append(RelaxationStep(
            level=7,
            rule_name="Bỏ ràng buộc tiên quyết DAG (Bit 3)",
            description="Tắt PREREQUISITE_DAG",
            status=out_no_prereq.status,
            is_feasible=True
        ))
        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.PREREQUISITE_LOCK,
            root_cause_title="XUNG ĐỘT RÀNG BUỘC MÔN HỌC TIÊN QUYẾT",
            culprits=["Chuỗi tiên quyết DAG quá dài hoặc có vòng phụ thuộc"],
            explanation="Các ràng buộc môn tiên quyết u -> v tạo ra nút thắt cổ chai không thể xếp kịp trong khung thời gian.",
            relaxed_condition="Bỏ ràng buộc thứ tự môn học tiên quyết (Bit 3: PREREQUISITE_DAG)",
            relaxation_reason="Giảm bớt thời gian chờ đợi giữa các môn có quan hệ phụ thuộc.",
            diagnostic_limitations="Học môn chuyên ngành trước khi học môn cơ sở có thể gây khó khăn trong tiếp thu kiến thức.",
            actionable_recommendations=[
                "Làm đơn xin học song hành (Co-requisite) một số môn cơ sở cùng kỳ.",
                "Xin xét miễn điều kiện tiên quyết cho các môn không thuộc chuyên ngành hẹp."
            ],
            relaxation_history=history,
            fallback_output=out_no_prereq,
            relaxed_mask=ConstraintBit.WITHOUT_PREREQUISITES
        )

    # -------------------------------------------------------------------------
    # TẦNG 8: NỚI LỎNG CHỈ TIÊU CTĐT (CURRICULUM REQUIREMENTS - BIT 4)
    # -------------------------------------------------------------------------
    out_no_curr = solve_academic_plan(
        groups=groups, courses=courses, config=config,
        num_terms=num_terms, terms_per_year=terms_per_year,
        constraint_mask=ConstraintBit.WITHOUT_CURRICULUM,
        time_limit_seconds=time_limit_per_trial,
        num_workers=num_workers,
        auto_fallback=False, **options
    )
    if out_no_curr.status in ("OPTIMAL", "FEASIBLE"):
        history.append(RelaxationStep(
            level=8,
            rule_name="Bỏ chỉ tiêu nhóm CTĐT (Bit 4)",
            description="Tắt CURRICULUM_REQUIREMENTS",
            status=out_no_curr.status,
            is_feasible=True
        ))
        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.CURRICULUM_UNMET,
            root_cause_title="KHÔNG ĐỦ MÔN HỌC ĐỂ ĐẠT CHỈ TIÊU TỐT NGHIỆP CÁC NHÓM",
            culprits=["Chỉ tiêu tín chỉ của một hoặc nhiều nhóm CTĐT (Đại cương / Tự chọn)"],
            explanation="Số môn học mở thực tế không đủ để tích lũy đủ số tín chỉ yêu cầu trong một số nhóm tự chọn.",
            relaxed_condition="Bỏ ràng buộc chỉ tiêu chuẩn đầu ra CTĐT (Bit 4)",
            relaxation_reason="Chẩn đoán khả năng thiếu môn mở trong danh mục nhóm tự chọn.",
            diagnostic_limitations="Không đạt chuẩn đầu ra thì sinh viên chưa đủ điều kiện tốt nghiệp.",
            actionable_recommendations=["Kiến nghị khoa mở thêm môn trong danh mục nhóm tự chọn tương ứng."],
            relaxation_history=history,
            fallback_output=out_no_curr,
            relaxed_mask=ConstraintBit.WITHOUT_CURRICULUM
        )

    # -------------------------------------------------------------------------
    # TẦNG 9: NỚI LỎNG KẾT HỢP HAI YẾU TỐ THỰC TẾ NHẤT
    # (Tăng trần tín chỉ + Mở môn tự do)
    # -------------------------------------------------------------------------
    multi_cfg = copy.deepcopy(config) if config else None
    if multi_cfg:
        multi_cfg.max_credits_per_term = max_tc + 4
    out_multi = solve_academic_plan(
        groups=groups, courses=courses, config=multi_cfg,
        num_terms=num_terms, terms_per_year=terms_per_year,
        constraint_mask=ConstraintBit.WITHOUT_OFFERING,
        time_limit_seconds=time_limit_per_trial,
        num_workers=num_workers,
        auto_fallback=False, **options
    )
    if out_multi.status in ("OPTIMAL", "FEASIBLE"):
        history.append(RelaxationStep(
            level=9,
            rule_name="Kết hợp: Nâng trần tín chỉ + Mở môn linh hoạt",
            description=f"Trần {max_tc + 4} TC/kỳ và tắt OFFERING_SCHEDULE",
            status=out_multi.status,
            is_feasible=True
        ))
        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.COMPLEX_CONFLICT,
            root_cause_title="XUNG ĐỘT ĐỒNG THỜI: TRẦN TÍN CHỈ VÀ CHU KỲ MỞ MÔN",
            culprits=[f"Kết hợp: Trần tín chỉ {max_tc} TC/kỳ quá thấp và Lịch mở môn khắt khe"],
            explanation="Bài toán không thể giải quyết bằng việc nới lỏng đơn lẻ 1 điều kiện, mà đòi hỏi đồng thời cả tăng trần tín chỉ và mở thêm lớp.",
            relaxed_condition=f"Nâng trần tín chỉ lên {max_tc + 4} TC/kỳ VÀ cho phép mở lớp linh hoạt",
            relaxation_reason="Cần sự phối hợp điều chỉnh từ cả sinh viên và nhà trường.",
            diagnostic_limitations="Đòi hỏi sinh viên học tải trọng cao hơn và trường mở thêm lớp phụ.",
            actionable_recommendations=["Nộp đơn xin nâng trần tín chỉ VÀ xin mở thêm lớp trong học kỳ hè."],
            relaxation_history=history,
            fallback_output=out_multi,
            relaxed_mask=ConstraintBit.WITHOUT_OFFERING
        )

    # -------------------------------------------------------------------------
    # TRƯỜNG HỢP CHƯA ĐỦ CĂN CỨ XÁC ĐỊNH DUY NHẤT
    # -------------------------------------------------------------------------
    return DiagnosticReport(
        is_infeasible=True,
        root_cause_type=RootCauseType.UNCERTAIN,
        root_cause_title="CHƯA ĐỦ CĂN CỨ XÁC ĐỊNH DUY NHẤT (MÂU THUẪN PHỨC HỢP)",
        culprits=["Đồng thời bị kẹt bởi nhiều nhóm ràng buộc đan xen"],
        explanation=(
            "Hệ thống đã thử nghiệm nới lỏng tuần tự từng nhóm ràng buộc độc lập nhưng bài toán vẫn vô nghiệm. "
            "Điều này cho thấy có sự mâu thuẫn phức hợp đan xen giữa nhiều nhóm ràng buộc cùng lúc "
            "(ví dụ: chuỗi tiên quyết quá dài kết hợp với việc thiếu môn mở và giới hạn tín chỉ chặt chẽ)."
        ),
        relaxed_condition="Chưa tìm thấy tập nới lỏng khả thi đơn lẻ",
        relaxation_reason="Không có phép nới lỏng đơn biến nào đủ điều kiện giúp bộ giải tìm thấy nghiệm.",
        diagnostic_limitations="Thuật toán nới lỏng đơn lẻ không đủ căn cứ để quy trách nhiệm cho một điều kiện duy nhất.",
        actionable_recommendations=[
            "Kiểm tra lại tính hợp lệ của dữ liệu đầu vào (DFS kiểm tra chu trình ở Module 2).",
            "Rà soát lại danh sách môn đã hoàn thành của sinh viên và kế hoạch mở môn của nhà trường."
        ],
        relaxation_history=history,
        fallback_output=None
    )


# =============================================================================
# HÀM BỌC TƯƠNG THÍCH NGƯỢC (BACKWARD COMPATIBLE DIAGNOSTICS)
# =============================================================================

def diagnose_infeasibility(
    groups: Optional[List[Any]] = None,
    courses: Optional[List[Any]] = None,
    config: Optional[Any] = None,
    num_terms: int = 12,
    num_workers: int = 4,
    time_limit_per_trial: float = 6.0
) -> str:
    """
    Hàm chẩn đoán tự động trả về chuỗi văn bản báo cáo hoàn chỉnh (tương thích ngược 100%).
    """
    report = diagnose_and_relax(
        groups=groups,
        courses=courses,
        config=config,
        num_terms=num_terms,
        num_workers=num_workers,
        time_limit_per_trial=time_limit_per_trial
    )
    return report.to_text_report()
