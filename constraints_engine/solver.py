#!/usr/bin/env python3
"""
TRÌNH ĐIỀU PHỐI & GIẢI TOÁN TOÀN DIỆN (OR-TOOLS CP-SAT SOLVER ORCHESTRATOR)
File: ComputationalThinking_Group3/constraints_engine/solver.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3
"""

import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any, Union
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
    SolverConfig = Any
    SolverOutput = Any
    TermSchedule = Any
    ScheduledCourse = Any


# =============================================================================
# 1. HÀM TỔNG HỢP MÔ HÌNH CP-SAT (MODEL BUILDER)
# =============================================================================
def build_cpsat_academic_model(
    data: Dict[str, Any],
    constraint_mask: Union[int, str, ConstraintBit] = ConstraintBit.ALL_STRICT,
    registry: Optional[Any] = None,
    **options
) -> Tuple[cp_model.CpModel, Dict[Tuple[int, int], cp_model.IntVar], Dict[int, cp_model.IntVar], List[str]]:
    """
    Xây dựng toàn bộ mô hình CP-SAT:
      1. Khởi tạo biến quyết định x_{i,t}, y_i.
      2. Áp dụng hệ thống ràng buộc qua hàm wrapper nhị phân (hỗ trợ dynamic registry).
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
    **options
) -> Any:
    """
    Quy trình giải bài toán lập lộ trình toàn diện:
      - Nhận schema input từ MVP: groups, courses, config.
      - Chuyển hóa toán học qua preprocessor.py.
      - Xây dựng mô hình với mã nhị phân constraint_mask và dynamic registry.
      - Nhận toàn bộ options mở rộng qua **options mà không cần sửa chữ ký hàm.
      - Trả về đối tượng SolverOutput chuẩn hóa theo schema.py.
    """
    # 1. Tiền xử lý dữ liệu sang Siêu đồ thị H
    bundle = prepare_academic_data(
        groups=groups,
        courses=courses,
        config=config,
        num_terms=num_terms,
        terms_per_year=terms_per_year,
        **options
    )

    # 2. Xây dựng mô hình CP-SAT
    model, x, y, applied_rules = build_cpsat_academic_model(
        data=bundle,
        constraint_mask=constraint_mask,
        registry=registry
    )

    # 3. Kích hoạt Solver
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    status_code = solver.Solve(model)
    status_name = solver.StatusName(status_code)

    course_obj_map = {c.id: c for c in bundle["courses"]}
    id_to_course = bundle["id_to_course"]
    W = bundle["W"]
    Nc, Ns = bundle["Nc"], bundle["Ns"]

    # 4. Đóng gói kết quả đầu ra theo schema.py
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        schedule_list = []
        for t in range(Ns):
            term_courses = []
            term_total_credits = 0

            for i in range(Nc):
                if solver.Value(x[i, t]) == 1:
                    cid = id_to_course[i]
                    c_obj = course_obj_map.get(cid)
                    c_name = getattr(c_obj, "name", cid) if c_obj else cid
                    c_cred = int(W[i])
                    g_id = getattr(getattr(c_obj, "group", None), "id", "") if c_obj else ""

                    sc = ScheduledCourse(
                        course_id=cid,
                        name=c_name,
                        credits=c_cred,
                        group_id=g_id
                    )
                    term_courses.append(sc)
                    term_total_credits += c_cred

            if term_courses or term_total_credits > 0:
                ts = TermSchedule(
                    term=t + 1,
                    total_credits=term_total_credits,
                    courses=term_courses
                )
                schedule_list.append(ts)

        unselected = []
        for i in range(Nc):
            if solver.Value(y[i]) == 0:
                unselected.append(id_to_course[i])

        return SolverOutput(
            status=status_name,
            schedule=schedule_list,
            unselected_courses=unselected,
            error_message=None
        )
    else:
        return SolverOutput(
            status=status_name,
            schedule=[],
            unselected_courses=list(id_to_course.values()),
            error_message=f"Bài toán không tìm thấy nghiệm khả thi (Status: {status_name})"
        )


# =============================================================================
# 3. CHẨN ĐOÁN TỰ ĐỘNG NGUYÊN NHÂN INFEASIBLE (AUTOMATED DIAGNOSTICS)
# =============================================================================
def diagnose_infeasibility(
    groups: Optional[List[Any]] = None,
    courses: Optional[List[Any]] = None,
    config: Optional[Any] = None,
    num_terms: int = 12
) -> str:
    """
    Tự động duyệt qua các bitmask để phát hiện chính xác ràng buộc nào gây vô nghiệm.
    """
    diagnostic_cases = [
        ("Lịch mở môn của trường (Ma trận O)", ConstraintBit.WITHOUT_OFFERING),
        ("Giới hạn tải tín chỉ sàn/trần",       ConstraintBit.WITHOUT_CREDIT_LOAD),
        ("Đồ thị tiên quyết DAG",              ConstraintBit.WITHOUT_PREREQUISITES),
        ("Chỉ tiêu 8 nhóm tốt nghiệp CTĐT",    ConstraintBit.WITHOUT_CURRICULUM),
    ]

    for label, mask in diagnostic_cases:
        out = solve_academic_plan(
            groups=groups, courses=courses, config=config,
            num_terms=num_terms, constraint_mask=mask, time_limit_seconds=5.0
        )
        if out.status in ("OPTIMAL", "FEASIBLE"):
            return f"[PHÁT HIỆN] Bài toán bị INFEASIBLE do xung đột ở: {label} (Bit tương ứng tắt là có nghiệm)!"

    return "[CẢNH BÁO] Bài toán mâu thuẫn phức hợp trên nhiều ràng buộc đồng thời."
