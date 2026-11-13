"""
GÓI RÀNG BUỘC & BỘ GIẢI QUY HOẠCH HỌC TẬP (CONSTRAINTS ENGINE PACKAGE)
File: ComputationalThinking_Group3/constraints_engine/__init__.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Package này cung cấp toàn bộ các công cụ:
  - flags: Enum ConstraintBit và hàm parse_mask
  - preprocessor: Nạp dữ liệu thô và xây dựng Siêu đồ thị H
  - wrapper: Hàm wrapper duy nhất điều khiển bật/tắt bằng mã nhị phân
  - objective: Hàm mục tiêu 3 tầng phân tầng tuyến tính có giải hòa tie-breaker
  - solver: Trình điều phối và giải CP-SAT trả về SolverOutput
  - conflict_analyzer: Tầng phân tích xung đột 2 giai đoạn (Fast Pre-Check + Fallback Relaxation)
"""

from .flags import ConstraintBit, parse_mask
from .preprocessor import (
    load_raw_mvp_data,
    build_index_mappings,
    extract_course_attributes,
    build_availability_matrix,
    build_curriculum_matrices,
    build_student_status_and_delta,
    parse_prerequisites_dag,
    extract_mutually_exclusive_groups,
    load_equivalent_courses,
    prepare_academic_data,
)
from .wrapper import (
    apply_constraints_by_bitmask,
    REGISTRY,
    ConstraintRegistry,
    RegisteredRule
)
from .objective import build_hierarchical_objective
from .solver import (
    build_cpsat_academic_model,
    solve_academic_plan,
    diagnose_infeasibility,
    diagnose_and_relax,
    DiagnosticReport,
    RelaxationStep,
    RootCauseType,
)
from .exporter import (
    export_schedule_to_json,
    schedule_to_dict,
    schedule_to_json_str,
)
from .conflict_analyzer import (
    ConflictAnalysisLayer,
    fast_pre_check,
    validate_pinned_courses,
)
)

__all__ = [
    # Flags
    "ConstraintBit",
    "parse_mask",
    # Preprocessor
    "load_raw_mvp_data",
    "build_index_mappings",
    "extract_course_attributes",
    "build_availability_matrix",
    "build_curriculum_matrices",
    "build_student_status_and_delta",
    "parse_prerequisites_dag",
    "extract_mutually_exclusive_groups",
    "load_equivalent_courses",
    "prepare_academic_data",
    # Wrapper & Registry
    "apply_constraints_by_bitmask",
    "REGISTRY",
    "ConstraintRegistry",
    "RegisteredRule",
    # Objective
    "build_hierarchical_objective",
    # Solver (Module 4)
    "build_cpsat_academic_model",
    "solve_academic_plan",
    "diagnose_infeasibility",
    "diagnose_and_relax",
    "DiagnosticReport",
    "RelaxationStep",
    "RootCauseType",
    # Exporter
    "export_schedule_to_json",
    "schedule_to_dict",
    "schedule_to_json_str",
    # Conflict Analysis Layer (Nhiệm vụ 2 & 3)
    "ConflictAnalysisLayer",
    "fast_pre_check",
    "validate_pinned_courses",
]
