#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script: test_all_cn.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Mục đích:
  Chạy kiểm thử tự động toàn bộ các file CTĐT JSON trong thư mục Data/curriculum/cn/
  bằng cách thực thi script chính run_planner.py cho Test Case 2 và Test Case 3.

Cách sử dụng:
  python test_all_cn.py                     # Chạy kiểm thử tất cả các chuyên ngành cho cả Case 2 và Case 3
  python test_all_cn.py --case 2            # Chỉ chạy Case 2
  python test_all_cn.py --case 3            # Chỉ chạy Case 3
  python test_all_cn.py --major ktpm        # Chỉ chạy chuyên ngành Kỹ thuật phần mềm
  python test_all_cn.py --verbose           # In toàn bộ log chi tiết của từng lượt chạy run_planner.py
  pytest test_all_cn.py                     # Tương thích hoàn toàn với pytest
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# Thiết lập đường dẫn thư mục gốc và Data/curriculum/cn
ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "Data" / "curriculum"
CN_DIR = DATA_DIR / "cn"
PLANNER_SCRIPT = ROOT_DIR / "run_planner.py"

# Đặt mã hóa UTF-8 cho Windows Terminal
if sys.platform == "win32":
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass


def get_all_cn_json_files() -> List[Path]:
    """Lấy danh sách tất cả file JSON trong thư mục Data/curriculum/cn/."""
    if not CN_DIR.exists():
        raise FileNotFoundError(f"Thư mục không tồn tại: {CN_DIR}")

    files = sorted(list(CN_DIR.glob("*.json")))
    if not files:
        raise FileNotFoundError(f"Không tìm thấy file .json nào trong: {CN_DIR}")
    return files


def run_single_test(
    ctdt_path: Path, case_num: str, verbose: bool = False
) -> Dict[str, Any]:
    """
    Thực thi run_planner.py với một file CTĐT và case chỉ định.
    Trả về dict kết quả: status, solve_time, total_credits, terms, is_success, output.
    """
    cmd = [
        sys.executable,
        str(PLANNER_SCRIPT),
        "--ctdt",
        str(ctdt_path),
        "--case",
        case_num,
    ]

    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    duration = time.perf_counter() - t0

    output = proc.stdout
    errors = proc.stderr

    # Phân tích kết quả từ output
    is_success = proc.returncode == 0
    solver_status = "UNKNOWN"
    total_credits = None
    terms_count = None

    status_match = re.search(r"\[\+] Trạng thái Solver\s*:\s*([A-Za-z_]+)", output)
    if status_match:
        solver_status = status_match.group(1).strip()

    credits_match = re.search(
        r"Lộ trình tối ưu toàn diện \((\d+)\s+học kỳ,\s*(\d+)\s*/\s*(\d+)\s*TC\)", output
    )
    if credits_match:
        terms_count = int(credits_match.group(1))
        total_credits = int(credits_match.group(2))

    passed_check = (
        is_success
        and solver_status in ("OPTIMAL", "FEASIBLE")
        and "✓ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP" in output
    )

    if verbose:
        print(f"\n--- LOG OUTPUT [{ctdt_path.name} | Case {case_num}] ---")
        print(output)
        if errors:
            print("[STDERR]:", errors)
        print("--- END LOG ---\n")

    return {
        "file": ctdt_path.name,
        "case": case_num,
        "success": passed_check,
        "solver_status": solver_status,
        "total_credits": total_credits,
        "terms": terms_count,
        "duration": duration,
        "raw_output": output,
        "raw_errors": errors,
    }


def run_all_tests(
    cases: Optional[List[str]] = None,
    major_filter: Optional[str] = None,
    verbose: bool = False,
) -> bool:
    """Chạy toàn bộ bài test cho tất cả các file JSON trong folder cn."""
    if cases is None:
        cases = ["2", "3"]

    json_files = get_all_cn_json_files()
    if major_filter:
        json_files = [f for f in json_files if major_filter in f.stem]
        if not json_files:
            print(f"[!] Không tìm thấy file JSON nào khớp với bộ lọc major: '{major_filter}'")
            return False

    print("=" * 95)
    print("  KIỂM THỬ QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP TRÊN TẤT CẢ CÁC CHUYÊN NGÀNH (CP-SAT)")
    print(f"  Thư mục CTĐT:    {CN_DIR}")
    print(f"  Script chính:    {PLANNER_SCRIPT.name}")
    print(f"  Số file kiểm thử: {len(json_files)} file")
    print(f"  Các Test Case:   {', '.join([f'Case {c}' for c in cases])}")
    print("=" * 95)

    results: List[Dict[str, Any]] = []
    all_passed = True

    for idx, fpath in enumerate(json_files, start=1):
        print(f"\n[{idx:02d}/{len(json_files):02d}] Đang kiểm thử: {fpath.name}")
        for c in cases:
            case_desc = "SV đã học 4 kỳ (K2025)" if c == "2" else "SV mới vào trường (K2026)"
            sys.stdout.write(f"   * Chạy Case {c} ({case_desc})... ")
            sys.stdout.flush()

            res = run_single_test(fpath, c, verbose=verbose)
            results.append(res)

            if res["success"]:
                cr_str = f"{res['total_credits']} TC" if res["total_credits"] else ""
                print(f"✓ PASS ({res['solver_status']}, {cr_str}, {res['duration']:.2f}s)")
            else:
                all_passed = False
                print(f"✗ FAILED ({res['solver_status']}, {res['duration']:.2f}s)")
                if not verbose:
                    print(f"     [!] Lỗi ngắn: {res['raw_errors'][:120] if res['raw_errors'] else 'Không đạt điều kiện tốt nghiệp'}")

    # Bảng tổng kết
    print("\n" + "=" * 95)
    print("  BẢNG TỔNG HỢP KẾT QUẢ KIỂM THỬ TẤT CẢ CHUYÊN NGÀNH (FOLDER CN)")
    print("=" * 95)
    print(f"{'STT':<4} {'File CTĐT':<25} {'Case':<6} {'Solver':<10} {'Tín chỉ':<10} {'Số kỳ':<8} {'Thời gian':<10} {'Kết quả'}")
    print("-" * 95)

    for i, r in enumerate(results, start=1):
        status_sym = "✓ PASS" if r["success"] else "✗ FAIL"
        cr_str = f"{r['total_credits']} TC" if r["total_credits"] is not None else "-"
        terms_str = f"{r['terms']} kỳ" if r["terms"] is not None else "-"
        time_str = f"{r['duration']:.2f}s"
        print(f"{i:02d}   {r['file']:<25} Case {r['case']:<2} {r['solver_status']:<10} {cr_str:<10} {terms_str:<8} {time_str:<10} {status_sym}")

    print("=" * 95)
    total_runs = len(results)
    passed_runs = sum(1 for r in results if r["success"])
    print(f"Tổng cộng: {passed_runs}/{total_runs} lượt kiểm thử THÀNH CÔNG (100% PASS: {all_passed}).")
    print("=" * 95 + "\n")

    return all_passed


# --- HỖ TRỢ CHẠY PYTEST ---
def test_all_cn_majors_case_2_and_3():
    """Hàm test chuẩn để pytest có thể tự động phát hiện và chạy."""
    success = run_all_tests(cases=["2", "3"], verbose=False)
    assert success, "Một hoặc nhiều chuyên ngành không vượt qua bài kiểm tra Case 2 & 3!"


def main():
    parser = argparse.ArgumentParser(
        description="Kiểm thử tất cả các file CTĐT JSON trong folder cn bằng run_planner.py (Case 2 và 3)"
    )
    parser.add_argument(
        "--case",
        "-c",
        type=str,
        default="both",
        choices=["2", "3", "both", "all"],
        help="Chọn Test Case để chạy: 2, 3, hoặc both (mặc định: cả 2 và 3)",
    )
    parser.add_argument(
        "--major",
        "-m",
        type=str,
        default=None,
        help="Lọc chuyên ngành cụ thể theo tên (ví dụ: ktpm, khmt, cntt...)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="In chi tiết log output của run_planner.py cho từng lượt chạy",
    )

    args = parser.parse_args()

    if args.case in ("both", "all"):
        cases = ["2", "3"]
    else:
        cases = [args.case]

    success = run_all_tests(
        cases=cases, major_filter=args.major, verbose=args.verbose
    )

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
