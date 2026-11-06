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
)
from mvp.schema import SolverConfig


def print_banner(title: str):
    print("\n" + "=" * 70)
    print(f" {title}")
    print("=" * 70)


def main():
    print_banner("HỆ THỐNG QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP CÁ NHÂN HÓA (CP-SAT)")
    print("Đang nạp dữ liệu từ thư mục 'mvp/' và giải bài toán...")

    # 1. Cấu hình sinh viên mẫu (Tùy chọn)
    config = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=20,
        max_terms=12,
        completed_courses=[]  # Danh sách mã môn sinh viên đã học trước đó nếu có (vd: ["CSC10001", "MTH00001"])
    )

    # 2. Giải bài toán với toàn bộ ràng buộc nghiêm ngặt (chuỗi nhị phân "11111111")
    # Bạn cũng có thể truyền mã số 255 hoặc ConstraintBit.ALL_STRICT
    output = solve_academic_plan(
        config=config,
        constraint_mask="11111111",
        num_terms=12,
        terms_per_year=3,
        time_limit_seconds=15.0
    )

    print(f"\n[+] Kết quả giải: {output.status}")

    # 3. Hiển thị lộ trình nếu tìm thấy nghiệm
    if output.status in ("OPTIMAL", "FEASIBLE"):
        total_credits = sum(term.total_credits for term in output.schedule)
        print(f"[+] Số học kỳ cần học: {len(output.schedule)} kỳ")
        print(f"[+] Tổng số tín chỉ tích lũy: {total_credits} TC\n")

        for term in output.schedule:
            print(f"--- HỌC KỲ {term.term} (Tổng: {term.total_credits} TC) ---")
            for c in term.courses:
                print(f"   [{c.course_id:<10}] {c.name:<40} ({c.credits} TC) [Nhóm: {c.group_id}]")
            print()
    else:
        print("\n[-] Bài toán vô nghiệm! Đang tiến hành tự động chẩn đoán nguyên nhân...")
        report = diagnose_infeasibility(config=config, num_terms=12)
        print(report)


if __name__ == "__main__":
    main()
