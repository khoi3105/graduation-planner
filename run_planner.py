"""
TỆP THỰC THI CHÍNH: QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP BẰNG CONSTRAINTS_ENGINE (CP-SAT)
File: ComputationalThinking_Group3/run_planner.py

Chạy mặc định (Chạy cả Kịch bản 1 & Kịch bản 2):
    python run_planner.py

Chạy các tùy chọn:
    python run_planner.py --case 1               # Kịch bản 1: SV K2025 đã học Năm 1
    python run_planner.py --case 2               # Kịch bản 1: SV K2025 đã học 4 kỳ (Mặc định)
    python run_planner.py --case 3               # Kịch bản 1: SV K2026 mới vào trường (0 môn)
    python run_planner.py --cohort 2024          # Tùy chọn khóa sinh viên (2023, 2024, 2025, 2026,...)
    python run_planner.py --demo                 # Chỉ chạy Kịch bản 2 (Fallback Relaxation khi Infeasible)
    python run_planner.py --plan-only            # Chỉ chạy Kịch bản 1 (Quy hoạch tối ưu)
"""

import sys
import time
import argparse
from pathlib import Path

# Đảm bảo nhận diện gói constraints_engine và mvp
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

# Đặt mã hóa UTF-8 cho Windows Terminal
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from constraints_engine import (
    solve_academic_plan,
    ConstraintBit,
    diagnose_infeasibility,
    export_schedule_to_json,
)
from mvp.schema import SolverConfig
from mvp.convert_data import load_curriculum_and_offerings

# =============================================================================
# CÁC TEST CASE ĐẦU VÀO MẪU (MODULE 3)
# =============================================================================
DEFAULT_COHORT = 2025

# --- TEST CASE 1: Sinh viên K2025 hoàn thành Năm 1 (10 môn - 39 TC) ---
TEST_CASE_1 = {
    "CSC00004": 1,   # Nhập môn Công nghệ thông tin (4 TC)
    "CSC10012": 1,   # Cơ sở lập trình (4 TC)
    "MTH00009": 1,   # Toán rời rạc (4 TC)
    "CSC10014": 1,   # Tư duy tính toán (4 TC)
    "CSC10004": 2,   # Cấu trúc dữ liệu và giải thuật (4 TC)
    "MTH00058": 2,   # Toán học tổ hợp (4 TC)
    "BAA00101": 2,   # Triết học Mác – Lênin (3 TC)
    "CSC10003": 3,   # Phương pháp lập trình hướng đối tượng (4 TC)
    "CSC10008": 3,   # Mạng máy tính (4 TC)
    "MTH00005": 3,   # Vi tích phân 1 (4 TC)
}

# --- TEST CASE 2: Sinh viên K2025 hoàn thành 4 Kỳ (16 môn - 58 TC) ---
TEST_CASE_2 = {
    # Kì 1
    "CSC00004": 1,   # Nhập môn Công nghệ thông tin (4 TC)
    "CSC10012": 1,   # Cơ sở lập trình (4 TC)
    "MTH00009": 1,   # Toán rời rạc (4 TC)
    "CSC10121": 1,   # Kỹ năng mềm (3 TC)
    # Kì 2
    "BAA00004": 2,   # Pháp luật đại cương (3 TC)
    "MTH00058": 2,   # Toán học tổ hợp (4 TC)
    "CSC10004": 2,   # Cấu trúc dữ liệu và giải thuật (4 TC)
    "PHY00005": 2,   # Vật lý đại cương 1 (3 TC)
    # Kì 3
    "CSC10003": 3,   # Phương pháp lập trình hướng đối tượng (4 TC)
    "MTH00005": 3,   # Vi tích phân 1 (4 TC)
    "MTH00008": 3,   # Đại số tuyến tính (4 TC)
    "CSC10009": 3,   # Hệ thống máy tính (2 TC)
    # Kì 4
    "CSC10014": 4,   # Tư duy tính toán (4 TC)
    "MTH00006": 4,   # Vi tích phân 2 (4 TC)
    "CSC10008": 4,   # Mạng máy tính (4 TC)
    "BAA00005": 4,   # Kinh tế đại cương (2 TC)
}

# --- TEST CASE 3: Sinh viên mới (K2026 hoặc bắt đầu từ Kỳ 1 - 0 môn đã học) ---
TEST_CASE_3 = {}


def print_banner(title: str):
    print("\n" + "=" * 78)
    print(f" {title}")
    print("=" * 78)


def print_schedule(schedule, title="LỘ TRÌNH HỌC TẬP"):
    total_credits = sum(term.total_credits for term in schedule)
    print(f"\n[+] {title}")
    print(f"[+] Số học kỳ cần học: {len(schedule)} kỳ")
    print(f"[+] Tổng số tín chỉ tích lũy: {total_credits} TC\n")

    for term in schedule:
        print(f"--- HỌC KỲ {term.term} (Tổng: {term.total_credits} TC) ---")
        if term.courses:
            for c in term.courses:
                print(f"   [{c.course_id:<10}] {c.name:<40} ({c.credits} TC) [Nhóm: {c.group_id}]")
        else:
            print("   (Không có môn học)")
        print()


def print_group_credit_summary(schedule, completed_courses, groups=None):
    """
    In Bảng tính tiến độ tích lũy tín chỉ chi tiết theo từng nhóm học phần trong CTĐT.
    Kiểm tra chỉ tiêu từng nhóm và điều kiện tốt nghiệp toàn khóa.
    """
    if groups is None:
        groups = []

    current_term = max(completed_courses.values()) if completed_courses else 0
    from collections import defaultdict
    sched_by_group = defaultdict(list)
    for t in schedule:
        for c in t.courses:
            sched_by_group[c.group_id].append((t.term, c))

    print("\n" + "=" * 108)
    print("  BẢNG TỔNG HỢP TIẾN ĐỘ TÍCH LŨY TÍN CHỈ THEO TỪNG NHÓM HỌC PHẦN (CTĐT)")
    print("=" * 108)
    print(f"{'STT':<4} {'Mã nhóm':<15} {'Tên nhóm học phần':<38} {'Chỉ tiêu':>9} {'Đã học':>8} {'Kế hoạch':>9} {'Tổng tích lũy':>14}  {'Đánh giá'}")
    print("-" * 108)

    tot_req = 0
    tot_past = 0
    tot_future = 0
    tot_all = 0
    all_groups_passed = True

    for idx, g in enumerate(groups, start=1):
        sched = sched_by_group.get(g.id, [])
        past_cr = sum(c.credits for term, c in sched if term <= current_term)
        fut_cr = sum(c.credits for term, c in sched if term > current_term)
        all_cr = past_cr + fut_cr
        req = g.credits_target
        tot_req += req
        tot_past += past_cr
        tot_future += fut_cr
        tot_all += all_cr

        if all_cr == req:
            status = "✓ Đạt chuẩn (100%)"
        elif all_cr > req:
            status = f"✓ Đạt chuẩn (+{all_cr - req} TC)"
        else:
            status = f"[-] Thiếu {req - all_cr} TC"
            all_groups_passed = False

        short_desc = (g.description[:35] + "...") if len(g.description) > 35 else g.description
        print(f"{idx:02d}   {g.id:<15} {short_desc:<38} {req:>6} TC {past_cr:>5} TC {fut_cr:>6} TC {all_cr:>11} TC  {status}")

    # Xử lý các môn ngoài CTĐT (nếu có)
    if "NGOAI_CTDT" in sched_by_group:
        sched = sched_by_group["NGOAI_CTDT"]
        past_cr = sum(c.credits for term, c in sched if term <= current_term)
        fut_cr = sum(c.credits for term, c in sched if term > current_term)
        all_cr = past_cr + fut_cr
        tot_past += past_cr
        tot_future += fut_cr
        tot_all += all_cr
        print(f"--   {'NGOAI_CTDT':<15} {'Môn học ngoài CTĐT (Kỹ năng mềm)':<38} {'0':>6} TC {past_cr:>5} TC {fut_cr:>6} TC {all_cr:>11} TC  ✓ Hoàn thành")

    print("-" * 108)
    if all_groups_passed and tot_all >= tot_req:
        eval_final = "✓ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP"
    else:
        eval_final = "[-] CHƯA ĐỦ ĐIỀU KIỆN (Tín chỉ từng nhóm chưa đạt chuẩn)"
    print(f"     {'TỔNG CỘNG TOÀN KHÓA':<53} {tot_req:>6} TC {tot_past:>5} TC {tot_future:>6} TC {tot_all:>11} TC  {eval_final}")
    print("=" * 108 + "\n")


def run_scenario_1(groups, courses, case_num="2", cohort_override=None):
    """
    KỊCH BẢN 1: QUY HOẠCH TOÀN KHÓA VỚI 100% RÀNG BUỘC NGHIÊM NGẶT (OPTIMAL)
    """
    print_banner("KỊCH BẢN 1: QUY HOẠCH TOÀN KHÓA VỚI 100% RÀNG BUỘC NGHIÊM NGẶT")

    # Chọn Test Case
    if case_num == "1":
        completed_courses = TEST_CASE_1
        case_name = "Test Case 1 (Hoàn thành Năm 1: 10 môn - 39 TC)"
        default_cohort = 2025
    elif case_num == "2":
        completed_courses = TEST_CASE_2
        case_name = "Test Case 2 (Hoàn thành 4 Kỳ: 16 môn - 58 TC)"
        default_cohort = 2025
    else:
        completed_courses = TEST_CASE_3
        case_name = "Test Case 3 (Sinh viên mới: 0 môn)"
        default_cohort = 2026

    student_cohort = cohort_override if cohort_override is not None else default_cohort

    config_std = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=list(completed_courses.keys())
    )

    print(f"[i] Hồ sơ sinh viên: {case_name}")
    print(f"[i] Khóa đào tạo   : K{student_cohort}")
    print(f"[i] Đã hoàn thành  : {len(completed_courses)} môn")
    print(f"[i] Bộ giải CP-SAT : 9-bitmask (8 ràng buộc cơ sở + Phân định khóa sinh viên)\n")

    t0 = time.perf_counter()
    output_std = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config_std,
        cohort=student_cohort,
        completed_courses=completed_courses,
        constraint_mask="111111111" if completed_courses else "11111111",
        num_terms=12,
        terms_per_year=3,
        time_limit_seconds=15.0,
        auto_fallback=False
    )
    t_solve = time.perf_counter() - t0

    print(f"[+] Trạng thái Solver : {output_std.status} (Thời gian giải: {t_solve:.2f}s)")

    if output_std.status in ("OPTIMAL", "FEASIBLE"):
        current_term = max(completed_courses.values()) if completed_courses else 0
        total_credits = sum(term.total_credits for term in output_std.schedule)
        print(f"[+] Lộ trình tối ưu toàn diện ({len(output_std.schedule)} học kỳ, {total_credits} / 118 TC):\n")

        for term in output_std.schedule:
            term_num = term.term
            year_num = (term_num - 1) // 3 + 1
            term_in_year = (term_num - 1) % 3 + 1

            if term_num <= current_term:
                tag = f"[ĐÃ HOÀN THÀNH - NĂM {year_num} HK{term_in_year}]"
                prefix = "  ✓"
            elif term.total_credits > 0:
                tag = f"[KẾ HOẠCH QUY HOẠCH - NĂM {year_num} HK{term_in_year}]"
                prefix = "  →"
            else:
                tag = "[ĐÃ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP]"
                prefix = "   "

            print(f"--- HỌC KỲ {term_num:02d} ({term.total_credits:2d} TC) {tag} ---")
            if term.courses:
                for c in term.courses:
                    print(f"{prefix} [{c.course_id:<10}] {c.name:<38} ({c.credits} TC) [Nhóm: {c.group_id}]")
            else:
                print("   (Không có môn học - Chương trình đào tạo đã hoàn tất)")
            print()

        # Bảng tính tín chỉ chi tiết theo từng nhóm CTĐT
        print_group_credit_summary(output_std.schedule, completed_courses, groups=groups)

        # Xuất file kết quả
        try:
            json_path = export_schedule_to_json(output_std, file_path="lo_trinh_tot_nghiep.json")
            print(f"[+] Đã lưu lộ trình ra file JSON: {json_path}")
        except Exception as e:
            print(f"[-] Không thể ghi file JSON: {e}")

    else:
        print("\n[-] Không tìm thấy nghiệm khả thi! Đang chẩn đoán nguyên nhân xung đột...")
        report = diagnose_infeasibility(groups=groups, courses=courses, config=config_std, num_terms=12)
        print(report)


def run_scenario_2(groups, courses):
    """
    KỊCH BẢN 2: THỬ THÁCH MODULE 4 - TỰ ĐỘNG CHẨN ĐOÁN & FALLBACK KHI INFEASIBLE
    """
    print_banner("KỊCH BẢN 2: DEMO MODULE 4 (KHI SINH VIÊN BỊ INFEASIBLE DO SIẾT TRẦN 8 TC)")
    print("Mô phỏng: Sinh viên đăng ký tối đa 8 TC/kỳ (không đủ tải cho CTĐT 118 TC trong 12 kỳ)")

    config_tight = SolverConfig(
        min_credits_per_term=4,
        max_credits_per_term=8,
        max_terms=12,
        completed_courses=[]
    )

    t0 = time.perf_counter()
    output_fallback = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config_tight,
        constraint_mask="11111111",
        num_terms=12,
        terms_per_year=3,
        time_limit_seconds=5.0,
        auto_fallback=True
    )
    t_solve = time.perf_counter() - t0

    print(f"\n[-] Trạng thái giải ban đầu: {output_fallback.status} (Thời gian xử lý: {t_solve:.2f}s)")
    if output_fallback.error_message:
        print(output_fallback.error_message)

    if output_fallback.schedule:
        print_schedule(output_fallback.schedule, "LỘ TRÌNH CỨU NGUY (FALLBACK SCHEDULE) ĐÃ ĐƯỢC NỚI LỎNG")
        print_group_credit_summary(output_fallback.schedule, completed_courses={}, groups=groups)
    else:
        # Nếu chưa tìm được nghiệm nới lỏng mức thấp, áp dụng khuyến nghị nâng trần lên 16 TC/kỳ
        print("\n[+] ÁP DỤNG PHƯƠNG ÁN CỨU NGUY ĐỀ XUẤT: Nâng trần tín chỉ lên 16 TC/kỳ để hoàn thành CTĐT...")
        cfg_rescue = SolverConfig(
            min_credits_per_term=4,
            max_credits_per_term=16,
            max_terms=12,
            completed_courses=[]
        )
        output_rescue = solve_academic_plan(
            groups=groups,
            courses=courses,
            config=cfg_rescue,
            constraint_mask="11111111",
            num_terms=12,
            terms_per_year=3,
            time_limit_seconds=5.0,
            auto_fallback=False
        )
        if output_rescue.status in ("OPTIMAL", "FEASIBLE"):
            print_schedule(output_rescue.schedule, "LỘ TRÌNH CỨU NGUY (FALLBACK SCHEDULE) SAU KHI NỚI LỎNG TRẦN TÍN CHỈ (16 TC/KỲ)")
            print_group_credit_summary(output_rescue.schedule, completed_courses={}, groups=groups)


def main():
    print_banner("HỆ THỐNG QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP CÁ NHÂN HÓA (CP-SAT)")
    print(" Module 3 (Nhân): Solver Modeling & 8-Bitmask Constraints")
    print(" Module 4 (Ngọc): Solver Engine & Fallback Relaxation")

    parser = argparse.ArgumentParser(description="Hệ thống quy hoạch lộ trình tốt nghiệp cá nhân hóa (CP-SAT)")
    parser.add_argument("--case", type=str, default="2", choices=["1", "2", "3"], help="Lựa chọn Test Case (1: Đã học Năm 1, 2: Đã học 4 kỳ [Mặc định], 3: Sinh viên mới 0 môn)")
    parser.add_argument("--cohort", type=int, default=None, help="Khóa sinh viên (ví dụ: 2023, 2024, 2025, 2026). Mặc định theo Test Case.")
    parser.add_argument("--demo", "--fallback", dest="demo_only", action="store_true", help="Chỉ chạy Kịch bản 2: Fallback Relaxation khi Infeasible")
    parser.add_argument("--plan-only", dest="plan_only", action="store_true", help="Chỉ chạy Kịch bản 1: Quy hoạch lộ trình chuẩn")
    args = parser.parse_args()

    # Nạp dữ liệu học phần và kế hoạch mở môn từ MVP
    base_dir = CURRENT_DIR / "mvp"
    groups, courses = load_curriculum_and_offerings(
        ctdt_path=base_dir / "ctdt_test_cn_cntt.json",
        mo_hp_path=base_dir / "ke_hoach_mo_hp.json",
        dependencies_path=base_dir / "dependencies.json",
        filter_no_offerings=True
    )

    if args.demo_only:
        run_scenario_2(groups, courses)
    elif args.plan_only:
        run_scenario_1(groups, courses, case_num=args.case, cohort_override=args.cohort)
    else:
        run_scenario_1(groups, courses, case_num=args.case, cohort_override=args.cohort)
        run_scenario_2(groups, courses)


if __name__ == "__main__":
    main()
