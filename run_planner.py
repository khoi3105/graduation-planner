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
from typing import Optional, List, Dict, Any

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
    load_equivalent_courses,
)
from constraints_engine.preprocessor import prepare_academic_data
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


def selected_courses(output, config) -> set:
    """Tập môn đã học (đã đỗ trước đó + được xếp trong lộ trình) để kiểm chứng ràng buộc."""
    scheduled = {c.course_id for term in output.schedule for c in term.courses}
    return set(config.completed_courses) | scheduled


def course_term_map(output) -> dict:
    """Ánh xạ mã môn -> học kỳ được xếp (đánh số từ 1)."""
    return {c.course_id: term.term for term in output.schedule for c in term.courses}


def check(label: str, condition: bool):
    """In kết quả một phép kiểm chứng PASS/FAIL."""
    print(f"   [{'PASS' if condition else 'FAIL'}] {label}")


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


def run_scenario_1(
    groups,
    courses,
    case_num: str = "2",
    cohort_override: Optional[int] = None,
    num_terms: int = 12,
    terms_per_year: int = 3,
    min_credits: int = 10,
    max_credits: int = 20,
    program_name: str = "Chương trình Chất lượng cao (CLC)",
    allow_fast_track: bool = True,
):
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
        min_credits_per_term=min_credits,
        max_credits_per_term=max_credits,
        max_terms=num_terms,
        completed_courses=list(completed_courses.keys())
    )

    print(f"[i] Chương trình    : {program_name}")
    print(f"[i] Hồ sơ sinh viên: {case_name}")
    print(f"[i] Khóa đào tạo   : K{student_cohort}")
    print(f"[i] Đã hoàn thành  : {len(completed_courses)} môn")
    mode_str = "Niên chế từng năm (Cohort-strict: Tuân thủ tuyệt đối mở môn cho từng khóa)" if not allow_fast_track else "Học vượt tối đa tải tín chỉ (Fast-track)"
    print(f"[i] Chế độ niên chế : {mode_str}")
    print(f"[i] Bộ giải CP-SAT : 9-bitmask (8 ràng buộc cơ sở + Phân định khóa sinh viên & Chu kỳ mở môn)\n")

    from constraints_engine.preprocessor import detect_past_debt_courses
    c_to_id = {c.id: idx for idx, c in enumerate(courses)}
    cur_term_val = max(completed_courses.values()) if completed_courses else 0
    _, debt_info_list = detect_past_debt_courses(
        courses=courses,
        completed_courses=completed_courses,
        course_to_id=c_to_id,
        current_term=cur_term_val,
        terms_per_year=terms_per_year,
        cohort=student_cohort
    )
    if debt_info_list:
        print(f"[!] PHÁT HIỆN {len(debt_info_list)} MÔN CHƯA HOÀN THÀNH TỪ CÁC KỲ TRƯỚC (MÔN NỢ):")
        for d in debt_info_list:
            print(f"    [-] Môn [{d['course_id']}] {d['course_name']} ({d['credits']} TC): Nợ từ Kỳ {d['origin_term']} -> Bắt buộc xếp học lại ở Kỳ {d['target_term']} (khi khóa nhỏ tuổi hơn học).")
        print()

    term_limits = {}
    if not allow_fast_track:
        from constraints_engine.preprocessor import build_availability_matrix
        sem_map = {f"HK{i+1}": i for i in range(num_terms)}
        O_mat = build_availability_matrix(
            courses, 
            c_to_id, 
            sem_map, 
            terms_per_year=terms_per_year, 
            cohort=student_cohort, 
            allow_fast_track=False)
        for t in range(cur_term_val, num_terms):
            avail_cr = sum(c.credits for c in courses if O_mat[c_to_id[c.id], t] == 1 and c.id not in completed_courses)
            if 0 < avail_cr < min_credits:
                term_limits[t] = (avail_cr, max_credits)

    t0 = time.perf_counter()
    output_std = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config_std,
        cohort=student_cohort,
        completed_courses=completed_courses,
        constraint_mask="111111111",
        num_terms=num_terms,
        terms_per_year=terms_per_year,
        allow_fast_track=allow_fast_track,
        term_credit_limits=term_limits,
        time_limit_seconds=15.0,
        auto_fallback=False
    )
    t_solve = time.perf_counter() - t0

    print(f"[+] Trạng thái Solver : {output_std.status} (Thời gian giải: {t_solve:.2f}s)")

    if output_std.status in ("OPTIMAL", "FEASIBLE"):
        current_term = max(completed_courses.values()) if completed_courses else 0
        total_credits = sum(term.total_credits for term in output_std.schedule)
        print(f"[+] Lộ trình tối ưu toàn diện ({len(output_std.schedule)} học kỳ, {total_credits} / 118 TC):\n")

        scheduled_course_ids = {c.course_id for t in output_std.schedule for c in t.courses}
        past_passed = set()
        cum_credits_so_far = sum(c.credits for c in courses if c.id in completed_courses)

        for term in output_std.schedule:
            term_num = term.term
            year_num = (term_num - 1) // terms_per_year + 1
            term_in_year = (term_num - 1) % terms_per_year + 1
            is_senior_term = cum_credits_so_far >= 100 and term_num > current_term

            if term_num <= current_term:
                tag = f"[ĐÃ HOÀN THÀNH - NĂM {year_num} HK{term_in_year}]"
                prefix = "  ✓"
            elif term.total_credits > 0:
                senior_note = " [★ GIAI ĐOẠN ĐỦ >= 100 TC: ĐĂNG KÝ LINH HOẠT < 6 TC]" if is_senior_term else ""
                tag = f"[KẾ HOẠCH QUY HOẠCH - NĂM {year_num} HK{term_in_year}]{senior_note}"
                prefix = "  →"
            else:
                tag = "[ĐÃ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP]"
                prefix = "   "

            print(f"--- HỌC KỲ {term_num:02d} ({term.total_credits:2d} TC) {tag} ---")
            if term.courses:
                for c in term.courses:
                    is_debt = any(d["course_id"] == c.course_id for d in debt_info_list) and term_num > current_term
                    debt_suffix = " [★ HỌC LẠI CÙNG KHÓA ĐÀN EM]" if is_debt else ""
                    print(f"{prefix} [{c.course_id:<10}] {c.name:<38} ({c.credits} TC) [Nhóm: {c.group_id}]{debt_suffix}")

                # Phân tích cơ chế chọn môn & xem xét bỏ môn nếu vượt trần max_credits
                if term_num > current_term:
                    t_idx = term_num - 1
                    from constraints_engine.preprocessor import build_availability_matrix
                    sem_map = {f"HK{i+1}": i for i in range(num_terms)}
                    O_matrix = build_availability_matrix(
                        courses, c_to_id, sem_map,
                        terms_per_year=terms_per_year,
                        cohort=student_cohort,
                        allow_fast_track=allow_fast_track
                    )
                    eligible = []
                    for c_obj in courses:
                        if c_obj.id not in scheduled_course_ids or c_obj.id in past_passed:
                            continue
                        c_idx = c_to_id[c_obj.id]
                        if O_matrix[c_idx, t_idx] == 1 and all(p in past_passed for p in c_obj.prerequisites):
                            eligible.append(c_obj)

                    selected_ids = {c.course_id for c in term.courses}
                    dropped = [c for c in eligible if c.id not in selected_ids]
                    tot_open_cr = sum(c.credits for c in eligible)

                    if not dropped:
                        print(f"      [✓ Cơ chế chọn môn]: Chọn toàn bộ {len(eligible)} môn có mở ({tot_open_cr} TC ≤ Trần {max_credits} TC). Bỏ: 0 môn.")
                    else:
                        drop_desc = ", ".join(f"{c.name} ({c.credits} TC)" for c in dropped)
                        if tot_open_cr > max_credits:
                            print(f"      [! Cơ chế chọn môn]: Tổng môn mở phù hợp: {len(eligible)} môn ({tot_open_cr} TC) > Trần {max_credits} TC.")
                            print(f"          → Xem xét bỏ {len(dropped)} môn: {drop_desc}.")
                            print(f"          → Giữ lại {len(selected_ids)} môn đạt {term.total_credits} TC (sát trần {max_credits} TC, bỏ {len(dropped)} môn).")
                        else:
                            print(f"      [! Cơ chế chọn môn]: Tổng môn mở phù hợp: {len(eligible)} môn ({tot_open_cr} TC ≤ Trần {max_credits} TC).")
                            print(f"          → Dời {len(dropped)} môn: {drop_desc} sang kỳ sau để cân đối tải toàn khóa.")
                            print(f"          → Giữ lại {len(selected_ids)} môn đạt {term.total_credits} TC.")
            else:
                print("   (Không có môn học - Chương trình đào tạo đã hoàn tất)")
            print()

            for c in term.courses:
                past_passed.add(c.course_id)
            cum_credits_so_far += term.total_credits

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
        report = diagnose_infeasibility(groups=groups, courses=courses, config=config_std, num_terms=num_terms)
        print(report)


def run_scenario_2(groups, courses):
    """
    KỊCH BẢN 2: THỬ THÁCH MODULE 4 - TỰ ĐỘNG CHẨN ĐOÁN & FALLBACK KHI INFEASIBLE
    """
    print_banner("KỊCH BẢN 2: DEMO MODULE 4 (KHI SINH VIÊN BỊ INFEASIBLE DO SIẾT TRẦN 8 TC)")
    print("Mô phỏng: Sinh viên đăng ký tối đa 8 TC/kỳ (không đủ tải cho CTĐT 118 TC trong 12 kỳ)")
    print("ConflictAnalysisLayer: Giai đoạn 1 (Fast Pre-Check) phát hiện ngay -> Giai đoạn 2 sinh lộ trình cứu nguy")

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
    print(" Module 3 (Nhân): Solver Modeling & 9-Bitmask Constraints")
    print(" Module 4 (Ngọc): Solver Engine & Fallback Relaxation")

    parser = argparse.ArgumentParser(description="Hệ thống quy hoạch lộ trình tốt nghiệp cá nhân hóa (CP-SAT)")
    parser.add_argument("--case", type=str, default="2", choices=["1", "2", "3"], help="Lựa chọn Test Case (1: Đã học Năm 1, 2: Đã học 4 kỳ [Mặc định], 3: Sinh viên mới 0 môn)")
    parser.add_argument("--cohort", type=int, default=None, help="Khóa sinh viên (ví dụ: 2023, 2024, 2025, 2026). Mặc định theo Test Case.")
    parser.add_argument("--program", type=str, default=None, choices=["clc", "tieng_anh", "dai_tra"], help="Chương trình đào tạo: clc (Chất lượng cao, 12 kỳ, 3 kỳ/năm, 10-20 TC), tieng_anh (Tăng cường Tiếng Anh), dai_tra (Đại trà, 8 kỳ, 2 kỳ/năm, 14-25 TC)")
    parser.add_argument("--terms", type=int, default=None, help="Số học kỳ tối đa N (Tùy biến linh hoạt theo nhu cầu)")
    parser.add_argument("--terms-per-year", type=int, default=None, help="Số học kỳ mỗi năm t (Chu kỳ mở môn: 2 hoặc 3 kỳ/năm)")
    parser.add_argument("--min-credits", type=int, default=None, help="Sàn tín chỉ tối thiểu mỗi kỳ")
    parser.add_argument("--max-credits", type=int, default=None, help="Trần tín chỉ tối đa mỗi kỳ")
    parser.add_argument("--cohort-strict", dest="cohort_strict", action="store_true", default=True, help="Siết chặt niên chế theo từng năm (chỉ học môn mở cho khóa đó [Mặc định: Bật])")
    parser.add_argument("--fast-track", dest="allow_fast_track", action="store_true", default=False, help="Cho phép học vượt môn của năm sau nếu thỏa tiên quyết")
    parser.add_argument("--all", dest="run_all", action="store_true", help="Chạy toàn bộ cả Kịch bản 1 (Quy hoạch tối ưu) và Kịch bản 2 (Demo Fallback)")
    parser.add_argument("--demo", "--fallback", dest="demo_only", action="store_true", help="Chỉ chạy Kịch bản 2: Fallback Relaxation khi Infeasible")
    parser.add_argument("--plan-only", dest="plan_only", action="store_true", help="Chỉ chạy Kịch bản 1: Quy hoạch lộ trình chuẩn")
    parser.add_argument("--ctdt", type=str, default=None, help="Đường dẫn file CTĐT JSON (Mặc định: mvp/ctdt_test_cn_cntt.json)")
    args = parser.parse_args()

    # Phân giải thông số chương trình đào tạo linh hoạt (không hardcode)
    prog_key = (args.program or "clc").lower()
    if prog_key == "dai_tra":
        prog_name = "Chương trình Đại trà (Chuẩn)"
        def_terms = 8
        def_tpy = 2
        def_min_c = 14
        def_max_c = 25
    else:
        prog_name = "Chương trình Chất lượng cao (CLC)"
        def_terms = 12
        def_tpy = 3
        def_min_c = 10
        def_max_c = 20

    # Cho phép override từng tham số độc lập
    num_terms = args.terms if args.terms is not None else def_terms
    terms_per_year = args.terms_per_year if args.terms_per_year is not None else def_tpy
    min_credits = args.min_credits if args.min_credits is not None else def_min_c
    max_credits = args.max_credits if args.max_credits is not None else def_max_c

    # Nạp dữ liệu học phần và kế hoạch mở môn từ MVP
    base_dir = CURRENT_DIR / "mvp"
    ctdt_path = Path(args.ctdt) if args.ctdt else (base_dir / "ctdt_test_cn_cntt.json")
    if not ctdt_path.is_absolute():
        ctdt_path = (CURRENT_DIR / ctdt_path).resolve()
    groups, courses = load_curriculum_and_offerings(
        ctdt_path=ctdt_path,
        mo_hp_path=base_dir / "ke_hoach_mo_hp.json",
        dependencies_path=base_dir / "dependencies.json",
        filter_no_offerings=True
    )

    # Điều phối thực thi:
    # - Nếu có --demo/--fallback: Chỉ chạy Scenario 2.
    # - Nếu có --all hoặc chạy không đối số (len(sys.argv) == 1): Chạy cả 2 kịch bản.
    # - Mặc định khi có cờ tham số (ví dụ: --case 3): Chỉ chạy Kịch bản 1 của case đó.
    should_run_scenario_2 = args.demo_only or args.run_all or (len(sys.argv) == 1)
    should_run_scenario_1 = not args.demo_only

    is_strict = args.cohort_strict and not args.allow_fast_track
    allow_fast_track = not is_strict

    if should_run_scenario_1:
        run_scenario_1(
            groups=groups,
            courses=courses,
            case_num=args.case,
            cohort_override=args.cohort,
            num_terms=num_terms,
            terms_per_year=terms_per_year,
            min_credits=min_credits,
            max_credits=max_credits,
            program_name=prog_name,
            allow_fast_track=allow_fast_track,
        )

    if should_run_scenario_2:
        run_scenario_2(groups, courses)

    # =========================================================================
    # KỊCH BẢN 3: HỌC PHẦN TƯƠNG ĐƯƠNG (EQUIVALENCE MAPPING - NHIỆM VỤ 1)
    # =========================================================================
    print_banner("KỊCH BẢN 3: HỌC PHẦN TƯƠNG ĐƯƠNG (SOS1 + QUY ĐỔI TÍN CHỈ VÀO NHÓM ĐÍCH)")
    equivalent_groups = load_equivalent_courses()
    print(f"Đã nạp {len(equivalent_groups)} nhóm tương đương từ mvp/equivalent_courses.json")
    print("Sinh viên đã đỗ 2 mã cũ ngoài danh mục: MTH00003 (Vi tích phân 1B) và CTT101 (Cấu trúc dữ liệu và giải thuật)")

    config_eq = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=["MTH00003", "CTT101"],
        equivalent_groups=equivalent_groups,
    )
    output_eq = solve_academic_plan(
        config=config_eq, constraint_mask="11111111",
        num_terms=12, terms_per_year=3, time_limit_seconds=15.0, auto_fallback=True
    )
    print(f"[+] Trạng thái Solver : {output_eq.status}")
    if output_eq.status in ("OPTIMAL", "FEASIBLE"):
        bundle_eq = prepare_academic_data(config=config_eq, num_terms=12, terms_per_year=3)
        # Chỉ đếm các môn có trong danh mục: mã cũ đã đỗ được quy đổi sang mã mới nên không tính 2 lần
        scheduled_eq = {c.course_id for term in output_eq.schedule for c in term.courses}
        violated = [
            eg.equivalent_id for eg in equivalent_groups
            if sum(1 for cid in eg.courses if cid in scheduled_eq and cid in bundle_eq["course_to_id"]) > 1
        ]
        check(f"Cả {len(equivalent_groups)} nhóm tương đương: tối đa 1 môn trong danh mục được tích lũy", not violated)
        for note in bundle_eq["equivalent_notes"]:
            print(f"   [i] {note}")
        passed = lambda cid: bundle_eq["P"][bundle_eq["course_to_id"][cid]] == 1  # noqa: E731
        check("MTH00005 (thay thế MTH00003 đã đỗ) được tính là đã hoàn thành", passed("MTH00005"))
        check("CSC10004 (thay thế CTT101 đã đỗ) được tính là đã hoàn thành", passed("CSC10004"))
        check("Mã cũ MTH00003, CTT101 không bị nạp thành môn ngoài CTĐT",
              not ({"MTH00003", "CTT101"} & set(bundle_eq["course_to_id"])))
    elif output_eq.error_message:
        print(output_eq.error_message)

    # =========================================================================
    # KỊCH BẢN 4: SINH VIÊN GHIM MÔN HỢP LỆ (PINNED COURSES - NHIỆM VỤ 2)
    # =========================================================================
    print_banner("KỊCH BẢN 4: SINH VIÊN GHIM MÔN CSC14003 (CƠ SỞ AI) VÀO KỲ 3")
    config_pin = SolverConfig(
        min_credits_per_term=10, max_credits_per_term=20, max_terms=12,
        pinned_courses={"CSC14003": 3},
    )
    output_pin = solve_academic_plan(
        config=config_pin, constraint_mask="11111111",
        num_terms=12, terms_per_year=3, time_limit_seconds=15.0, auto_fallback=True
    )
    print(f"[+] Trạng thái Solver : {output_pin.status}")
    if output_pin.status in ("OPTIMAL", "FEASIBLE"):
        check("CSC14003 được xếp đúng Kỳ 3", course_term_map(output_pin).get("CSC14003") == 3)
        print_schedule(output_pin.schedule, "LỘ TRÌNH VỚI MÔN GHIM")
    elif output_pin.error_message:
        print(output_pin.error_message)

    # =========================================================================
    # KỊCH BẢN 5: GHIM XUNG ĐỘT TIÊN QUYẾT -> POST-SOLVE FALLBACK (NHIỆM VỤ 2 + 3)
    # =========================================================================
    print_banner("KỊCH BẢN 5: GHIM CSC14003 VÀO KỲ 2 (CHƯA KỊP HỌC XONG CHUỖI TIÊN QUYẾT)")
    print("Trường có mở lớp CSC14003 ở Kỳ 2 nên vượt qua Pre-Check; CP-SAT trả INFEASIBLE do tiên quyết")
    config_bad_pin = SolverConfig(
        min_credits_per_term=10, max_credits_per_term=20, max_terms=12,
        pinned_courses={"CSC14003": 2},
    )
    output_bad_pin = solve_academic_plan(
        config=config_bad_pin, constraint_mask="11111111",
        num_terms=12, terms_per_year=3, time_limit_seconds=15.0, auto_fallback=True
    )
    print(f"[-] Trạng thái giải ban đầu: {output_bad_pin.status}")
    if output_bad_pin.error_message:
        print(output_bad_pin.error_message)
    if output_bad_pin.schedule:
        print_schedule(output_bad_pin.schedule, "LỘ TRÌNH CỨU NGUY (ĐÃ GỠ GHIM GÂY XUNG ĐỘT)")

    # =========================================================================
    # KỊCH BẢN 6: FAST PRE-CHECK CHẶN NGAY - KHÔNG GỌI CP-SAT (NHIỆM VỤ 3, GIAI ĐOẠN 1)
    # =========================================================================
    print_banner("KỊCH BẢN 6: FAST PRE-CHECK (GIAI ĐOẠN 1) - BÁO LỖI NGHIỆP VỤ TỨC THÌ")
    print("6a) Chỉ có 3 học kỳ: thiếu dung lượng tín chỉ, quá tải kỳ, chuỗi tiên quyết dài hơn 3 kỳ")
    t0 = time.perf_counter()
    output_pre = solve_academic_plan(
        config=SolverConfig(min_credits_per_term=10, max_credits_per_term=20, max_terms=3),
        constraint_mask="11111111", num_terms=3, terms_per_year=3,
        time_limit_seconds=15.0, auto_fallback=False, pre_check=True
    )
    print(f"[+] Phản hồi sau {time.perf_counter() - t0:.2f}s (không chạy CP-SAT): {output_pre.status}")
    print(output_pre.error_message)

    print("6b) Ghim sai: môn không tồn tại và môn bị đóng lớp ở kỳ ghim")
    output_invalid_pin = solve_academic_plan(
        config=SolverConfig(
            min_credits_per_term=10, max_credits_per_term=20, max_terms=12,
            pinned_courses={"CSC14003": 1, "XYZ99999": 2},
        ),
        constraint_mask="11111111", num_terms=12, terms_per_year=3,
        time_limit_seconds=15.0, auto_fallback=True
    )
    print(output_invalid_pin.error_message)


if __name__ == "__main__":
    main()
