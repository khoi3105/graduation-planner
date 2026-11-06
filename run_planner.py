"""
TỆP THỰC THI MẪU: QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP BẰNG CONSTRAINTS_ENGINE
File: ComputationalThinking_Group3/run_planner.py
Chạy: python run_planner.py
"""

import sys
import time
from pathlib import Path

# Đảm bảo nhận diện gói constraints_engine và mvp
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

# Đặt mã hóa UTF-8 cho terminal Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from constraints_engine import (
    solve_academic_plan,
    ConstraintBit,
    diagnose_infeasibility,
    export_schedule_to_json,
)
from mvp.schema import SolverConfig


def print_banner(title: str):
    print("\n" + "=" * 70)
    print(f" {title}")
    print("=" * 70)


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


def main():
    print_banner("HỆ THỐNG QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP CÁ NHÂN HÓA (CP-SAT)")
    print("Module 3 (Nhân): Solver Modeling & 8-Bitmask Constraints")
    print("Module 4 (Ngọc): Solver Engine & Fallback Relaxation")

    # =========================================================================
    # KỊCH BẢN 1: GIẢI LỘ TRÌNH CHUẨN NGHIÊM NGẶT (OPTIMAL)
    # =========================================================================
    print_banner("KỊCH BẢN 1: QUY HOẠCH TOÀN KHÓA VỚI 100% RÀNG BUỘC NGHIÊM NGẶT")
    config_std = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=[]
    )

    t0 = time.perf_counter()
    output_std = solve_academic_plan(
        config=config_std,
        constraint_mask="11111111",  # ALL_STRICT
        num_terms=12,
        terms_per_year=3,
        time_limit_seconds=15.0,
        auto_fallback=False
    )
    t_solve = time.perf_counter() - t0

    print(f"[+] Trạng thái Solver : {output_std.status} (Thời gian giải: {t_solve:.2f}s)")
    if output_std.status in ("OPTIMAL", "FEASIBLE"):
        print_schedule(output_std.schedule, "LỘ TRÌNH TỐI ƯU TOÀN DIỆN")

    # =========================================================================
    # KỊCH BẢN 2: THỬ THÁCH MODULE 4 - TỰ ĐỘNG CHẨN ĐOÁN & FALLBACK KHI INFEASIBLE
    # =========================================================================
    print_banner("KỊCH BẢN 2: DEMO MODULE 4 (KHI SINH VIÊN BỊ INFEASIBLE DO SIẾT TRẦN 8 TC)")
    print("Mô phỏng: Sinh viên đăng ký tối đa 8 TC/kỳ (không đủ tải cho CTĐT 118 TC trong 12 kỳ)")

    config_tight = SolverConfig(
        min_credits_per_term=4,
        max_credits_per_term=8,
        max_terms=12,
        completed_courses=[]
    )

    # Chạy bộ giải với cờ tự động Fallback Relaxation (Module 4)
    output_fallback = solve_academic_plan(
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
    # 3. Hiển thị lộ trình nếu tìm thấy nghiệm
    if output_std.status in ("OPTIMAL", "FEASIBLE"):
        total_credits = sum(term.total_credits for term in output_std.schedule)
        print(f"[+] Số học kỳ cần học: {len(output_std.schedule)} kỳ")
        print(f"[+] Tổng số tín chỉ tích lũy: {total_credits} TC\n")
        json_path = export_schedule_to_json(output_std, file_path="lo_trinh_tot_nghiep.json")
        for term in output_std.schedule:
            print(f"--- HỌC KỲ {term.term} (Tổng: {term.total_credits} TC) ---")
            for c in term.courses:
                print(f"   [{c.course_id:<10}] {c.name:<40} ({c.credits} TC) [Nhóm: {c.group_id}]")
            print()
        print(f"[+] Đã lưu lộ trình ra file JSON thành công: {json_path}\n")
    else:
        print("\n[-] Bài toán vô nghiệm! Đang tiến hành tự động chẩn đoán nguyên nhân...")
        report = diagnose_infeasibility(config=config_std, num_terms=12)
        print(report)


if __name__ == "__main__":
    main()
