from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

# class RuleType(str, Enum):
#   REQUIRE_ALL = "REQUIRE_ALL"
#   ELECTIVE_COURSES = "ELECTIVE_COURSES"
#   ELECTIVE_CREDITS = "ELECTIVE_CREDITS"


@dataclass
class Group:
    id: str
    description: str
    # rule_type: str
    credits_target: int 
    courses: List[str]  # Danh sách course_id trong nhóm


@dataclass 
class Course:
    id: str
    name: str
    credits: int
    prerequisites: List[str]  # Danh sách mã môn tiên quyết
    terms_offered: List[int]  # Các học kỳ mở môn trong chu kỳ (vd: [1, 2, 3])
    start_cohort: int
    type_code: str # Bắt buộc, tự chọn...
    group: Group # Đại cương, cơ sở ngành...


@dataclass
class SolverConfig:
    min_credits_per_term: int = 14
    max_credits_per_term: int = 20
    max_terms: int = 21
    completed_courses: List[str] = field(default_factory=list)


# --- ĐẦU RA TỪ CỤM 2 CHO CỤM 3 ---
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
    status: str # use cp_model built in status
    schedule: List[TermSchedule] = field(default_factory=list)
    unselected_courses: List[str] = field(default_factory=list)
    error_message: Optional[str] = None  # Nguyên nhân nếu INFEASIBLE