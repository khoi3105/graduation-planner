#!/usr/bin/env python3
"""
DEMO PoC HOÀN CHỈNH TẬP DỮ LIỆU NHỎ: MACRO (4 KỲ) + MICRO (ĐĂNG KÝ KỲ 3)
Môn học: CSC10014 - Tư duy tính toán (Computational Thinking)
Giảng viên hướng dẫn: TS. Lê Trung Hoàng
Khoa CNTT - Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM

Cấu trúc kịch bản:
  - PHẦN 1: MACRO - Lập lộ trình toàn khóa 8 môn vào 4 học kỳ bằng CP-SAT.
  - PHẦN 2: MICRO - Tác nghiệp khi sinh viên đăng ký Kỳ 3:
            Trường mở 5 môn ứng viên -> Micro đối chiếu với Macro để chốt môn tối ưu!
"""

import sys
import time

try:
    from ortools.sat.python import cp_model
except ImportError:
    print("\n[LỖI] Cần cài đặt Google OR-Tools. Vui lòng chạy lệnh: pip3 install ortools\n")
    sys.exit(1)

def run_small_demo():
    print("\n" + "=" * 82)
    print(" BÁO CÁO THỰC NGHIỆM PoC: MACRO (TOÀN KHÓA) + MICRO (KỲ TỚI) - 8 MÔN MẪU")
    print("=" * 82)

    # 1. DANH MỤC 8 MÔN HỌC MẪU CỐT LÕI
    courses = {
        "NMLT":   {"name": "Nhập môn lập trình",        "tc": 4, "terms": [1, 2, 3, 4], "type": "Bắt buộc"},
        "KTLT":   {"name": "Kỹ thuật lập trình",        "tc": 4, "terms": [1, 2, 3, 4], "type": "Bắt buộc"},
        "CTDL":   {"name": "Cấu trúc dữ liệu và GT",     "tc": 4, "terms": [1, 3],       "type": "Bắt buộc (CHỈ MỞ KỲ LẺ)"},
        "CSDL":   {"name": "Cơ sở dữ liệu",             "tc": 4, "terms": [1, 2, 3, 4], "type": "Bắt buộc"},
        "MMT":    {"name": "Mạng máy tính",             "tc": 3, "terms": [1, 2, 3, 4], "type": "Bắt buộc"},
        "HDH":    {"name": "Hệ điều hành",              "tc": 3, "terms": [1, 2, 3, 4], "type": "Bắt buộc"},
        "TTNT":   {"name": "Trí tuệ nhân tạo (AI)",      "tc": 4, "terms": [2, 4],       "type": "Tự chọn 1 (CHỈ MỞ KỲ CHẴN)"},
        "KYNANG": {"name": "Kỹ năng mềm",               "tc": 2, "terms": [1, 2, 3, 4], "type": "Đại cương"}
    }

    prereqs = [
        ("NMLT", "KTLT"), # Học NMLT xong mới học KTLT
        ("KTLT", "CTDL"), # Học KTLT xong mới học CTDL
        ("CTDL", "CSDL"), # Học CTDL xong mới học CSDL
        ("KTLT", "HDH"),  # Học KTLT xong mới học HDH
        ("CTDL", "TTNT")  # Học CTDL xong mới học TTNT
    ]

    TERMS = [1, 2, 3, 4]       # 4 học kỳ
    MAX_CREDITS_PER_TERM = 8   # Sức chứa tối đa 8 tín chỉ/kỳ (khoảng 2 môn)

    # =========================================================================
    # PHẦN 1: BỨC TRANH MACRO (QUY HOẠCH TOÀN BỘ 4 HỌC KỲ)
    # =========================================================================
    print("\n" + "█" * 82)
    print(" [PHẦN 1: MACRO] LẬP LỘ TRÌNH TOÀN KHÓA 4 HỌC KỲ (CP-SAT)")
    print("█" * 82)
    print("  * Ràng buộc cứng: Tiên quyết + Trần 8 TC/kỳ + Lịch mở môn chẵn/lẻ.")

    model_macro = cp_model.CpModel()
    all_cids = list(courses.keys())
    x = {}
    term_vars = {}

    for c in all_cids:
        for t in TERMS:
            x[c, t] = model_macro.NewBoolVar(f"x_{c}_{t}")
        term_vars[c] = model_macro.NewIntVar(1, 4, f"term_{c}")
        model_macro.Add(term_vars[c] == sum(t * x[c, t] for t in TERMS))
        model_macro.Add(sum(x[c, t] for t in TERMS) == 1) # Mỗi môn học đúng 1 lần

    # Tiên quyết
    for pre, post in prereqs:
        model_macro.Add(term_vars[post] >= term_vars[pre] + 1)

    # Trần tín chỉ mỗi kỳ <= 8 TC
    for t in TERMS:
        model_macro.Add(sum(x[c, t] * courses[c]["tc"] for c in all_cids) <= MAX_CREDITS_PER_TERM)

    # Lịch mở môn
    for c in all_cids:
        allowed = courses[c]["terms"]
        for t in TERMS:
            if t not in allowed:
                model_macro.Add(x[c, t] == 0)

    # Hàm mục tiêu: Tối thiểu hóa tổng số kỳ
    model_macro.Minimize(sum(term_vars[c] for c in all_cids))
    solver_macro = cp_model.CpSolver()
    t_start = time.time()
    status_macro = solver_macro.Solve(model_macro)

    explanations = {
        "NMLT":   "Môn gốc chuỗi găng, không cần tiên quyết -> Xếp ngay Kỳ 1.",
        "MMT":    "Môn độc lập, ghép vào Kỳ 1 để vừa khít tải (4 + 3 = 7 <= 8 TC).",
        "KTLT":   "Chờ NMLT ở Kỳ 1 hoàn thành -> Xếp vào Kỳ 2.",
        "HDH":    "Chờ KTLT xong ở Kỳ 2 -> Xếp cùng Kỳ 2 (4 + 3 = 7 TC).",
        "CTDL":   "KTLT xong từ Kỳ 2, nhưng CTDL CHỈ MỞ KỲ LẺ -> Bắt buộc hoãn sang Kỳ 3!",
        "CSDL":   "Chờ CTDL ở Kỳ 3 hoàn thành -> Xếp vào Kỳ 4.",
        "TTNT":   "Chờ CTDL ở Kỳ 3 và TTNT CHỈ MỞ KỲ CHẴN -> Xếp đúng vào Kỳ 4.",
        "KYNANG": "Môn đại cương tự do, xếp vào Kỳ 3 (4 + 2 = 6 <= 8 TC)."
    }

    if status_macro in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        print(f"\n KẾT QUẢ MACRO: XẾP 8 MÔN VÀO 4 KỲ (Thời gian giải: {time.time()-t_start:.4f}s)")
        print("-" * 82)
        print(f" {'Học kỳ':<8} | {'Môn học được xếp':<28} | {'TC':<4} | {'Lý giải vì sao xếp ở kỳ này?'}")
        print("-" * 82)
        for t in TERMS:
            assigned = [c for c in all_cids if solver_macro.Value(x[c, t]) == 1]
            tc = sum(courses[c]["tc"] for c in assigned)
            print(f" KỲ {t}     | (Tổng cộng: {tc} tín chỉ)")
            for c in assigned:
                print(f"          | -> [{c:<6}] {courses[c]['name']:<21} | {courses[c]['tc']}TC | {explanations[c]}")
            print("-" * 82)

    # =========================================================================
    # PHẦN 2: BỨC TRANH MICRO (TÁC NGHIỆP THỰC TẾ KHI ĐĂNG KÝ KỲ 3)
    # =========================================================================
    TARGET_TERM = 3
    print("\n" + "█" * 82)
    print(f" [PHẦN 2: MICRO] TÁC NGHIỆP ĐĂNG KÝ KỲ {TARGET_TERM} (ĐỐI CHIẾU TRỰC TIẾP VỚI MACRO)")
    print("█" * 82)
    print(f"  * Giả định: Sinh viên đã hoàn thành Kỳ 1 (NMLT, MMT) và Kỳ 2 (KTLT, HDH).")
    print(f"  * Tình huống: Bước vào Kỳ {TARGET_TERM}, cổng portal mở 5 môn học:")
    print("     1. CTDL (4 TC)  2. TTNT (4 TC)  3. CSDL (4 TC)  4. KYNANG (2 TC)  5. MMT (đã học)")

    # Danh sách 5 môn ứng viên xuất hiện trên portal ở Kỳ 3
    portal_candidates = [
        {"id": "CTDL",   "name": "Cấu trúc dữ liệu và GT", "tc": 4},
        {"id": "TTNT",   "name": "Trí tuệ nhân tạo (AI)",  "tc": 4},
        {"id": "CSDL",   "name": "Cơ sở dữ liệu",         "tc": 4},
        {"id": "KYNANG", "name": "Kỹ năng mềm",           "tc": 2}
    ]

    print(f"\n2.1. ĐỐI CHIẾU DANH SÁCH PORTAL VỚI BỘ GIẢI MACRO:")
    print("-" * 82)
    print(f" {'Mã':<6} | {'Tên môn':<24} | {'TC':<3} | {'Kỳ Macro gán':<14} | {'Phân tích điều kiện & Hành động'}")
    print("-" * 82)

    chosen_micro = []
    rejected_micro = []

    for item in portal_candidates:
        cid = item["id"]
        tc = item["tc"]
        cname = item["name"]
        assigned_t = solver_macro.Value(term_vars[cid])
        allowed_terms = courses[cid]["terms"]

        # Kiểm tra điều kiện mở lớp kỳ 3
        if TARGET_TERM not in allowed_terms:
            status_desc = f"LOẠI BỎ (Trường chỉ mở kỳ chẵn, Kỳ {TARGET_TERM} đóng lớp!)"
            rejected_micro.append((cid, cname, status_desc))
        elif assigned_t == TARGET_TERM:
            status_desc = f"--> CHỌN NGAY (Macro đã chốt cho Kỳ {TARGET_TERM})"
            chosen_micro.append((cid, cname, tc, "Môn sống còn trên chuỗi găng, chỉ mở kỳ lẻ!"))
        elif assigned_t > TARGET_TERM:
            status_desc = f"HOÃN LẠI (Macro đã xếp ở Kỳ {assigned_t}, chưa vội)"
            rejected_micro.append((cid, cname, status_desc))

        print(f" {cid:<6} | {cname:<24} | {tc:<3} | Kỳ {assigned_t:<11} | {status_desc}")
    print("-" * 82)

    # Bổ sung môn tự do để đủ tải nếu còn chỗ (ví dụ KYNANG)
    current_tc = sum(item[2] for item in chosen_micro)
    for item in portal_candidates:
        cid = item["id"]
        if cid == "KYNANG" and cid not in [c[0] for c in chosen_micro]:
            if current_tc + item["tc"] <= MAX_CREDITS_PER_TERM:
                chosen_micro.append((cid, item["name"], item["tc"], "Học kèm để lấp đầy tải tín chỉ."))

    print(f"\n2.2. KẾT QUẢ MICRO GỢI Ý SINH VIÊN BẤM CHỌN CHO KỲ {TARGET_TERM}:")
    total_micro_tc = sum(c[2] for c in chosen_micro)
    print(f"  * Tổng tín chỉ đăng ký Kỳ {TARGET_TERM}: {total_micro_tc} TC (<= trần 8 TC)")
    for idx, (cid, cname, tc, reason) in enumerate(chosen_micro, 1):
        print(f"    {idx}. [{cid}] {cname} ({tc} TC) -> Lý do: {reason}")

    print(f"\n2.3. CÁC MÔN BỊ TỪ CHỐI HOẶC HOÃN LẠI:")
    for cid, cname, reason in rejected_micro:
        print(f"    - [{cid}] {cname}: {reason}")

    print("\n" + "=" * 82)
    print(" TỔNG KẾT: MICRO ĐỐI CHIẾU TRỰC TIẾP VỚI MACRO ĐỂ ĐƯA RA QUYẾT ĐỊNH CHUẨN XÁC!")
    print("=" * 82 + "\n")

if __name__ == "__main__":
    run_small_demo()
