from __future__ import annotations
"""
Module: convert_data.py
Chuyển đổi dữ liệu CTĐT (ctdt_test_cn_cntt.json) và kế hoạch mở học phần (ke_hoach_mo_hp.json)
thành các list object theo schema trong schema.py (Group, Course).
"""

import copy
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# Gốc dự án phải nằm trong sys.path để import gói `curriculum` và `prechecks`
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from planner.aliases import AliasMap, build_alias_map
from planner.debug import debug_enabled
from curriculum.schema import Course, Group
from prechecks import validate_input

def load_curriculum_and_offerings(
    ctdt_path: str | Path,
    mo_hp_path: str | Path,
    dependencies_path: str | Path | None,
    unique_by_id: bool = True,
    type_code_style: str = "desc",   # "desc" -> "Bắt buộc"/"Tự chọn", "code" -> "BB"/"TC"
    type_code_source: str = "smart", # "smart" (ưu tiên theo nhóm CTĐT), "offering" (theo file mở môn), "ctdt"
    default_terms_offered: Optional[List[Tuple[int, int]]] = None,
    default_start_cohort: int = 2025,
    filter_no_offerings: bool = False,
    offering_rows: Sequence[dict] | None = None,
    alias_map: AliasMap | None = None,
) -> Tuple[List[Group], List[Course]]:
    """
    Đọc dữ liệu CTĐT và Kế hoạch mở học phần, chuyển thành List[Group] và List[Course].

    Args:
        ctdt_path: Đường dẫn file ctdt_test_cn_cntt.json
        mo_hp_path: Đường dẫn file ke_hoach_mo_hp.json
        dependencies_path: Đường dẫn file dependencies.json (tùy chọn, để nạp danh sách tiên quyết)
        unique_by_id: True nếu chỉ tạo 1 Course object cho mỗi mã môn duy nhất (87 môn).
                      False nếu tạo Course object cho mỗi lần môn xuất hiện trong nhóm (104 môn).
        type_code_style: 'desc' ('Bắt buộc' / 'Tự chọn') hoặc 'code' ('BB' / 'TC')
        type_code_source: 'smart' (chuẩn hóa theo nhóm CTĐT: _BB -> Bắt buộc, _TC -> Tự chọn),
                          'offering' (lấy theo file kế hoạch mở môn), hoặc 'ctdt'
        default_terms_offered: Danh sách cặp (term, cohort) mặc định nếu môn không có trong kế hoạch mở (mặc định [])
        default_start_cohort: Khóa bắt đầu mặc định nếu không có trong kế hoạch mở (mặc định 2025)
        filter_no_offerings: True nếu muốn lọc bỏ các môn không có kỳ mở (terms_offered rỗng). Mặc định False.
        offering_rows: Các dòng kế hoạch mở đã đọc sẵn; khi truyền vào thì không đọc lại tệp JSON.

    Returns:
        Tuple[List[Group], List[Course]]
    """
    if default_terms_offered is None:
        default_offerings: List[Tuple[int, int]] = []
    else:
        # Hỗ trợ cả List[Tuple[int, int]] và List[int] cũ
        default_offerings = [
            t if isinstance(t, tuple) else (int(t), default_start_cohort)
            for t in default_terms_offered
        ]

    # 1. Đọc file CTĐT (ctdt_test_cn_cntt.json)
    ctdt_file = Path(ctdt_path)
    if not ctdt_file.exists():
        raise FileNotFoundError(f"Không tìm thấy file CTĐT: {ctdt_file}")
    with open(ctdt_file, "r", encoding="utf-8") as f:
        ctdt_data = json.load(f)

    if alias_map is None:
        ctdt_ids = {
            hp["ma_hoc_phan"]
            for g_dict in ctdt_data.get("nhom_hoc_phan", [])
            for hp in g_dict.get("danh_sach_hoc_phan", [])
            if hp.get("ma_hoc_phan")
        }
        alias_map = build_alias_map(ctdt_ids)

    # 2. Đọc file Kế hoạch mở học phần (ke_hoach_mo_hp.json)
    mo_hp_file = Path(mo_hp_path)
    if offering_rows is None:
        if not mo_hp_file.exists():
            raise FileNotFoundError(f"Không tìm thấy file Kế hoạch mở HP: {mo_hp_file}")
        with open(mo_hp_file, "r", encoding="utf-8") as f:
            mo_hp_data = json.load(f)
    else:
        mo_hp_data = offering_rows

    # Gom nhóm thông tin mở môn theo mã môn chuẩn (đã quy đổi alias 1-1)
    mo_map: Dict[str, list] = defaultdict(list)
    for row in mo_hp_data:
        cid = row.get("course_id")
        if isinstance(cid, str):
            cid = alias_map.canonicalize_id(cid)
        mo_map[cid].append(row)

    # 3. Đọc quan hệ môn tiên quyết (nếu có dependencies_path)
    prereqs_map: Dict[str, List[str]] = defaultdict(list)
    if dependencies_path:
        deps_file = Path(dependencies_path)
        if deps_file.exists():
            with open(deps_file, "r", encoding="utf-8") as f:
                deps_data = json.load(f)

            if alias_map.alias_to_canonical:
                normalized_deps = []
                seen_edges = set()
                for d in deps_data:
                    src = d.get("source")
                    tgt = d.get("target")
                    canon_src = alias_map.canonicalize_id(src) if isinstance(src, str) else src
                    canon_tgt = alias_map.canonicalize_id(tgt) if isinstance(tgt, str) else tgt
                    edge = (canon_src, canon_tgt)
                    if edge in seen_edges:
                        continue
                    seen_edges.add(edge)
                    if canon_src != src or canon_tgt != tgt:
                        updated = dict(d)
                        updated["source"] = canon_src
                        updated["target"] = canon_tgt
                        normalized_deps.append(updated)
                    else:
                        normalized_deps.append(d)
                deps_data = normalized_deps

            report = validate_input(ctdt_data, deps_data)

            if not report["valid"]:
                details = "\n".join(report["errors"])
                raise ValueError(
                    "Dữ liệu tiên quyết không hợp lệ:\n" + details
                )

            if debug_enabled():
                for warning in report["warnings"]:
                    print(f"[PRECHECK WARNING] {warning}")

            for d in deps_data:
                # source là môn tiên quyết cần học trước của target
                src = d.get("source")
                tgt = d.get("target")
                if src and tgt and src not in prereqs_map[tgt]:
                    prereqs_map[tgt].append(src)



    # 4. Tạo danh sách Group theo schema.Group
    groups: List[Group] = []
    group_by_id: Dict[str, Group] = {}

    for g_dict in ctdt_data.get("nhom_hoc_phan", []):
        gid = g_dict["ma_nhom"]
        desc = g_dict.get("ten_nhom", "")
        credits_target = g_dict.get("so_tin_chi_yeu_cau", 0)
        course_ids = [hp["ma_hoc_phan"] for hp in g_dict.get("danh_sach_hoc_phan", [])]

        grp = Group(
            id=gid,
            description=desc,
            credits_target=credits_target,
            courses=course_ids,
        )
        groups.append(grp)
        group_by_id[gid] = grp

    # 5. Tạo danh sách Course theo schema.Course
    courses: List[Course] = []
    seen_cids: set = set()

    for g_dict in ctdt_data.get("nhom_hoc_phan", []):
        grp = group_by_id[g_dict["ma_nhom"]]
        for hp in g_dict.get("danh_sach_hoc_phan", []):
            cid = hp["ma_hoc_phan"]

            # Nếu unique_by_id=True, tránh tạo Course trùng lặp
            if unique_by_id and cid in seen_cids:
                continue
            seen_cids.add(cid)

            c_name = hp.get("ten_hoc_phan", "")
            course_credits = hp.get("so_tin_chi", 0)
            prereqs = list(prereqs_map.get(cid, []))

            # Xác định thông tin mở môn: danh sách cặp (term, cohort) và type_code
            if cid in mo_map:
                rows = mo_map[cid]
                # Ghi cả terms_offered và start_cohort thành từng pair (term, cohort)
                terms_offered = sorted(
                    list(
                        set(
                            (int(r["term"]), int(r["cohort"]))
                            for r in rows
                            if "term" in r and "cohort" in r
                        )
                    ),
                    key=lambda p: (p[0], p[1]),
                )
                offering_type_code = rows[0].get("course_type", "BB")
            elif grp.id == "TN_TC":
                # Khối tốt nghiệp (hard-code, không có trong ke_hoach_mo_hp.json): coi như mở ở mọi kỳ,
                # việc "đủ 110 TC mới được đăng ký" do ràng buộc mốc tín chỉ (Bit 6) đảm nhiệm.
                # Dùng khóa cũ nhất để không bị coi là "môn nợ" của các kỳ đã qua (xem detect_past_debt_courses).
                _all = [r for rs in mo_map.values() for r in rs if "term" in r and "cohort" in r]
                _oldest = min(int(r["cohort"]) for r in _all) if _all else 0
                terms_offered = sorted({(int(r["term"]), _oldest) for r in _all}) if _all else []
                offering_type_code = "TC"
            else:
                terms_offered = list(default_offerings)
                offering_type_code = "BB" if "_BB" in grp.id else "TC"

            # Xác định type_code ('Bắt buộc' / 'Tự chọn' hoặc 'BB' / 'TC')
            is_bb = ("_BB" in grp.id) if type_code_source in ("smart", "ctdt") else (offering_type_code == "BB")
            if type_code_style == "code":
                type_code = "BB" if is_bb else "TC"
            else:
                type_code = "Bắt buộc" if is_bb else "Tự chọn"

            course_obj = Course(
                id=cid,
                name=c_name,
                credits=course_credits,
                prerequisites=prereqs,
                terms_offered=terms_offered,
                type_code=type_code,
                group=grp,
            )
            courses.append(course_obj)

    # 6. Lọc bỏ các môn không có kỳ mở nếu filter_no_offerings=True
    if filter_no_offerings:
        return filter_courses_without_offerings(groups, courses)

    return groups, courses


def filter_courses_without_offerings(groups: List[Group], courses: List[Course]) -> tuple[List[Group], List[Course]]:
    """Create the solver view while keeping the full curriculum objects intact."""
    valid_cids = {course.id for course in courses if course.terms_offered}
    filtered_groups = [copy.copy(group) for group in groups]
    groups_by_id = {group.id: group for group in filtered_groups}

    for group in filtered_groups:
        dropped = [cid for cid in group.courses if cid not in valid_cids]
        if dropped:
            setattr(group, "dropped_due_to_no_offering", dropped)
        group.courses = [cid for cid in group.courses if cid in valid_cids]

    filtered_courses = []
    for course in courses:
        if course.id not in valid_cids:
            continue
        filtered_course = copy.copy(course)
        filtered_course.group = groups_by_id[course.group.id]
        filtered_courses.append(filtered_course)

    return filtered_groups, filtered_courses


if __name__ == "__main__":
    # Thiết lập UTF-8 output cho console trên Windows
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            reconfigure = getattr(sys.stdout, "reconfigure", None)
            if callable(reconfigure):
                reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass

    base_dir = Path(__file__).resolve().parent.parent / "Data" / "curriculum"
    main_ctdt_path = base_dir / "ctdt_test_cn_cntt.json"
    main_mo_hp_path = base_dir / "ke_hoach_mo_hp.json"
    deps_path = base_dir / "dependencies.json"

    print("=== ĐANG CHUYỂN ĐỔI DỮ LIỆU SANG SCHEMA OBJECTS ===")
    all_groups, all_courses = load_curriculum_and_offerings(
        ctdt_path=main_ctdt_path,
        mo_hp_path=main_mo_hp_path,
        dependencies_path=deps_path if deps_path.exists() else None,
        unique_by_id=True,
        type_code_style="desc",
        type_code_source="smart",
        filter_no_offerings=False,
    )

    # Lọc các môn không có kỳ mở (terms_offered rỗng)
    unoffered = [c for c in all_courses if not c.terms_offered]
    offered_courses = [c for c in all_courses if c.terms_offered]

    print(f"\n[!] DANH SÁCH {len(unoffered)} MÔN HỌC KHÔNG CÓ KỲ MỞ (terms_offered = []):")
    for u in unoffered:
        print(f"  * [KHÔNG CÓ KỲ MỞ] Mã: {u.id:<8} | Tên: {u.name:<40} | TC: {u.credits} | Loại: {u.type_code} | Nhóm: {u.group.id}")

    print(f"\n[1] DANH SÁCH NHÓM HỌC PHẦN (Tổng cộng: {len(all_groups)} Group):")
    for g in all_groups:
        print(f"  * [{g.id:15}] | Target: {g.credits_target:2} TC | {len(g.courses):2} môn | {g.description}")

    print(f"\n[2] DANH SÁCH MÔN HỌC ĐÃ LỌC (Tổng cộng: {len(offered_courses)} Course có kế hoạch mở):")
    for c in offered_courses:
        print(f"  * Mã: {c.id:<8} | Tên: {c.name:<35} | TC: {c.credits} | Tiên quyết: {str(c.prerequisites):<25} | Kỳ mở (Kỳ, Khóa): {c.terms_offered} | Loại: {c.type_code} | Nhóm: {c.group.id}")
