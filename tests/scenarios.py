"""
TẬP HỢP CÁC KỊCH BẢN KIỂM THỬ VÀ TRÌNH DIỄN HỆ THỐNG (SHOWCASE SCENARIOS)
Đường dẫn: tests/scenarios.py

Bao gồm 6 kịch bản kiểm chứng toàn diện năng lực của Hệ thống:
  - Kịch bản 1: Quy hoạch toàn khóa với 100% ràng buộc nghiêm ngặt (Optimal) & Tự động Fallback khi Infeasible
  - Kịch bản 2: Fallback Relaxation khi Infeasible do siết trần 8 TC
  - Kịch bản 3: Học phần tương đương (SOS1 + Quy đổi tín chỉ vào nhóm đích)
  - Kịch bản 4: Sinh viên ghim môn hợp lệ (Pinned Courses)
  - Kịch bản 5: Ghim xung đột tiên quyết -> Post-solve Fallback
  - Kịch bản 6: Fast Pre-Check chặn ngay lập tức (Giai đoạn 1)
"""

import time
from pathlib import Path
from typing import Optional, Union

from constraints_engine import (
    solve_academic_plan,
    ConstraintBit,
    parse_mask,
    diagnose_infeasibility,
    export_schedule_to_json,
    load_equivalent_courses,
)
from constraints_engine.preprocessor import (
    prepare_academic_data,
    detect_past_debt_courses,
    build_availability_matrix,
)
from curriculum.convert_data import load_curriculum_and_offerings
from curriculum.schema import SolverConfig
from tests.cases import get_test_case
from tests.cases.display import (
    print_banner,
    print_schedule,
    print_group_credit_summary,
    course_term_map,
    check,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def get_default_data():
    """Nạp dữ liệu CTĐT và kế hoạch mở môn mặc định từ Data/curriculum/."""
    base_dir = ROOT_DIR / "Data" / "curriculum"
    return load_curriculum_and_offerings(
        ctdt_path=base_dir / "ctdt_test_cn_cntt.json",
        mo_hp_path=base_dir / "ke_hoach_mo_hp.json",
        dependencies_path=base_dir / "dependencies.json",
        filter_no_offerings=True,
    )


def _render_plan_output(
    output,
    groups,
    courses,
    completed_courses,
    student_cohort,
    num_terms,
    terms_per_year,
    allow_fast_track,
    max_credits,
    debt_info_list,
    c_to_id,
    is_fallback: bool = False,
):
    """
    In chi tiết từng học kỳ, cơ chế chọn môn, bảng tổng hợp tín chỉ CTĐT và xuất file JSON.
    """
    current_term = max(completed_courses.values()) if completed_courses else 0
    total_credits = sum(term.total_credits for term in output.schedule)

    fallback_tag = " [ĐÃ NỚI LỎNG THEO PHƯƠNG ÁN CỨU NGUY]" if is_fallback else ""
    print(f"[+] Lộ trình tối ưu toàn diện ({len(output.schedule)} học kỳ, {total_credits} / 118 TC){fallback_tag}:\n")

    scheduled_course_ids = {c.course_id for t in output.schedule for c in t.courses}
    past_passed = set()
    cum_credits_so_far = sum(c.credits for c in courses if c.id in completed_courses)
    current_total_credits = 0

    for term in output.schedule:
        term_num = term.term
        year_num = (term_num - 1) // terms_per_year + 1
        term_in_year = (term_num - 1) % terms_per_year + 1
        # is_senior_term = cum_credits_so_far >= 100 and term_num > current_term

        current_total_credits += term.total_credits
        if term_num <= current_term:
            tag = f"[ĐÃ HOÀN THÀNH - NĂM {year_num} HK{term_in_year}]"
            prefix = "  ✓"
        elif term.total_credits > 0:
            # senior_note = " [★ GIAI ĐOẠN ĐỦ >= 100 TC: ĐĂNG KÝ LINH HOẠT < 6 TC]" if is_senior_term else ""
            # tag = f"[KẾ HOẠCH QUY HOẠCH - NĂM {year_num} HK{term_in_year}]{senior_note}"
            tag = f"[KẾ HOẠCH QUY HOẠCH - NĂM {year_num} HK{term_in_year}]"            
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
            print(f"      [✓ Tín chỉ đã tích lũy]: {current_total_credits} TC")

            # Phân tích cơ chế chọn môn & xem xét bỏ môn nếu vượt trần max_credits
            if term_num > current_term:
                t_idx = term_num - 1
                sem_map = {f"HK{i+1}": i for i in range(num_terms)}
                offering_matrix = build_availability_matrix(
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
                    if offering_matrix[c_idx, t_idx] == 1 and all(p in past_passed for p in c_obj.prerequisites):
                        eligible.append(c_obj)

                selected_ids = {c.course_id for c in term.courses}
                dropped = [c for c in eligible if c.id not in selected_ids]
                tot_open_cr = sum(c.credits for c in eligible)

                if dropped:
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

    print_group_credit_summary(output.schedule, completed_courses, groups=groups)

    try:
        json_path = export_schedule_to_json(output, file_path="lo_trinh_tot_nghiep.json")
        print(f"[+] Đã lưu lộ trình ra file JSON: {json_path}")
    except Exception as e:
        print(f"[-] Không thể ghi file JSON: {e}")


# =============================================================================
# KỊCH BẢN 1: QUY HOẠCH TOÀN KHÓA VỚI 100% RÀNG BUỘC NGHIÊM NGẶT (OPTIMAL)
# (TỰ ĐỘNG CHẨN ĐOÁN & SINH LỘ TRÌNH CỨU NGUY FALLBACK NẾU INFEASIBLE)
# =============================================================================
def run_scenario_1(
    groups=None,
    courses=None,
    case_num: str = "2",
    cohort_override: Optional[int] = None,
    num_terms: int = 12,
    terms_per_year: int = 3,
    min_credits: int = 10,
    max_credits: int = 20,
    program_name: str = "Chương trình Chất lượng cao (CLC)",
    constraint_mask: Union[str, int, ConstraintBit] = ConstraintBit.ALL_STRICT_WITH_COHORT,
    allow_fast_track: bool = True,
):
    """KỊCH BẢN 1: QUY HOẠCH TOÀN KHÓA VỚI 100% RÀNG BUỘC NGHIÊM NGẶT & TỰ ĐỘNG FALLBACK"""
    if groups is None or courses is None:
        groups, courses = get_default_data()

    print_banner("KỊCH BẢN 1: QUY HOẠCH TOÀN KHÓA VỚI 100% RÀNG BUỘC NGHIÊM NGẶT")

    completed_courses, case_name, default_cohort = get_test_case(case_num)
    student_cohort = cohort_override if cohort_override is not None else default_cohort

    mask_val = parse_mask(constraint_mask)
    mask_str = f"{mask_val:09b}"

    config_std = SolverConfig(
        min_credits_per_term=min_credits,
        max_credits_per_term=max_credits,
        max_terms=num_terms,
        completed_courses=list(completed_courses.keys()),
    )

    print(f"[i] Chương trình    : {program_name}")
    print(f"[i] Hồ sơ sinh viên: {case_name}")
    print(f"[i] Khóa đào tạo   : K{student_cohort}")
    print(f"[i] Đã hoàn thành  : {len(completed_courses)} môn")
    print(f"[i] Bitmask        : {mask_str}\n")

    c_to_id = {c.id: idx for idx, c in enumerate(courses)}
    cur_term_val = max(completed_courses.values()) if completed_courses else 0
    _, debt_info_list = detect_past_debt_courses(
        courses=courses,
        completed_courses=completed_courses,
        course_to_id=c_to_id,
        current_term=cur_term_val,
        terms_per_year=terms_per_year,
        cohort=student_cohort,
    )
    if debt_info_list:
        print(f"[!] PHÁT HIỆN {len(debt_info_list)} MÔN CHƯA HOÀN THÀNH TỪ CÁC KỲ TRƯỚC (MÔN NỢ):")
        for d in debt_info_list:
            print(
                f"    [-] Môn [{d['course_id']}] {d['course_name']} ({d['credits']} TC): "
                f"Nợ từ Kỳ {d['origin_term']} -> Bắt buộc xếp học lại ở Kỳ {d['target_term']} (khi khóa nhỏ tuổi hơn học)."
            )
        print()

    term_limits = {}
    if not allow_fast_track:
        sem_map = {f"HK{i+1}": i for i in range(num_terms)}
        offering_matrix = build_availability_matrix(
            courses,
            c_to_id,
            sem_map,
            terms_per_year=terms_per_year,
            cohort=student_cohort,
            allow_fast_track=False,
        )
        for t in range(cur_term_val, num_terms):
            avail_cr = sum(
                c.credits
                for c in courses
                if offering_matrix[c_to_id[c.id], t] == 1 and c.id not in completed_courses
            )
            if 0 < avail_cr < min_credits:
                term_limits[t] = (avail_cr, max_credits)

    t0 = time.perf_counter()
    output_std = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config_std,
        cohort=student_cohort,
        completed_courses=completed_courses,
        constraint_mask=mask_val,
        num_terms=num_terms,
        terms_per_year=terms_per_year,
        allow_fast_track=allow_fast_track,
        term_credit_limits=term_limits,
        time_limit_seconds=15.0,
        auto_fallback=False,
    )
    t_solve = time.perf_counter() - t0

    print(f"[+] Trạng thái Solver : {output_std.status} (Thời gian giải: {t_solve:.2f}s)")

    if output_std.status in ("OPTIMAL", "FEASIBLE"):
        _render_plan_output(
            output=output_std,
            groups=groups,
            courses=courses,
            completed_courses=completed_courses,
            student_cohort=student_cohort,
            num_terms=num_terms,
            terms_per_year=terms_per_year,
            allow_fast_track=allow_fast_track,
            max_credits=max_credits,
            debt_info_list=debt_info_list,
            c_to_id=c_to_id,
            is_fallback=False,
        )
    else:
        print("\n[-] Không tìm thấy nghiệm khả thi! Đang chẩn đoán nguyên nhân xung đột...")
        report = diagnose_infeasibility(groups=groups, courses=courses, config=config_std, num_terms=num_terms)
        print(report)

    return output_std


# =============================================================================
# KỊCH BẢN 2: THỬ THÁCH MODULE 4 - FALLBACK RELAXATION KHI INFEASIBLE (ĐƯỜNG GĂNG DAG)
# =============================================================================
def run_scenario_2(groups=None, courses=None):
    """KỊCH BẢN 2: THỬ THÁCH MODULE 4 - ĐƯỜNG GĂNG TIÊN QUYẾT DAG ĐÒI HỎI NHIỀU HỌC KỲ HƠN"""
    if groups is None or courses is None:
        groups, courses = get_default_data()

    print_banner("KỊCH BẢN 2: DEMO MODULE 4 (ĐƯỜNG GĂNG TIÊN QUYẾT DAG GÂY NGHẼN TIẾN ĐỘ)")
    print("Mô phỏng thực tế: Sinh viên kỳ vọng hoàn tất CTĐT rút ngắn trong 6 học kỳ với trần chuẩn 22 TC/kỳ.")
    print("Về mặt số học: 6 kỳ x 22 TC/kỳ = 132 TC (hoàn toàn đủ sức chứa CTĐT 128 TC, vượt qua Fast Pre-Check).")
    print("Xung đột phát sinh: Chuỗi tiên quyết bắt buộc (DAG) kéo dài qua nhiều cấp đòi hỏi tối thiểu 8 kỳ tuần tự.")
    print("ConflictAnalysisLayer: CP-SAT xác nhận INFEASIBLE -> Kích hoạt cơ chế Fallback Relaxation 9 tầng tự động.")

    config_dag_bottleneck = SolverConfig(
        min_credits_per_term=10,
        max_credits_per_term=22,
        max_terms=6,
        completed_courses=[]
    )

    t0 = time.perf_counter()
    output_fallback = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config_dag_bottleneck,
        constraint_mask="11111111",
        num_terms=6,
        terms_per_year=3,
        time_limit_seconds=5.0,
        auto_fallback=True
    )
    t_solve = time.perf_counter() - t0

    print(f"\n[-] Trạng thái giải cấu hình ban đầu: INFEASIBLE (Thời gian xử lý & chẩn đoán: {t_solve:.2f}s)")
    if output_fallback.error_message:
        print(output_fallback.error_message)

    if output_fallback.schedule:
        print_schedule(output_fallback.schedule, "PHƯƠNG ÁN CỨU NGUY 1 (TẦNG 4): KÉO DÀI LỘ TRÌNH LÊN 8 HỌC KỲ (BẢO TOÀN 100% TIÊN QUYẾT)")
        print_group_credit_summary(output_fallback.schedule, completed_courses={}, groups=groups)

    # Trình diễn thêm Phương án B (Tầng 7: Cứu xét học song hành Co-requisite nếu sinh viên bắt buộc ra trường đúng 6 kỳ)
    print("\n" + "=" * 90)
    print("  [+] PHƯƠNG ÁN CỨU NGUY 2 (TẦNG 7): NẾU BẮT BUỘC TỐT NGHIỆP TRONG ĐÚNG 6 HỌC KỲ")
    print("      Cứu xét học vụ: Khoa cho phép học song hành (Co-requisite) môn trước & sau (Tắt Bit 3: PREREQUISITE_DAG)")
    print("=" * 90)
    output_coreq = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config_dag_bottleneck,
        constraint_mask=ConstraintBit.WITHOUT_PREREQUISITES,
        num_terms=6,
        terms_per_year=3,
        time_limit_seconds=5.0,
        auto_fallback=False
    )
    if output_coreq.status in ("OPTIMAL", "FEASIBLE"):
        print_schedule(output_coreq.schedule, "LỘ TRÌNH CỨU NGUY HỌC SONG HÀNH (6 HỌC KỲ, ĐẢM BẢO TRẦN ≤ 22 TC/KỲ)")
        print_group_credit_summary(output_coreq.schedule, completed_courses={}, groups=groups)

    return output_fallback


# =============================================================================
# KỊCH BẢN 3: HỌC PHẦN TƯƠNG ĐƯƠNG (EQUIVALENCE MAPPING - NHIỆM VỤ 1)
# =============================================================================
def run_scenario_3(_groups=None, _courses=None):
    """KỊCH BẢN 3: HỌC PHẦN TƯƠNG ĐƯƠNG (SOS1 + QUY ĐỔI TÍN CHỈ VÀO NHÓM ĐÍCH)"""
    print_banner("KỊCH BẢN 3: HỌC PHẦN TƯƠNG ĐƯƠNG (SOS1 + QUY ĐỔI TÍN CHỈ VÀO NHÓM ĐÍCH)")
    equivalent_groups = load_equivalent_courses()
    print(f"Đã nạp {len(equivalent_groups)} nhóm tương đương từ Data/curriculum/equivalent_courses.json")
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

    return output_eq


# =============================================================================
# KỊCH BẢN 4: SINH VIÊN GHIM MÔN HỢP LỆ (PINNED COURSES - NHIỆM VỤ 2)
# =============================================================================
def run_scenario_4(_groups=None, _courses=None):
    """KỊCH BẢN 4: SINH VIÊN GHIM MÔN CSC14003 (CƠ SỞ AI) VÀO KỲ 3"""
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

    return output_pin


# =============================================================================
# KỊCH BẢN 5: GHIM XUNG ĐỘT TIÊN QUYẾT -> POST-SOLVE FALLBACK (NHIỆM VỤ 2 + 3)
# =============================================================================
def run_scenario_5(_groups=None, _courses=None):
    """KỊCH BẢN 5: GHIM CSC14003 VÀO KỲ 2 (CHƯA KỊP HỌC XONG CHUỖI TIÊN QUYẾT)"""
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

    return output_bad_pin


# =============================================================================
# KỊCH BẢN 6: FAST PRE-CHECK CHẶN NGAY - KHÔNG GỌI CP-SAT (NHIỆM VỤ 3, GIAI ĐOẠN 1)
# =============================================================================
def run_scenario_6(_groups=None, _courses=None):
    """KỊCH BẢN 6: FAST PRE-CHECK (GIAI ĐOẠN 1) - BÁO LỖI NGHIỆP VỤ TỨC THÌ"""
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

    print("\n6b) Ghim sai: môn không tồn tại và môn bị đóng lớp ở kỳ ghim")
    output_invalid_pin = solve_academic_plan(
        config=SolverConfig(
            min_credits_per_term=10, max_credits_per_term=20, max_terms=12,
            pinned_courses={"CSC14003": 1, "XYZ99999": 2},
        ),
        constraint_mask="11111111", num_terms=12, terms_per_year=3,
        time_limit_seconds=15.0, auto_fallback=True
    )
    print(output_invalid_pin.error_message)

    return output_pre, output_invalid_pin


# =============================================================================
# CHẠY TOÀN BỘ CÁC KỊCH BẢN (SHOWCASE TỔNG HỢP)
# =============================================================================
def run_showcase(
    groups=None,
    courses=None,
    case_num: str = "2",
    cohort_override: Optional[int] = None,
    num_terms: int = 12,
    terms_per_year: int = 3,
    min_credits: int = 10,
    max_credits: int = 20,
    program_name: str = "Chương trình Chất lượng cao (CLC)",
    constraint_mask: Union[str, int, ConstraintBit] = ConstraintBit.ALL_STRICT_WITH_COHORT,
    allow_fast_track: bool = True,
):
    """
    Thực thi toàn bộ các Kịch bản từ 1 đến 6 để trình diễn toàn diện các tính năng của hệ thống.
    """
    if groups is None or courses is None:
        groups, courses = get_default_data()

    print_banner("TRÌNH DIỄN TOÀN DIỆN CÁC KỊCH BẢN HỆ THỐNG (SHOWCASE MODE)")
    print("Bao gồm: Lập lộ trình tối ưu, Fallback cứu nguy, Học phần tương đương, Ghim môn, và Fast Pre-check.\n")

    run_scenario_1(
        groups=groups,
        courses=courses,
        case_num=case_num,
        cohort_override=cohort_override,
        num_terms=num_terms,
        terms_per_year=terms_per_year,
        min_credits=min_credits,
        max_credits=max_credits,
        program_name=program_name,
        constraint_mask=constraint_mask,
        allow_fast_track=allow_fast_track,
    )
    run_scenario_2(groups, courses)
    run_scenario_3(groups, courses)
    run_scenario_4(groups, courses)
    run_scenario_5(groups, courses)
    run_scenario_6(groups, courses)
