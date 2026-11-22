"""
TỆP THỰC THI CHÍNH: QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP BẰNG CONSTRAINTS_ENGINE (CP-SAT)
File: ComputationalThinking_Group3/run_planner.py

Cách sử dụng:
    # 1. Chế độ MVP (Mặc định: chỉ chạy 1 kết quả tối ưu cho sinh viên, không chạy kịch bản phụ)
    python run_planner.py
    python run_planner.py --showmvp --case 2
    python run_planner.py --case 3               # Sinh viên mới (0 môn)
    python run_planner.py --case 1               # Sinh viên đã học Năm 1

    # 2. Chế độ Showcase (Trình diễn toàn bộ tất cả 6 kịch bản kiểm thử của hệ thống)
    python run_planner.py --showcase

    # 3. Tùy chọn nâng cao
    python run_planner.py --cohort 2024          # Tùy chọn khóa sinh viên
    python run_planner.py --program dai_tra      # Chương trình: clc, dai_tra, tieng_anh
    python run_planner.py --demo                 # Chỉ chạy kịch bản cứu nguy Fallback
"""

import sys
import argparse
from pathlib import Path

# Đảm bảo nhận diện gói constraints_engine, mvp và tests
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

# Đặt mã hóa UTF-8 cho Windows Terminal
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from mvp.convert_data import load_curriculum_and_offerings
from constraints_engine.flags import ConstraintBit

# Nạp các Test Cases từ thư mục chuẩn tests/cases/
from tests.cases import (
    DEFAULT_COHORT,
    TEST_CASE_1,
    TEST_CASE_2,
    TEST_CASE_3,
    TEST_CASES,
    get_test_case,
)

# Nạp các kịch bản kiểm thử và hàm hiển thị từ tests/
from tests.cases.display import (
    print_banner,
    print_schedule,
    print_group_credit_summary,
    selected_courses,
    course_term_map,
    check,
)
from tests.scenarios import (
    run_scenario_1,
    run_scenario_2,
    run_scenario_3,
    run_scenario_4,
    run_scenario_5,
    run_scenario_6,
    run_showcase,
)


def main():
    print_banner("HỆ THỐNG QUY HOẠCH LỘ TRÌNH TỐT NGHIỆP CÁ NHÂN HÓA (CP-SAT)")

    parser = argparse.ArgumentParser(
        description="Hệ thống quy hoạch lộ trình tốt nghiệp cá nhân hóa (CP-SAT)"
    )

    # Nhóm tham số điều hướng chế độ thực thi (showmvp vs showcase)
    mode_group = parser.add_argument_group("Chế độ thực thi")
    mode_group.add_argument(
        "--showmvp",
        action="store_true",
        default=False,
        help="Chế độ MVP: chỉ xuất 1 kết quả quy hoạch cho sinh viên theo --case đã chọn, không chạy kịch bản phụ (Mặc định).",
    )
    mode_group.add_argument(
        "--showcase",
        action="store_true",
        default=False,
        help="Chế độ Showcase: chạy tuần tự toàn bộ các kịch bản kiểm thử và tính năng mở rộng (Kịch bản 1 đến 6).",
    )

    # Nhóm tham số hồ sơ sinh viên & CTĐT
    config_group = parser.add_argument_group("Thông số sinh viên & CTĐT")
    config_group.add_argument(
        "--case",
        type=str,
        default="2",
        choices=["1", "2", "3"],
        help="Lựa chọn Test Case (1: Đã học Năm 1, 2: Đã học 4 kỳ [Mặc định], 3: Sinh viên mới 0 môn)",
    )
    config_group.add_argument(
        "--cohort",
        type=int,
        default=None,
        help="Khóa sinh viên (ví dụ: 2023, 2024, 2025, 2026). Mặc định theo Test Case.",
    )
    config_group.add_argument(
        "--program",
        type=str,
        default=None,
        choices=["clc", "tieng_anh", "dai_tra"],
        help="Chương trình đào tạo: clc (12 kỳ, 3 kỳ/năm, 10-20 TC), dai_tra (8 kỳ, 2 kỳ/năm, 14-25 TC), tieng_anh",
    )
    config_group.add_argument(
        "--terms",
        type=int,
        default=None,
        help="Số học kỳ tối đa N (Tùy biến linh hoạt theo nhu cầu)",
    )
    config_group.add_argument(
        "--terms-per-year",
        type=int,
        default=None,
        help="Số học kỳ mỗi năm t (Chu kỳ mở môn: 2 hoặc 3 kỳ/năm)",
    )
    config_group.add_argument(
        "--min-credits",
        type=int,
        default=None,
        help="Sàn tín chỉ tối thiểu mỗi kỳ",
    )
    config_group.add_argument(
        "--max-credits",
        type=int,
        default=None,
        help="Trần tín chỉ tối đa mỗi kỳ",
    )
    config_group.add_argument(
        "--bitmask",
        type=str,
        default=f"{ConstraintBit.ALL_STRICT_WITH_COHORT.value:09b}",
        help="Mã bitmask nhị phân hoặc giá trị int của các ràng buộc (Mặc định: 111111111 - đủ 9 ràng buộc).",
    )
    config_group.add_argument(
        "--cohort-strict",
        dest="cohort_strict",
        action="store_true",
        default=True,
        help="Siết chặt niên chế theo từng năm (chỉ học môn mở cho khóa đó [Mặc định: Bật])",
    )
    config_group.add_argument(
        "--fast-track",
        dest="allow_fast_track",
        action="store_true",
        default=False,
        help="Cho phép học vượt môn của năm sau nếu thỏa tiên quyết",
    )
    config_group.add_argument(
        "--ctdt",
        type=str,
        default=None,
        help="Đường dẫn file CTĐT JSON (Mặc định: mvp/ctdt_test_cn_cntt.json)",
    )

    # Cờ tương thích ngược
    compat_group = parser.add_argument_group("Tương thích ngược")
    compat_group.add_argument(
        "--all",
        dest="run_all",
        action="store_true",
        default=False,
        help="Tương đương --showcase: chạy toàn bộ các kịch bản",
    )
    compat_group.add_argument(
        "--demo",
        "--fallback",
        dest="demo_only",
        action="store_true",
        default=False,
        help="Chỉ chạy Kịch bản 2: Fallback Relaxation khi Infeasible",
    )
    compat_group.add_argument(
        "--plan-only",
        dest="plan_only",
        action="store_true",
        default=False,
        help="Tương đương --showmvp: chỉ chạy Kịch bản 1 (Quy hoạch tối ưu)",
    )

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
        if (CURRENT_DIR / ctdt_path).exists():
            ctdt_path = (CURRENT_DIR / ctdt_path).resolve()
        elif Path(ctdt_path).resolve().exists():
            ctdt_path = Path(ctdt_path).resolve()
        else:
            ctdt_path = (CURRENT_DIR / ctdt_path).resolve()

    groups, courses = load_curriculum_and_offerings(
        ctdt_path=ctdt_path,
        mo_hp_path=base_dir / "ke_hoach_mo_hp.json",
        dependencies_path=base_dir / "dependencies.json",
        filter_no_offerings=True,
    )

    is_strict = args.cohort_strict and not args.allow_fast_track
    allow_fast_track = not is_strict

    # Điều phối thực thi:
    # 1. Chế độ Showcase (khi có --showcase hoặc --all)
    if args.showcase or args.run_all:
        run_showcase(
            groups=groups,
            courses=courses,
            case_num=args.case,
            cohort_override=args.cohort,
            num_terms=num_terms,
            terms_per_year=terms_per_year,
            min_credits=min_credits,
            max_credits=max_credits,
            program_name=prog_name,
            constraint_mask=args.bitmask,
            allow_fast_track=allow_fast_track,
        )
    # 2. Chế độ chỉ Demo Fallback (khi có --demo / --fallback)
    elif args.demo_only:
        run_scenario_2(groups, courses)
    # 3. Chế độ Show MVP (Mặc định hoặc khi có --showmvp / --case X / --plan-only):
    #    Chỉ chạy 1 kết quả duy nhất cho case tương ứng, không chạy các kịch bản phụ.
    else:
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
            constraint_mask=args.bitmask,
        )


if __name__ == "__main__":
    main()
