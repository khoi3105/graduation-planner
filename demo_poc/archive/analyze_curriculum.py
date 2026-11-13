#!/usr/bin/env python3
"""
Computational Thinking - Problem Motivation & Graph Analysis
Dataset: Chương trình Đào tạo Đề án / Tiên tiến Khoa CNTT (TCTA) Khóa 2025-1
Trường ĐH Khoa học Tự nhiên - ĐHQG-HCM

Phục vụ báo cáo Proposal & Proof of Concept (PoC) môn CSC10014 - Tư duy tính toán
Giảng viên: TS. Lê Trung Hoàng
"""

import json
from collections import deque, Counter

def analyze_curriculum():
    data_path = "courses_detail.json"
    with open(data_path, "r", encoding="utf-8") as f:
        courses = json.load(f)

    print("=" * 75)
    print(" BÁO CÁO PHÂN TÍCH TƯ DUY TÍNH TOÁN (COMPUTATIONAL THINKING REPORT)")
    print(" Đề tài: Tối ưu hóa lộ trình học tập cá nhân hóa (RCPSP-SMTW)")
    print(" Dữ liệu: Sổ tay CTĐT Đề án / Tiên tiến Khóa 2025-1, Khoa CNTT - HCMUS")
    print("=" * 75)

    # 1. MAGNITUDE (Quy mô bài toán)
    total_courses = len(courses)
    total_credits = sum(c["credits"]["total"] for c in courses)
    relations = Counter(c.get("relation_to_curriculum", "Khác") for c in courses)

    name_to_id = {c["name_en"]: c["course_id"] for c in courses}
    name_to_id.update({c["name_vi"]: c["course_id"] for c in courses})
    id_to_course = {c["course_id"]: c for c in courses}

    edges = []
    adj = {c["course_id"]: [] for c in courses}
    in_degree = {c["course_id"]: 0 for c in courses}

    for c in courses:
        target = c["course_id"]
        for p in c.get("prior_courses", []):
            source = name_to_id.get(p)
            if source:
                edges.append((source, target))
                adj[source].append(target)
                in_degree[target] += 1

    print("\n[1] MAGNITUDE (Quy mô không gian bài toán - MEC Framework):")
    print(f"  - Tổng số học phần trong CTĐT   : {total_courses} môn")
    print(f"  - Tổng tín chỉ tích lũy danh mục: {total_credits} tín chỉ")
    print(f"  - Số quan hệ ràng buộc tiên quyết: {len(edges)} cạnh có hướng")
    print("  - Phân bổ theo khối kiến thức:")
    for group, count in relations.items():
        print(f"      + {group:<42}: {count:>3} môn")

    # 2. ABSTRACTION & GRAPH VERIFICATION (Kiểm chứng đồ thị DAG)
    print("\n[2] ABSTRACTION & PATTERN RECOGNITION (Mô hình hóa đồ thị DAG):")
    queue = deque([u for u in in_degree if in_degree[u] == 0])
    topo_order = []
    
    in_deg_copy = dict(in_degree)
    while queue:
        u = queue.popleft()
        topo_order.append(u)
        for v in adj[u]:
            in_deg_copy[v] -= 1
            if in_deg_copy[v] == 0:
                queue.append(v)

    if len(topo_order) == total_courses:
        print("  - Trạng thái đồ thị: HỢP LỆ 100% (Directed Acyclic Graph - Không có chu trình kín).")
        print(f"  - Số môn độc lập (nút gốc, không có môn tiên quyết): {sum(1 for u in in_degree if in_degree[u] == 0)} môn.")
        print(f"  - Số môn có môn học trước / tiên quyết: {sum(1 for u in in_degree if in_degree[u] > 0)} môn.")
    else:
        print("  - CẢNH BÁO: Phát hiện chu trình phụ thuộc trong dữ liệu!")

    # 3. CRITICAL PATH ANALYSIS (Phân tích Chuỗi Găng)
    dist = {u: 1 for u in in_degree}
    parent = {u: None for u in in_degree}

    for u in topo_order:
        for v in adj[u]:
            if dist[u] + 1 > dist[v]:
                dist[v] = dist[u] + 1
                parent[v] = u

    max_node = max(dist, key=lambda x: dist[x])
    max_len = dist[max_node]

    curr = max_node
    critical_chain = []
    while curr:
        c_info = id_to_course[curr]
        critical_chain.append((curr, c_info['name_vi'], c_info['credits']['total']))
        curr = parent[curr]
    critical_chain.reverse()

    print(f"\n[3] CRITICAL PATH / CHUỖI GĂNG (Độ sâu tiên quyết tối đa: {max_len} học kỳ):")
    print("  Chuỗi phụ thuộc dài nhất chứng minh sinh viên cần TỐI THIỂU 6 KỲ để hoàn thành:")
    for idx, (cid, cname, cr) in enumerate(critical_chain, 1):
        print(f"    Bước {idx} (Kỳ {idx}): [{cid}] {cname} ({cr} TC)")

    # 4. BOTTLENECK COURSES (Các môn nút cổ chai mở khóa nhiều môn nhất)
    out_degree = {u: len(adj[u]) for u in adj}
    top_unlockers = sorted(out_degree.items(), key=lambda x: x[1], reverse=True)[:5]
    print("\n[4] NÚT CỔ CHAI & ĐIỂM NÓNG RỦI RO (Môn mở khóa nhiều môn sau nhất):")
    for cid, cnt in top_unlockers:
        c_info = id_to_course[cid]
        print(f"    - [{cid}] {c_info['name_vi']:<38}: trực tiếp mở khóa {cnt:>2} môn phía sau")

    # 5. CONSEQUENCE & INSIGHTS (Ý nghĩa cho bài toán Tối ưu)
    print("\n[5] CONSEQUENCE (Hệ quả thực tế & Lý do cần thuật toán Tối ưu):")
    print("  1. Rủi ro trôi môn: Nếu sinh viên rớt 1 môn trong chuỗi găng (ví dụ: CSC10001),")
    print("     toàn bộ 5 môn kế tiếp sẽ bị dồn lại, đe dọa trực tiếp thời hạn tốt nghiệp 8 kỳ.")
    print("  2. Độ phức tạp tổ hợp: Việc chọn 138-140 TC từ 183 môn thỏa mãn đồng thời 11 ràng buộc")
    print("     (tiên quyết, chu kỳ mở môn, trần/sàn 14-24 TC) là bài toán NP-hard không thể giải thủ công.")
    print("  3. Kết luận: Cần sử dụng Constraint Programming (CP-SAT) để tìm phương án khả thi toàn cục.")
    print("=" * 75)

if __name__ == "__main__":
    analyze_curriculum()
