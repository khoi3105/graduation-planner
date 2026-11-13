#!/usr/bin/env python3
"""
BẢN DEMO PROOF OF CONCEPT (PoC) TỐI GIẢN - MÔN TƯ DUY TÍNH TOÁN
Bài toán: Xếp 6 môn học vào 4 học kỳ thỏa mãn đồng thời:
  1. Ràng buộc tiên quyết (DAG)
  2. Trần tín chỉ mỗi kỳ (Max 8 TC/kỳ)
  3. Lịch mở môn theo chu kỳ (Modulo: Kỳ lẻ / Kỳ chẵn)
"""

try:
    from ortools.sat.python import cp_model
except ImportError:
    print("\n[LỖI] Chưa cài Google OR-Tools. Vui lòng gõ: pip3 install ortools\n")
    exit(1)

def run_simple_poc():
    print("=" * 65)
    print(" DEMO PoC ĐƠN GIẢN: CP-SAT LẬP LỘ TRÌNH HỌC TẬP (6 MÔN MẪU)")
    print("=" * 65)

    # 1. ĐẦU VÀO (Dữ liệu 6 môn học tiêu biểu)
    courses = {
        "NMLT": {"name": "Nhập môn lập trình",    "credits": 4, "terms": [1, 2, 3, 4]}, # Mở quanh năm
        "KTLT": {"name": "Kỹ thuật lập trình",    "credits": 4, "terms": [1, 2, 3, 4]}, # Mở quanh năm
        "CTDL": {"name": "Cấu trúc dữ liệu & GT", "credits": 4, "terms": [1, 3]},       # CHỈ MỞ KỲ LẺ (HK1)
        "CSDL": {"name": "Cơ sở dữ liệu",         "credits": 4, "terms": [1, 2, 3, 4]}, # Mở quanh năm
        "MMT":  {"name": "Mạng máy tính",         "credits": 3, "terms": [1, 2, 3, 4]}, # Mở quanh năm
        "TTNT": {"name": "Trí tuệ nhân tạo",      "credits": 4, "terms": [2, 4]}        # CHỈ MỞ KỲ CHẴN (HK2)
    }

    # Ràng buộc tiên quyết: (Môn trước -> Môn sau)
    prereqs = [
        ("NMLT", "KTLT"), # NMLT phải học trước KTLT
        ("KTLT", "CTDL"), # KTLT phải học trước CTDL
        ("CTDL", "CSDL"), # CTDL phải học trước CSDL
        ("CTDL", "TTNT")  # CTDL phải học trước TTNT
    ]

    TERMS = [1, 2, 3, 4]       # Xét 4 học kỳ
    MAX_CREDITS_PER_TERM = 8   # Mỗi kỳ học tối đa 8 tín chỉ (khoảng 2 môn)

    # 2. KHỞI TẠO MÔ HÌNH CP-SAT
    model = cp_model.CpModel()

    # BIẾN QUYẾT ĐỊNH: x[c, t] = 1 nếu môn c học ở kỳ t, ngược lại = 0
    x = {}
    term_vars = {}
    for c in courses:
        for t in TERMS:
            x[c, t] = model.NewBoolVar(f"x_{c}_{t}")
        # Biến số nguyên biểu thị kỳ học của môn c
        term_vars[c] = model.NewIntVar(1, 4, f"term_{c}")
        model.Add(term_vars[c] == sum(t * x[c, t] for t in TERMS))

    # 3. NẠP CÁC RÀNG BUỘC (HARD CONSTRAINTS)
    # Luật 1: Mỗi môn chỉ được học ĐÚNG 1 LẦN
    for c in courses:
        model.Add(sum(x[c, t] for t in TERMS) == 1)

    # Luật 2: Ràng buộc tiên quyết (Môn sau phải học sau môn trước ít nhất 1 kỳ)
    for pre, post in prereqs:
        model.Add(term_vars[post] >= term_vars[pre] + 1)

    # Luật 3: Trần tín chỉ mỗi kỳ (Tổng tín chỉ mỗi kỳ không quá 8 TC)
    for t in TERMS:
        model.Add(sum(x[c, t] * courses[c]["credits"] for c in courses) <= MAX_CREDITS_PER_TERM)

    # Luật 4: Lịch mở môn theo chu kỳ (Cấm xếp môn vào kỳ mà trường đóng lớp)
    for c, info in courses.items():
        closed_terms = [t for t in TERMS if t not in info["terms"]]
        for t in closed_terms:
            model.Add(x[c, t] == 0) # Không được phép mở ở kỳ này

    # 4. GỌI BỘ GIẢI CP-SAT
    solver = cp_model.CpSolver()
    status = solver.Solve(model)

    # 5. IN KẾT QUẢ ĐÃ ĐƯỢC GIẢI RA MÀN HÌNH
    if status == cp_model.OPTIMAL or status == cp_model.FEASIBLE:
        print(f"Trạng thái bộ giải: {solver.StatusName(status)} (Thành công 100%!)")
        print(f"Thời gian giải   : {solver.WallTime():.4f} giây\n")
        print("LỘ TRÌNH ĐƯỢC XẾP TỰ ĐỘNG BẰNG CP-SAT:")
        print("-" * 65)
        for t in TERMS:
            assigned = [c for c in courses if solver.Value(x[c, t]) == 1]
            total_tc = sum(courses[c]["credits"] for c in assigned)
            c_names = [f"{c} ({courses[c]['credits']}TC)" for c in assigned]
            print(f" Học kỳ {t} (Tổng {total_tc:>2} TC): {', '.join(c_names)}")
        print("-" * 65)
        print("\nGIẢI THÍCH TƯ DUY TÍNH TOÁN CỦA THUẬT TOÁN:")
        print(" 1. Kỳ 1: Nhập môn lập trình (NMLT) + Mạng máy tính (MMT) -> 7 TC.")
        print(" 2. Kỳ 2: Kỹ thuật lập trình (KTLT) -> 4 TC (phải đợi NMLT xong).")
        print(" 3. Kỳ 3: Cấu trúc dữ liệu (CTDL) -> 4 TC (dù KTLT xong ở kỳ 2,")
        print("          nhưng CTDL CHỈ MỞ KỲ LẺ nên buộc phải đợi sang Kỳ 3).")
        print(" 4. Kỳ 4: Cơ sở dữ liệu (CSDL) + Trí tuệ nhân tạo (TTNT) -> 8 TC.")
        print("          (TTNT chỉ mở kỳ chẵn nên được xếp đúng vào Kỳ 4).")
    else:
        print("Không tìm thấy lời giải hợp lệ!")
    print("=" * 65)

if __name__ == "__main__":
    run_simple_poc()
