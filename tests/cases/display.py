"""
CÁC HÀM TIỆN ÍCH TRÌNH BÀY & KIỂM CHỨNG KẾT QUẢ QUY HOẠCH
Đường dẫn: tests/cases/display.py
"""

from typing import List, Dict, Any, Set
from collections import defaultdict


def print_banner(title: str):
    """In tiêu đề nổi bật phân tách các kịch bản / phiên chạy."""
    print("\n" + "=" * 78)
    print(f" {title}")
    print("=" * 78)


def print_schedule(schedule, title: str = "LỘ TRÌNH HỌC TẬP"):
    """In chi tiết các môn học được xếp vào từng học kỳ."""
    total_credits = sum(term.total_credits for term in schedule)
    print(f"\n[+] {title}")
    print(f"[+] Số học kỳ cần học: {len(schedule)} kỳ")
    print(f"[+] Tổng số tín chỉ tích lũy: {total_credits} TC\n")

    for term in schedule:
        print(f"--- HỌC KỲ {term.term} (Tổng: {term.total_credits} TC) ---")
        if term.courses:
            for c in term.courses:
                print(f"   [{c.course_id:<10}] {c.name:<40} ({c.credits} TC) [Nhóm: {c.group_id}]")
        else:
            print("   (Không có môn học)")
        print()


def selected_courses(output, config) -> Set[str]:
    """Tập môn đã học (đã đỗ trước đó + được xếp trong lộ trình) để kiểm chứng ràng buộc."""
    scheduled = {c.course_id for term in output.schedule for c in term.courses}
    return set(config.completed_courses) | scheduled


def course_term_map(output) -> Dict[str, int]:
    """Ánh xạ mã môn -> học kỳ được xếp (đánh số từ 1)."""
    return {c.course_id: term.term for term in output.schedule for c in term.courses}


def check(label: str, condition: bool):
    """In kết quả một phép kiểm chứng PASS/FAIL."""
    print(f"   [{'PASS' if condition else 'FAIL'}] {label}")


def print_group_credit_summary(schedule, completed_courses: Dict[str, int], groups=None):
    """
    In Bảng tính tiến độ tích lũy tín chỉ chi tiết theo từng nhóm học phần trong CTĐT.
    Hiển thị đầy đủ 100% tên nhóm học phần, không bị rút gọn hay cắt xén dấu '...'.
    Kiểm tra chỉ tiêu từng nhóm và điều kiện tốt nghiệp toàn khóa.
    """
    if groups is None:
        groups = []

    current_term = max(completed_courses.values()) if completed_courses else 0
    sched_by_group = defaultdict(list)
    for t in schedule:
        for c in t.courses:
            sched_by_group[c.group_id].append((t.term, c))

    # Tự động tính toán độ rộng cột để hiển thị toàn bộ 100% tên nhóm, không cắt '...'
    max_desc = max(len("Tên nhóm học phần"), *(len(g.description) for g in groups)) if groups else 40
    desc_width = max(max_desc, 40) + 2
    prefix_len = 5 + 16 + desc_width  # Khoảng cách từ đầu dòng đến cột Chỉ tiêu
    line_len = prefix_len + 10 + 9 + 10 + 15 + 24

    print("\n" + "=" * line_len)
    print("  BẢNG TỔNG HỢP TIẾN ĐỘ TÍCH LŨY TÍN CHỈ THEO TỪNG NHÓM HỌC PHẦN (CTĐT)")
    print("=" * line_len)
    print(f"{'STT':<4} {'Mã nhóm':<16} {'Tên nhóm học phần':<{desc_width}} {'Chỉ tiêu':>9} {'Đã học':>8} {'Kế hoạch':>9} {'Tổng tích lũy':>14}  {'Đánh giá'}")
    print("-" * line_len)

    tot_req = 0
    tot_past = 0
    tot_future = 0
    tot_all = 0
    all_groups_passed = True

    for idx, g in enumerate(groups, start=1):
        sched = sched_by_group.get(g.id, [])
        past_cr = sum(c.credits for term, c in sched if term <= current_term)
        fut_cr = sum(c.credits for term, c in sched if term > current_term)
        all_cr = past_cr + fut_cr
        req = g.credits_target
        tot_req += req
        tot_past += past_cr
        tot_future += fut_cr
        tot_all += all_cr

        if all_cr == req:
            status = "✓ Đạt chuẩn (100%)"
        elif all_cr > req:
            status = f"✓ Đạt chuẩn (+{all_cr - req} TC)"
        else:
            status = f"[-] Thiếu {req - all_cr} TC"
            all_groups_passed = False

        print(f"{idx:02d}   {g.id:<16} {g.description:<{desc_width}} {req:>6} TC {past_cr:>5} TC {fut_cr:>6} TC {all_cr:>11} TC  {status}")

    # Xử lý các môn ngoài CTĐT (nếu có)
    if "NGOAI_CTDT" in sched_by_group:
        sched = sched_by_group["NGOAI_CTDT"]
        past_cr = sum(c.credits for term, c in sched if term <= current_term)
        fut_cr = sum(c.credits for term, c in sched if term > current_term)
        all_cr = past_cr + fut_cr
        tot_past += past_cr
        tot_future += fut_cr
        tot_all += all_cr
        print(f"--   {'NGOAI_CTDT':<16} {'Môn học ngoài CTĐT (Kỹ năng mềm)':<{desc_width}} {'0':>6} TC {past_cr:>5} TC {fut_cr:>6} TC {all_cr:>11} TC  ✓ Hoàn thành")

    print("-" * line_len)
    if all_groups_passed and tot_all >= tot_req:
        eval_final = "✓ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP"
    else:
        eval_final = "[-] CHƯA ĐỦ ĐIỀU KIỆN (Tín chỉ từng nhóm chưa đạt chuẩn)"
    print(f"     {'TỔNG CỘNG TOÀN KHÓA':<{prefix_len - 5}} {tot_req:>6} TC {tot_past:>5} TC {tot_future:>6} TC {tot_all:>11} TC  {eval_final}")
    print("=" * line_len + "\n")
