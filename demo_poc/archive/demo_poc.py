#!/usr/bin/env python3
"""
DEMO PROOF OF CONCEPT (PoC) - TUẦN 5
Môn học: CSC10014 - Tư duy tính toán (Computational Thinking)
Giảng viên hướng dẫn: TS. Lê Trung Hoàng
Chương trình: Tiên tiến / Đề án Khóa 2025 (Khoa CNTT - ĐH KHTN ĐHQG-HCM)
"""

import json
import os
import sys
from collections import deque, defaultdict

def load_data():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(base_dir, "courses_detail.json")
    if not os.path.exists(json_path):
        print(f"Lỗi: Không tìm thấy file {json_path}")
        sys.exit(1)
    with open(json_path, "r", encoding="utf-8") as f:
        courses = json.load(f)
    return courses

def build_graph(courses):
    name_to_id = {c["name_en"]: c["course_id"] for c in courses}
    name_to_id.update({c["name_vi"]: c["course_id"] for c in courses})
    id_to_course = {c["course_id"]: c for c in courses}

    adj = defaultdict(list)
    rev_adj = defaultdict(list)
    in_degree = {c["course_id"]: 0 for c in courses}

    for c in courses:
        target = c["course_id"]
        for p in c.get("prior_courses", []):
            source = name_to_id.get(p)
            if source:
                adj[source].append(target)
                rev_adj[target].append(source)
                in_degree[target] += 1

    return id_to_course, adj, rev_adj, in_degree

def run_poc():
    courses = load_data()
    id_to_course, adj, rev_adj, in_degree = build_graph(courses)

    print("\n" + "=" * 78)
    print("   BÁO CÁO THỰC NGHIỆM PROOF OF CONCEPT (PoC) - MÔN TƯ DUY TÍNH TOÁN")
    print("   Hệ thống quy hoạch lộ trình học tập cá nhân hóa (RCPSP-SMTW)")
    print("   Bộ dữ liệu: CTĐT Đề án / Tiên tiến Khóa 2025 Khoa CNTT - ĐH KHTN")
    print("=" * 78)

    # 1. Kiểm tra tính hợp lệ của mô hình Abstraction (DAG)
    queue = deque([u for u in in_degree if in_degree[u] == 0])
    topo = []
    in_deg = dict(in_degree)
    while queue:
        u = queue.popleft()
        topo.append(u)
        for v in adj[u]:
            in_deg[v] -= 1
            if in_deg[v] == 0:
                queue.append(v)

    print(f"\n[PHẦN 1] KIỂM CHỨNG TÍNH KHẢ THI CỦA MÔ HÌNH TOÁN (GRAPH ABSTRACTION)")
    print(f"  * Quy mô dữ liệu thực tế : {len(courses)} môn học | {sum(len(adj[u]) for u in adj)} ràng buộc tiên quyết")
    print(f"  * Thuật toán kiểm chứng : Topological Sort (Kahn's Algorithm)")
    print(f"  * Kết quả kiểm tra DAG   : {'HỢP LỆ (Không có chu trình bế tắc)' if len(topo) == len(courses) else 'LỖI CHU TRÌNH'}")

    # 2. Xếp lịch cơ bản cho sinh viên chính quy (138 tín chỉ chuẩn)
    # Lấy các môn bắt buộc (Đại cương + Cơ sở ngành) và một số môn chuyên ngành
    mandatory = [c for c in courses if "compulsory" in c.get("relation_to_curriculum", "").lower()]
    electives = [c for c in courses if "elective" in c.get("relation_to_curriculum", "").lower()]
    
    # Tập môn mục tiêu đạt ~138 tín chỉ
    target_plan_courses = list(mandatory)
    current_credits = sum(c["credits"]["total"] for c in target_plan_courses)
    
    for c in electives:
        if current_credits + c["credits"]["total"] <= 140:
            target_plan_courses.append(c)
            current_credits += c["credits"]["total"]

    target_ids = set(c["course_id"] for c in target_plan_courses)

    # Lập lịch theo Earliest Semester (ES) có xét trần tín chỉ (Max 22 TC/kỳ)
    MAX_CREDITS_PER_TERM = 22
    term_assignments = defaultdict(list)
    term_credits = defaultdict(int)
    course_term = {}

    # Lọc topo chỉ cho các môn trong plan
    plan_topo = [cid for cid in topo if cid in target_ids]

    for cid in plan_topo:
        c_info = id_to_course[cid]
        c_cr = c_info["credits"]["total"]
        
        # Kỳ sớm nhất phải sau tất cả các môn tiên quyết của nó
        prereqs = rev_adj[cid]
        earliest_t = 1
        for p in prereqs:
            if p in course_term:
                earliest_t = max(earliest_t, course_term[p] + 1)

        # Xếp vào kỳ sớm nhất còn đủ dung lượng tín chỉ (Knapsack capacity)
        t = earliest_t
        while term_credits[t] + c_cr > MAX_CREDITS_PER_TERM:
            t += 1

        course_term[cid] = t
        term_assignments[t].append(c_info)
        term_credits[t] += c_cr

    print(f"\n[PHẦN 2] THỰC NGHIỆM THUẬT TOÁN XẾP LỘ TRÌNH CHUẨN (BASELINE PLAN)")
    print(f"  * Mục tiêu tốt nghiệp   : {current_credits} tín chỉ (chuẩn 138 - 140 TC)")
    print(f"  * Trần tín chỉ mỗi kỳ   : Tối đa {MAX_CREDITS_PER_TERM} tín chỉ/kỳ")
    print(f"  * Tổng số kỳ hoàn tất   : {max(term_assignments.keys())} học kỳ chính")
    print("-" * 78)
    print(f"  {'Học kỳ':<8} | {'Số môn':<8} | {'Tổng TC':<10} | {'Môn tiêu biểu xếp trong kỳ'}")
    print("-" * 78)
    for t in sorted(term_assignments.keys()):
        c_list = term_assignments[t]
        sample_names = ", ".join([c["name_vi"] for c in c_list[:2]])
        if len(c_list) > 2:
            sample_names += f" (+{len(c_list)-2} môn khác)"
        print(f"  Kỳ {t:<5} | {len(c_list):<8} | {term_credits[t]:<10} | {sample_names}")
    print("-" * 78)

    # 3. KỊCH BẢN PHẢN NGHIỆM (WHAT-IF ANALYSIS): RỚT MÔN ĐẦU CHUỖI GĂNG
    print(f"\n[PHẦN 3] THỰC NGHIỆM MÔ PHỎNG WHAT-IF: 'NẾU RỚT MÔN NHẬP MÔN LẬP TRÌNH (CSC10001)?'")
    print("  * Giả định: Sinh viên bị rớt CSC10001 ở Kỳ 1, buộc phải học lại ở Kỳ 2.")
    
    # Mô phỏng lại: CSC10001 hoàn thành ở kỳ 2
    whatif_course_term = {}
    whatif_term_assignments = defaultdict(list)
    whatif_term_credits = defaultdict(int)

    for cid in plan_topo:
        c_info = id_to_course[cid]
        c_cr = c_info["credits"]["total"]
        prereqs = rev_adj[cid]
        
        if cid == "CSC10001":
            t = 2 # Học lại ở kỳ 2
        else:
            earliest_t = 1
            for p in prereqs:
                if p in whatif_course_term:
                    earliest_t = max(earliest_t, whatif_course_term[p] + 1)
            t = earliest_t

        while whatif_term_credits[t] + c_cr > MAX_CREDITS_PER_TERM:
            t += 1

        whatif_course_term[cid] = t
        whatif_term_assignments[t].append(c_info)
        whatif_term_credits[t] += c_cr

    old_total_terms = max(term_assignments.keys())
    new_total_terms = max(whatif_term_assignments.keys())

    print(f"  * Kết quả phân tích rủi ro:")
    print(f"      + Kỳ hoàn thành dự kiến ban đầu : {old_total_terms} học kỳ")
    print(f"      + Kỳ hoàn thành sau khi rớt môn : {new_total_terms} học kỳ (Trễ {new_total_terms - old_total_terms} kỳ)")
    print(f"      + Tác động dây chuyền: Kỹ thuật lập trình bị dời sang Kỳ {whatif_course_term.get('CSC10002')},")
    print(f"        Cấu trúc dữ liệu và giải thuật bị dời sang Kỳ {whatif_course_term.get('CSC10004')}.")
    print(f"  * Kết luận Tư duy tính toán: Chuỗi găng (Critical Chain) là yếu tố quyết định rủi ro;")
    print(f"    Hệ thống cần ưu tiên xếp 'đệm an toàn' cho các môn có độ mở khóa lớn.")
    print("=" * 78 + "\n")

if __name__ == "__main__":
    run_poc()
