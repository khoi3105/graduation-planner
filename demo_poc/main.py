#!/usr/bin/env python3
"""
ENGINE TỐI ƯU HÓA LẬP LỘ TRÌNH (RCPSP-SMTW)
Kiến trúc: Data-Driven Architecture (Tách rời Dữ liệu JSON và Thuật toán Python)
Quy trình: 
  - BƯỚC 1: Thuật toán Đồ thị (Kahn Topo Sort + Topo ngược tính Unlocks và ES/LS)
  - BƯỚC 2: Macro Solver (CP-SAT xếp 4 kỳ)
  - BƯỚC 3: Micro Solver (Đối chiếu portal Kỳ 3)
"""

import json
import os
import sys
import time
from collections import deque, defaultdict

try:
    from ortools.sat.python import cp_model
except ImportError:
    print("\n[LỖI] Cần cài đặt Google OR-Tools. Vui lòng chạy lệnh: pip3 install ortools\n")
    sys.exit(1)

def load_json(filename):
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base_dir, filename)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def generate_explanation(cid, assigned_t, prereqs, courses, schedule):
    """
    Tự động suy luận lý do xếp môn dựa trên quan hệ đồ thị DAG
    """
    my_prereqs = [pre for pre, post in prereqs if post == cid]
    if not my_prereqs:
        return f"Môn độc lập, không cần môn trước -> Xếp Kỳ {assigned_t} để vừa khít tải."

    latest_pre = max(my_prereqs, key=lambda p: schedule[p])
    t_pre = schedule[latest_pre]
    earliest_possible = t_pre + 1

    if earliest_possible not in courses[cid]["terms"]:
        return f"Chờ [{latest_pre}] ở Kỳ {t_pre}, nhưng Kỳ {earliest_possible} trường đóng lớp -> Bắt buộc hoãn sang Kỳ {assigned_t}!"
    elif assigned_t > earliest_possible:
        return f"Chờ [{latest_pre}] ở Kỳ {t_pre}, nhưng Kỳ {earliest_possible} đã đầy tải -> Dời sang Kỳ {assigned_t}."
    else:
        return f"Chờ [{latest_pre}] ở Kỳ {t_pre} hoàn thành -> Xếp ngay Kỳ {assigned_t}."

def run_system():
    print("\n" + "=" * 84)
    print(" HỆ THỐNG QUY HOẠCH LỘ TRÌNH HỌC TẬP (DATA-DRIVEN & MINH BẠCH GIẢI THUẬT ĐỒ THỊ)")
    print("=" * 84)

    # 1. IMPORT DỮ LIỆU TỪ 4 FILE JSON
    courses_data = load_json("courses.json")
    deps_data    = load_json("dependencies.json")
    regs_data    = load_json("regulations.json")
    student_data = load_json("student.json")

    courses = {c["id"]: c for c in courses_data}
    prereqs = [(d["source"], d["target"]) for d in deps_data]
    TERMS   = list(range(1, regs_data["max_terms"] + 1))
    MAX_TC  = regs_data["max_credits_per_term"]
    all_cids = list(courses.keys())

    # =========================================================================
    # KHỞI TẠO DỮ LIỆU
    # =========================================================================
    input("\n>>> Đã nạp thành công dữ liệu JSON. Nhấn ENTER để thực thi BƯỚC 1 (Duyệt đồ thị)")

    # =========================================================================
    # BƯỚC 1: THUẬT TOÁN ĐỒ THỊ (GRAPH TRAVERSAL - PYTHON THUẦN)
    # =========================================================================
    print("\n" + "█" * 84)
    print(" [BƯỚC 1: DUYỆT ĐỒ THỊ] PHÂN TÍCH ĐỒ THỊ DAG BẰNG THUẬT TOÁN TOPOLOGICAL SORT")
    print("█" * 84)

    # Xây dựng danh sách kề và bán bậc vào (In-degree)
    adj = defaultdict(list)
    rev_adj = defaultdict(list)
    in_degree = {cid: 0 for cid in all_cids}

    for src, tgt in prereqs:
        adj[src].append(tgt)
        rev_adj[tgt].append(src)
        in_degree[tgt] += 1

    # 1.1 Thuật toán Kahn duyệt Topo xuôi để kiểm tra chu trình
    queue = deque([u for u in all_cids if in_degree[u] == 0])
    topo_order = []
    in_deg_copy = dict(in_degree)

    while queue:
        u = queue.popleft()
        topo_order.append(u)
        for v in adj[u]:
            in_deg_copy[v] -= 1
            if in_deg_copy[v] == 0:
                queue.append(v)

    is_dag = (len(topo_order) == len(all_cids))
    print(f"  * Kiểm tra chu trình kín (Kahn's Algorithm) : {'HỢP LỆ (Đồ thị DAG không chu trình)' if is_dag else 'LỖI CHU TRÌNH'}")
    print(f"  * Thứ tự Tô-pô xuôi (Topological Order)     : {' -> '.join(topo_order)}")

    # 1.2 Duyệt Topo xuôi tính ES (Kỳ sớm nhất có thể học)
    es = {cid: 1 for cid in all_cids}
    for u in topo_order:
        for v in adj[u]:
            es[v] = max(es[v], es[u] + 1)

    # 1.3 Duyệt Topo ngược tính LS (Kỳ muộn nhất phải học) và số môn mở khóa (Unlocks)
    ls = {cid: len(TERMS) for cid in all_cids}
    downstream = {cid: set() for cid in all_cids}

    for u in reversed(topo_order): # DUYỆT TOPO NGƯỢC 1 LẦN DUY NHẤT
        for p in rev_adj[u]:
            ls[p] = min(ls[p], ls[u] - 1)
        for v in adj[u]:
            downstream[u].add(v)
            downstream[u].update(downstream[v])

    unlock_scores = {u: len(downstream[u]) for u in downstream}

    print("\n  * KẾT QUẢ PHÂN TÍCH ĐỒ THỊ 2 CHIỀU CHO TỪNG MÔN:")
    print("-" * 84)
    print(f"  {'Mã môn':<8} | {'Tên môn học':<24} | {'Mở khóa':<8} | {'ES':<4} | {'LS':<4} | {'Đánh giá chuỗi găng'}")
    print("-" * 84)
    for cid in topo_order:
        slack = ls[cid] - es[cid]
        risk_str = "CHUỖI GĂNG ĐỎ (Slack = 0)" if slack == 0 else f"Đệm an toàn {slack} kỳ"
        print(f"  {cid:<8} | {courses[cid]['name']:<24} | {unlock_scores[cid]:>2} môn   | {es[cid]:<4} | {ls[cid]:<4} | {risk_str}")
    print("-" * 84)

    # =========================================================================
    # HOÀN THÀNH BƯỚC 1 (ĐỒ THỊ)
    # =========================================================================
    input("\n>>> Hoàn tất BƯỚC 1 (Đồ thị DAG). Nhấn ENTER để chuyển sang BƯỚC 2 (Solver Macro CP-SAT)")

    # =========================================================================
    # BƯỚC 2
    # =========================================================================
    print("\n" + "█" * 84)
    print(" [BƯỚC 2: MACRO] LẬP LỘ TRÌNH TOÀN KHÓA 4 HỌC KỲ BẰNG GOOGLE OR-TOOLS CP-SAT")
    print("█" * 84)

    model_macro = cp_model.CpModel()
    x = {}
    term_vars = {}

    for c in all_cids:
        for t in TERMS:
            x[c, t] = model_macro.NewBoolVar(f"x_{c}_{t}")
        term_vars[c] = model_macro.NewIntVar(1, len(TERMS), f"term_{c}")
        model_macro.Add(term_vars[c] == sum(t * x[c, t] for t in TERMS))
        model_macro.Add(sum(x[c, t] for t in TERMS) == 1)

        # Cắt tỉa cành cây theo cửa sổ thời gian [ES, LS] từ Bước 1
        for t in TERMS:
            if t < es[c] or t > ls[c]:
                model_macro.Add(x[c, t] == 0)

    for pre, post in prereqs:
        model_macro.Add(term_vars[post] >= term_vars[pre] + 1)

    for t in TERMS:
        model_macro.Add(sum(x[c, t] * courses[c]["credits"] for c in all_cids) <= MAX_TC)

    for c in all_cids:
        allowed = courses[c]["terms"]
        for t in TERMS:
            if t not in allowed:
                model_macro.Add(x[c, t] == 0)

    model_macro.Minimize(sum(term_vars[c] for c in all_cids))
    solver_macro = cp_model.CpSolver()
    t_start = time.time()
    status_macro = solver_macro.Solve(model_macro)

    if status_macro in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        schedule = {c: solver_macro.Value(term_vars[c]) for c in all_cids}

        print(f"\n KẾT QUẢ MACRO (Thời gian giải: {time.time()-t_start:.4f}s):")
        print("-" * 84)
        print(f" {'Học kỳ':<8} | {'Môn học được xếp':<28} | {'TC':<4} | {'LÝ GIẢI TỰ ĐỘNG CỦA HỆ THỐNG'}")
        print("-" * 84)
        for t in TERMS:
            assigned = [c for c in all_cids if schedule[c] == t]
            tc = sum(courses[c]["credits"] for c in assigned)
            print(f" KỲ {t}     | (Tổng cộng: {tc} tín chỉ)")
            for c in assigned:
                auto_reason = generate_explanation(c, t, prereqs, courses, schedule)
                print(f"          | -> [{c:<6}] {courses[c]['name']:<21} | {courses[c]['credits']}TC | {auto_reason}")
            print("-" * 84)

    # =========================================================================
    # ĐIỂM TẠM DỪNG DEMO 3: HOÀN THÀNH BƯỚC 2 (MACRO)
    # =========================================================================
    input("\n>>> Hoàn tất BƯỚC 2 (Lộ trình Macro toàn khóa). Nhấn ENTER để chuyển sang BƯỚC 3 (Tác nghiệp Micro)")

    # =========================================================================
    # BƯỚC 3: BỨC TRANH MICRO (TÁC NGHIỆP THỰC TẾ KHI ĐĂNG KÝ KỲ 3)
    # =========================================================================
    current_term = student_data["current_term"]
    next_term    = current_term + 1
    portal_candidates = student_data["available_portal_courses"]

    print("\n" + "█" * 84)
    print(f" [BƯỚC 3: MICRO] TÁC NGHIỆP ĐĂNG KÝ KỲ {current_term}: PHÂN LOẠI 4 MÔN ĐANG CÙNG MỞ TRÊN PORTAL")
    print("█" * 84)
    print(f"  * Tình huống: Sinh viên vào portal Kỳ {current_term}, thấy trường ĐỀU ĐANG MỞ 4 môn:")
    print("     [CTDL, CNPM, MMT, KYNANG]. Nhưng sinh viên chỉ được chọn tối đa 8 tín chỉ.")
    print(f"  * Micro đối chiếu trực tiếp với kết quả Macro ở Bước 2 để đưa ra đề xuất:")

    print("\n3.1. ĐỐI CHIẾU TÍNH CẤP BÁCH VÀ CHU KỲ MỞ LỚP TRONG TƯƠNG LAI:")
    print("-" * 84)
    print(f" {'Mã':<6} | {'Tên môn':<24} | {'TC':<3} | {'Kỳ tới (Kỳ 4) có mở?':<22} | {'Quyết định đề xuất'}")
    print("-" * 84)

    chosen_micro = []
    deferred_micro = []

    for cid in portal_candidates:
        c_info = courses[cid]
        tc = c_info["credits"]
        cname = c_info["name"]
        allowed_terms = c_info["terms"]
        opens_next_term = (next_term in allowed_terms)

        if not opens_next_term:
            desc = "CHỌN NGAY (Mỗi năm chỉ mở 1 lần ở kỳ này!)"
            reason = f"Môn chỉ mở ở Kỳ {current_term}. Nếu không chọn, Kỳ {next_term} sẽ ĐÓNG LỚP, phải đợi 1 năm sau!"
            chosen_micro.append((cid, cname, tc, reason))
        else:
            desc = f"HOÃN LẠI (Kỳ {next_term} trường vẫn mở tiếp, an toàn)"
            deferred_micro.append((cid, cname, tc, f"Trường mở quanh năm cả Kỳ {current_term} và Kỳ {next_term}. Hoãn lại không sợ trễ tiến độ."))

        next_status = f"CÓ (Mở quanh năm)" if opens_next_term else f"KHÔNG (Đóng lớp Kỳ {next_term}!)"
        print(f" {cid:<6} | {cname:<24} | {tc:<3} | {next_status:<22} | {desc}")
    print("-" * 84)

    # Ghép thêm môn nhẹ nếu còn chỗ
    cur_tc = sum(item[2] for item in chosen_micro)
    for item in list(deferred_micro):
        if item[0] == "KYNANG":
            if cur_tc + item[2] <= MAX_TC:
                chosen_micro.append((item[0], item[1], item[2], "Học kèm để vừa vặn tải tín chỉ."))
                deferred_micro.remove(item)

    # =========================================================================
    # ĐỀ XUẤT CUỐI CÙNG
    # =========================================================================
    input("\n>>> Đã phân tích portal xong. Nhấn ENTER để tổng hợp Đề xuất đăng ký môn...")

    print(f"\n3.2. KẾT QUẢ GỢI Ý ĐĂNG KÝ KỲ {current_term}:")
    total_micro_tc = sum(c[2] for c in chosen_micro)
    print(f"  * Tổng tín chỉ đăng ký Kỳ {current_term}: {total_micro_tc} TC (<= trần {MAX_TC} TC)")
    for idx, (cid, cname, tc, reason) in enumerate(chosen_micro, 1):
        print(f"    {idx}. [{cid}] {cname} ({tc} TC)")
        print(f"       -> LÝ DO: {reason}")

    print(f"\n3.3. CÁC MÔN NÊN HOÃN SANG KỲ {next_term}:")
    for item in deferred_micro:
        print(f"    - [{item[0]}] {item[1]} ({item[2]} TC)")
        print(f"       -> LÝ DO: {item[3]}")

    print("\n" + "=" * 84)
    print(" HOÀN TẤT DEMO: ĐẦY ĐỦ THUẬT TOÁN ĐỒ THỊ (DAG) + MACRO CP-SAT + MICRO EXPLAINABILITY!")
    print("=" * 84 + "\n")

if __name__ == "__main__":
    run_system()