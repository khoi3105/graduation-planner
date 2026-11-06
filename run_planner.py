"""
TỆP THỰC THI CHÍNH: QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP CÁ NHÂN HÓA (12 HỌC KỲ)
File: ComputationalThinking_Group3/run_planner.py
Chạy lệnh:
    python run_planner.py          # Chạy Test Case 2 (Mặc định: SV K2025 đã học 4 kỳ)
    python run_planner.py --case 1 # Chạy Test Case 1 (SV K2025 đã học Năm 1)
    python run_planner.py --case 2 # Chạy Test Case 2 (SV K2025 đã học 4 kỳ)
    python run_planner.py --demo   # Chạy Kịch bản Demo Module 4 (Fallback Relaxation khi Infeasible)

Tính năng:
  - Tiếp nhận Khóa sinh viên (cohort: 2023, 2024, 2025, 2026,...).
  - Tiếp nhận danh sách môn đã học (dạng List mã môn hoặc Dict {mã_môn: học_kỳ}).
  - Tự động phân định:
      + Học kỳ quá khứ: Ghim chính xác các môn đã học vào kỳ tương ứng.
      + Học kỳ tương lai: CP-SAT tự động tối ưu hóa lộ trình cho các môn còn lại.
  - Xuất toàn diện lộ trình 12 học kỳ (từ Kỳ 1 đến Kỳ 12).
  - Bảng tổng hợp tiến độ tích lũy tín chỉ theo từng nhóm học phần CTĐT.
  - Tự động xuất file kết quả lo_trinh_tot_nghiep.json.
"""

import sys
import time
from pathlib import Path

# Đảm bảo đường dẫn import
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
# CÁC TEST CASE ĐẦU VÀO MẪU (SINH VIÊN KHÓA 2025)
# =============================================================================
STUDENT_COHORT = 2025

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
# Kì 1: Nhập môn CNTT, CSLT, Toán rời rạc, Kỹ năng mềm
# Kì 2: Pháp luật đại cương, Toán tổ hợp, Cấu trúc dữ liệu và giải thuật, Vật lý đại cương 1
# Kì 3: Phương pháp lập trình hướng đối tượng, Vi tích phân 1, Đại số tuyến tính, Hệ thống máy tính
# Kì 4: Tư duy tính toán, Vi tích phân 2, Mạng Máy Tính, Kinh tế đại cương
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


def print_banner(title: str):
    print("\n" + "=" * 78)
    print(f"  {title}")
    print("=" * 78)


def print_schedule(schedule, title="LỘ TRÌNH HỌC TẬP"):
    total_credits = sum(term.total_credits for term in schedule)
    print(f"\n[+] {title}")
    print(f"[+] Số học kỳ cần học: {len(schedule)} kỳ")
    print(f"[+] Tổng số tín chỉ tích lũy: {total_credits} TC\n")

    for term in schedule:
        print(f"--- HỌC KỲ {term.term} (Tổng: {term.total_credits} TC) ---")
        for c in term.courses:
            print(f"   [{c.course_id:<10}] {c.name:<40} ({c.credits} TC) [Nhóm: {c.group_id}]")
        print()


def print_group_credit_summary(schedule, completed_courses, groups=None):
    """
    In Bảng tính tiến độ tích lũy tín chỉ chi tiết theo từng nhóm học phần trong CTĐT.
    Sử dụng trực tiếp List[Group] đã được convert_data.py chiết xuất.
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

        short_desc = (g.description[:35] + "...") if len(g.description) > 35 else g.description
        print(f"{idx:02d}   {g.id:<15} {short_desc:<38} {req:>6} TC {past_cr:>5} TC {fut_cr:>6} TC {all_cr:>11} TC  {status}")

    # Xử lý các môn nằm ngoài CTĐT (nếu có)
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
    eval_final = "✓ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP" if tot_all >= tot_req else "[-] CHƯA ĐỦ ĐIỀU KIỆN"
    print(f"     {'TỔNG CỘNG TOÀN KHÓA':<53} {tot_req:>6} TC {tot_past:>5} TC {tot_future:>6} TC {tot_all:>11} TC  {eval_final}")
    print("=" * 108 + "\n")


def run_fallback_demo(groups=None, courses=None):
    """
    Demo Module 4: Tự động chẩn đoán và nới lỏng ràng buộc khi Infeasible do trần tín chỉ thấp.
    """
    print_banner("KỊCH BẢN DEMO MODULE 4: TỰ ĐỘNG CHẨN ĐOÁN & FALLBACK KHI INFEASIBLE")
    print("Mô phỏng: Sinh viên đăng ký tối đa 8 TC/kỳ (không đủ tải cho CTĐT 118 TC trong 12 kỳ)")

    config_tight = SolverConfig(
        min_credits_per_term=4,
        max_credits_per_term=8,
        max_terms=12,
        completed_courses=[]
    )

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

    print(f"\n[-] Trạng thái giải ban đầu: {output_fallback.status}")
    if output_fallback.error_message:
        print(output_fallback.error_message)

    if output_fallback.schedule:
        print_schedule(output_fallback.schedule, "LỘ TRÌNH CỨU NGUY (FALLBACK SCHEDULE) ĐÃ ĐƯỢC NỚI LỎNG")


def main():
    print_banner("HỆ THỐNG QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP CÁ NHÂN HÓA (CP-SAT)")

    # =========================================================================
    # 1. NẠP DỮ LIỆU ĐỐI TƯỢNG TỪ MVP QUA CONVERT_DATA.PY (LIST[GROUP], LIST[COURSE])
    # =========================================================================
    base_dir = CURRENT_DIR / "mvp"
    groups, courses = load_curriculum_and_offerings(
        ctdt_path=base_dir / "ctdt_test_cn_cntt.json",
        mo_hp_path=base_dir / "ke_hoach_mo_hp.json"
    )

    # Kiểm tra cờ chạy fallback demo
    if "--demo" in sys.argv or "--fallback" in sys.argv:
        run_fallback_demo(groups, courses)
        return

    # Lựa chọn Test Case (Mặc định: Test Case 2)
    selected_case = "2"
    if len(sys.argv) >= 3 and sys.argv[1] == "--case":
        selected_case = sys.argv[2]

    if selected_case == "1":
        COMPLETED_COURSES = TEST_CASE_1
        case_name = "Test Case 1 (Hoàn thành Năm 1: 10 môn)"
    else:
        COMPLETED_COURSES = TEST_CASE_2
        case_name = "Test Case 2 (Hoàn thành 4 Kỳ: 16 môn)"

    config = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=list(COMPLETED_COURSES.keys())
    )

    print(f"[i] Kịch bản chạy : {case_name}")
    print(f"[i] Khóa sinh viên : {STUDENT_COHORT}")
    print(f"[i] Số môn đã học  : {len(COMPLETED_COURSES)} môn")
    print(f"[i] Đang giải bài toán quy hoạch toàn khóa (12 học kỳ) bằng CP-SAT...\n")

    # =========================================================================
    # 2. GIẢI BÀI TOÁN BẰNG CONSTRAINTS_ENGINE (DÙNG TRỰC TIẾP GROUPS & COURSES)
    # =========================================================================
    # Sử dụng mã nhị phân 9-bit ("111111111" = 511) để kích hoạt:
    # 8 luật cơ bản + Bit 8 (COHORT_SCHEDULE: phân định khóa & ghim môn quá khứ)
    start_time = time.time()
    output = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config,
        cohort=STUDENT_COHORT,
        completed_courses=COMPLETED_COURSES,
        constraint_mask="111111111",
        num_terms=12,
        terms_per_year=3,
        time_limit_seconds=15.0
    )
    elapsed = time.time() - start_time

    # =========================================================================
    # 3. XUẤT TOÀN DIỆN LỘ TRÌNH 12 HỌC KỲ
    # =========================================================================
    print(f"[+] Trạng thái giải: {output.status} (Thời gian: {elapsed:.2f}s)")

    if output.status in ("OPTIMAL", "FEASIBLE"):
        # Tính kỳ hiện tại của sinh viên
        current_term = max(COMPLETED_COURSES.values()) if COMPLETED_COURSES else 0
        total_accumulated = sum(t.total_credits for t in output.schedule)

        print(f"[+] Tổng tín chỉ tích lũy toàn khóa: {total_accumulated} / 118 TC")
        print(f"[+] Lộ trình hiển thị từ Học kỳ 1 đến Học kỳ 12:\n")

        for t_sched in output.schedule:
            term_num = t_sched.term
            year_num = (term_num - 1) // 3 + 1
            term_in_year = (term_num - 1) % 3 + 1

            if term_num <= current_term:
                tag = f"[ĐÃ HOÀN THÀNH - NĂM {year_num} HK{term_in_year}]"
                prefix = "  ✓"
            elif t_sched.total_credits > 0:
                tag = f"[KẾ HOẠCH QUY HOẠCH - NĂM {year_num} HK{term_in_year}]"
                prefix = "  →"
            else:
                tag = "[ĐÃ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP]"
                prefix = "   "

            print(f"--- HỌC KỲ {term_num:02d} ({t_sched.total_credits:2d} TC) {tag} ---")

            if t_sched.courses:
                for c in t_sched.courses:
                    print(f"{prefix} [{c.course_id:<10}] {c.name:<38} ({c.credits} TC) [{c.group_id}]")
            else:
                print("   (Không có môn học - Chương trình đào tạo đã hoàn thành)")
            print()

        # In Bảng tính tín chỉ chi tiết theo từng nhóm ngành trong CTĐT
        print_group_credit_summary(output.schedule, COMPLETED_COURSES, groups=groups)

        # Xuất lộ trình ra file JSON
        try:
            json_path = export_schedule_to_json(output, file_path="lo_trinh_tot_nghiep.json")
            print(f"[+] Đã lưu lộ trình ra file JSON thành công: {json_path}\n")
        except Exception as e:
            print(f"[-] Không thể xuất JSON: {e}\n")

    else:
        print("\n[-] Bài toán vô nghiệm! Đang chẩn đoán nguyên nhân xung đột...")
        report = diagnose_infeasibility(config=config, num_terms=12)
        print(report)


if __name__ == "__main__":
    main()
