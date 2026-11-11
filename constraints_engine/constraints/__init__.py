"""
GÓI RÀNG BUỘC TOÁN HỌC (CONSTRAINTS MODULE)
File: ComputationalThinking_Group3/constraints_engine/constraints/__init__.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3
"""

from .constraints_uniqueness import add_passed_and_uniqueness_constraints
from .constraints_offering import add_course_offering_constraints
from .constraints_credit_load import add_credit_load_constraints
from .constraints_prerequisites import add_prerequisite_constraints
from .constraints_curriculum import add_curriculum_group_constraints
from .constraints_mutually_exclusive import add_mutually_exclusive_constraints
from .constraints_milestones import add_milestone_credit_constraints
from .constraints_continuity import add_contiguous_study_constraints
from .constraints_cohort_schedule import add_cohort_schedule_constraints
from .constraints_time_conflicts import add_time_conflict_constraints
from .constraints_senior_exemption import (
    get_senior_exemption_variables,
    get_term_senior_exemption_var,
)

__all__ = [
    "add_passed_and_uniqueness_constraints",
    "add_course_offering_constraints",
    "add_credit_load_constraints",
    "add_prerequisite_constraints",
    "add_curriculum_group_constraints",
    "add_mutually_exclusive_constraints",
    "add_milestone_credit_constraints",
    "add_contiguous_study_constraints",
    "add_cohort_schedule_constraints",
    "add_time_conflict_constraints",
    "get_senior_exemption_variables",
    "get_term_senior_exemption_var",
]
