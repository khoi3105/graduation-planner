"""
Test MVP cơ bản: sinh viên K2025, chuyên ngành Kỹ thuật phần mềm -> một lộ trình tốt nghiệp.

Chỉ dùng 9 ràng buộc gốc (mask 111111111); không ghim môn, không học phần tương đương,
không thay môn, không pre-check, không fallback.

Chạy:
  python tests/test_mvp_basic_roadmap_ktpm.py
  python -m pytest -s tests/test_mvp_basic_roadmap_ktpm.py
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from constraints_engine.preprocessor import load_raw_mvp_data
from constraints_engine.solver import solve_academic_plan
from curriculum.schema import SolverConfig


# =============================================================================
# Cấu hình: chuyên ngành
# =============================================================================
MAJOR = "Kỹ thuật phần mềm (KTPM)"
CTDT_PATH = Path(__file__).resolve().parents[1] / "Data" / "curriculum" / "cn" / "ctdt_cn_ktpm.json"


# =============================================================================
# Cấu hình: hồ sơ sinh viên {mã môn: kỳ đã học}
# =============================================================================
COHORT = 2025
COMPLETED = {
    "CSC00004": 1,  # Nhập môn Công nghệ thông tin
    "CSC10012": 1,  # Cơ sở lập trình
    "MTH00009": 1,  # Toán rời rạc
    "CSC10121": 1,  # Kỹ năng mềm
    "BAA00004": 2,  # Pháp luật đại cương
    "MTH00058": 2,  # Toán học tổ hợp
    "CSC10004": 2,  # Cấu trúc dữ liệu và giải thuật
    "PHY00005": 2,  # Vật lý đại cương 1
    "CSC10003": 3,  # Phương pháp lập trình hướng đối tượng
    "MTH00005": 3,  # Vi tích phân 1
    "MTH00008": 3,  # Đại số tuyến tính
    "CSC10009": 3,  # Hệ thống máy tính
    "CSC10014": 4,  # Tư duy tính toán
    "MTH00006": 4,  # Vi tích phân 2
    "CSC10008": 4,  # Mạng máy tính
    "BAA00005": 4,  # Kinh tế đại cương
}
LAST_PASSED_TERM = max(COMPLETED.values())


# =============================================================================
# Cấu hình: tham số bài toán và bitmask (bit 8 ... bit 0)
# =============================================================================
NUM_TERMS = 12
TERMS_PER_YEAR = 3
MIN_CREDITS = 10
MAX_CREDITS = 20
GRADUATION_OPTIONS = {"CSC10251", "CSC10252", "CSC10204"}
GRADUATION_MIN_CREDITS = 110

BITMASK = "111111111"
BIT_NAMES = {
    8: "COHORT_SCHEDULE         (khóa đào tạo, kỳ quá khứ cố định)",
    7: "CONTIGUOUS_STUDY        (học liên tục, không bỏ trống kỳ)",
    6: "CREDIT_MILESTONES       (mốc tích lũy, tốt nghiệp cần >= 110 TC)",
    5: "MUTUALLY_EXCLUSIVE      (chọn 1 trong các môn thay thế)",
    4: "CURRICULUM_REQUIREMENTS (đủ tín chỉ từng nhóm CTĐT)",
    3: "PREREQUISITE_DAG        (môn tiên quyết)",
    2: "CREDIT_LOAD_LIMITS      (trần/sàn tín chỉ mỗi kỳ)",
    1: "OFFERING_SCHEDULE       (lịch mở môn của trường)",
    0: "PASS_AND_UNIQUENESS     (môn đã đỗ, mỗi môn học một lần)",
}


# =============================================================================
# Giải bài toán
# =============================================================================
def solve_basic_roadmap():
    """Trả về (groups, courses, output) cho hồ sơ sinh viên ở trên."""
    groups, courses = load_raw_mvp_data(ctdt_path=CTDT_PATH)
    config = SolverConfig(
        min_credits_per_term=MIN_CREDITS,
        max_credits_per_term=MAX_CREDITS,
        max_terms=NUM_TERMS,
        completed_courses=list(COMPLETED),
    )
    output = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config,
        cohort=COHORT,
        completed_courses=COMPLETED,
        constraint_mask=BITMASK,
        num_terms=NUM_TERMS,
        terms_per_year=TERMS_PER_YEAR,
        allow_fast_track=False,
        auto_fallback=False,
        pre_check=False,
        time_limit_seconds=15.0,
        num_workers=1,
    )
    return groups, courses, output


def planned_terms(output):
    """Các kỳ được xếp mới (sau kỳ đã học cuối cùng)."""
    return [t for t in output.schedule if t.term > LAST_PASSED_TERM]


# =============================================================================
# In kết quả
# =============================================================================
def print_bitmask():
    """In bitmask và trạng thái BẬT/TẮT của từng bit."""
    print()
    print("=" * 78)
    print(f" BITMASK: {BITMASK}  (= {int(BITMASK, 2)})")
    print("=" * 78)
    for bit in range(8, -1, -1):
        on = BITMASK[len(BITMASK) - 1 - bit] == "1"
        print(f"   bit {bit} = {'1' if on else '0'}  {'BẬT' if on else 'TẮT'}  {BIT_NAMES[bit]}")


def print_roadmap(output):
    """In lộ trình từng kỳ kèm tín chỉ tích lũy."""
    passed = sum(t.total_credits for t in output.schedule if t.term <= LAST_PASSED_TERM)
    planned = sum(t.total_credits for t in planned_terms(output))

    print_bitmask()
    print()
    print("=" * 78)
    print(f" LỘ TRÌNH MVP · SINH VIÊN K{COHORT} · {MAJOR} · Solver: {output.status}")
    print("=" * 78)
    cumulative = 0
    for term in sorted(output.schedule, key=lambda t: t.term):
        if not term.courses:
            continue
        cumulative += term.total_credits
        done = term.term <= LAST_PASSED_TERM
        label, mark = ("đã học", "✓") if done else ("kế hoạch", "→")
        print(f"\n Kỳ {term.term:02d} ({label}, {term.total_credits} TC) · tích lũy: {cumulative} TC")
        for c in term.courses:
            print(f"   {mark} {c.course_id}  {c.name} ({c.credits} TC)")
    print()
    print(f" Tổng: {passed} TC đã học + {planned} TC kế hoạch = {passed + planned} TC")
    print("=" * 78)


# =============================================================================
# Kiểm tra lộ trình
# =============================================================================
@pytest.fixture(scope="module")
def roadmap():
    groups, courses, output = solve_basic_roadmap()
    print_roadmap(output)
    return groups, courses, output


def _term_of(output):
    """{mã môn: kỳ} của các môn được xếp mới."""
    return {c.course_id: t.term for t in planned_terms(output) for c in t.courses}


def test_roadmap_is_found(roadmap):
    _, _, output = roadmap
    assert output.status == "OPTIMAL"
    assert any(t.courses for t in planned_terms(output))


def test_roadmap_keeps_history_as_passed(roadmap):
    _, _, output = roadmap
    history = {c.course_id: t.term for t in output.schedule if t.term <= LAST_PASSED_TERM for c in t.courses}
    assert history == COMPLETED


def test_roadmap_does_not_repeat_passed_courses(roadmap):
    _, _, output = roadmap
    scheduled = [c.course_id for t in output.schedule for c in t.courses]
    assert len(scheduled) == len(set(scheduled))
    assert not set(_term_of(output)) & set(COMPLETED)


def test_roadmap_stays_within_horizon(roadmap):
    _, _, output = roadmap
    assert all(1 <= t.term <= NUM_TERMS for t in output.schedule)


def test_roadmap_respects_credit_ceiling(roadmap):
    _, _, output = roadmap
    assert all(t.total_credits <= MAX_CREDITS for t in output.schedule)


def test_roadmap_respects_prerequisites(roadmap):
    _, courses, output = roadmap
    by_id = {c.id: c for c in courses}
    term_of = {**COMPLETED, **_term_of(output)}
    for cid, term in _term_of(output).items():
        for pre in by_id[cid].prerequisites:
            if pre in by_id:
                assert pre in term_of, f"{cid} cần {pre} nhưng {pre} không có trong lộ trình"
                assert term_of[pre] < term, f"{cid} (kỳ {term}) học trước {pre} (kỳ {term_of[pre]})"


def test_roadmap_meets_every_group_target(roadmap):
    groups, courses, output = roadmap
    by_id = {c.id: c for c in courses}
    taken = set(COMPLETED) | set(_term_of(output))
    for g in groups:
        earned = sum(by_id[cid].credits for cid in set(g.courses) & taken if cid in by_id)
        assert earned >= g.credits_target, f"Nhóm {g.id}: {earned}/{g.credits_target} TC"


def test_roadmap_has_one_graduation_option_after_110_credits(roadmap):
    _, courses, output = roadmap
    by_id = {c.id: c for c in courses}
    picked = set(_term_of(output)) & GRADUATION_OPTIONS
    assert len(picked) == 1

    earned = sum(by_id[cid].credits for cid in COMPLETED if cid in by_id)
    for term in sorted(planned_terms(output), key=lambda scheduled_term: scheduled_term.term):
        if {c.course_id for c in term.courses} & GRADUATION_OPTIONS:
            assert earned >= GRADUATION_MIN_CREDITS
        earned += term.total_credits


# =============================================================================
# Chạy trực tiếp
# =============================================================================
if __name__ == "__main__":
    _, _courses, _output = solve_basic_roadmap()
    print_roadmap(_output)
