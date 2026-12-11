from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union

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
class EquivalentGroup:
    """
    Nhóm học phần tương đương (có thể thay thế cho nhau, chỉ được tích lũy 1 lần).

    Ví dụ: Vi tích phân 1 (MTH00005) thay thế Vi tích phân 1B (MTH00003) và Giải tích B1 (TTH026).
    Dữ liệu nguồn: Data/curriculum/equivalent_courses.json.
    """
    equivalent_id: str       # Mã nhóm tương đương (vd: "EQ_008")
    name: str                # Tên nhóm
    target_group: Optional[str]  # Mã nhóm CTĐT đích mà tín chỉ được tính vào (vd: "CN_TC"); None = tự lấy nhóm của môn trong danh mục
    credits: int             # Số tín chỉ của một môn trong nhóm
    courses: List[str]       # Danh sách mã môn tương đương
    description: str = ""    # Mô tả / căn cứ quy đổi


@dataclass
class SolverConfig:
    min_credits_per_term: int = 14
    max_credits_per_term: int = 20
    max_terms: int = 21
    completed_courses: Union[Dict[str, int], List[Any]] = field(default_factory=list)  # {mã môn: kỳ đã học}, hoặc danh sách mã / (mã, kỳ) / dict
    # Các môn đã từng học trong quá khứ nhưng rớt (chưa đỗ): vẫn mở khóa tiên quyết cho môn sau,
    # nhưng chưa được tính tín chỉ tốt nghiệp và cần học lại ở tương lai.
    failed_courses: Dict[str, int] = field(default_factory=dict)
    # Các nhóm học phần tương đương (Nhiệm vụ 1). Rỗng -> không áp dụng quy đổi tương đương.
    equivalent_groups: List[EquivalentGroup] = field(default_factory=list)
    # Môn sinh viên tự ghim vào học kỳ cụ thể (Nhiệm vụ 2): {mã_môn: kỳ (đánh số từ 1)}.
    # Ví dụ: {"CSC14003": 3} -> ghim môn Cơ sở AI vào Kỳ 3.
    pinned_courses: Dict[str, int] = field(default_factory=dict)
    # Môn sinh viên loại trừ hoàn toàn (không muốn học): [mã_môn] -> ép y[i] = 0
    excluded_courses: List[str] = field(default_factory=list)
    # Môn sinh viên cấm học ở kỳ cụ thể: {mã_môn: [kỳ_1, kỳ_2]} -> ép x[i, t] = 0 tại các kỳ này, y[i] không bị khóa 0
    term_excluded_courses: Dict[str, List[int]] = field(default_factory=dict)
    # Môn sinh viên bắt buộc chọn (muốn học nhưng không ép kỳ): [mã_môn] -> ép y[i] = 1
    included_courses: List[str] = field(default_factory=list)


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
    # Báo cáo chẩn đoán có cấu trúc (DiagnosticReport) do ConflictAnalysisLayer sinh ra (nếu có)
    diagnostic_report: Optional[Any] = None
