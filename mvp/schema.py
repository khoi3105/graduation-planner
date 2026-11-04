from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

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
    terms_offered: List[Tuple[int, int]]  # Danh sách các cặp (term, cohort) mở môn trong kế hoạch (vd: [(1, 2025), (3, 2026)])
    type_code: str # Bắt buộc, tự chọn...
    group: Group # Đại cương, cơ sở ngành...

    @property
    def start_cohort(self) -> Optional[int]:
        """Khóa bắt đầu nhỏ nhất trong danh sách terms_offered (hỗ trợ tương thích ngược)."""
        if not self.terms_offered:
            return None
        return min(max(p[0], p[1]) for p in self.terms_offered)

    @property
    def terms(self) -> List[int]:
        """Danh sách các học kỳ mở môn duy nhất."""
        if not self.terms_offered:
            return []
        return sorted(list(set(min(p[0], p[1]) for p in self.terms_offered)))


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
