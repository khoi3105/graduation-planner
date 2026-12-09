#!/usr/bin/env python3
"""
MODULE TIỀN XỬ LÝ & BIỂU DIỄN DỮ LIỆU SIÊU ĐỒ THỊ (DATA PREPROCESSOR & HYPERGRAPH BUILDER)
File: ComputationalThinking_Group3/constraints_engine/preprocessor.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Hiện thực hóa toàn diện cấu trúc toán học theo MATHEMATICAL_FORMULATION.md:
  Siêu đồ thị Ràng buộc Thời gian:
    H = (V, E_{prereq}, W, O, K, P, d)
"""

import json
import sys
from pathlib import Path
from typing import List, Dict, Tuple, Optional, Any, Union

import networkx as nx
import numpy as np

# Gốc dự án (để import gói `curriculum`) và thư mục dữ liệu CTĐT
_engine_dir = Path(__file__).resolve().parent
_group_root = _engine_dir.parent
_data_dir = _group_root / "Data" / "curriculum"

if str(_group_root) not in sys.path:
    sys.path.insert(0, str(_group_root))

try:
    from curriculum.schema import Group, Course, SolverConfig, EquivalentGroup
    from curriculum.convert_data import load_curriculum_and_offerings
except ImportError:
    Group = Any
    Course = Any
    SolverConfig = Any
    EquivalentGroup = Any
    load_curriculum_and_offerings = None


# =============================================================================
# 0. NẠP DỮ LIỆU THÔ TỪ FOLDER MVP (RAW DATA INGESTION)
# =============================================================================
def load_raw_mvp_data(
    ctdt_path: Optional[Union[str, Path]] = None,
    mo_hp_path: Optional[Union[str, Path]] = None,
    dependencies_path: Optional[Union[str, Path]] = None,
    default_terms_offered: Optional[List[Tuple[int, int]]] = None,
) -> Tuple[List[Any], List[Any]]:
    """
    Nạp dữ liệu thô từ Data/curriculum/ctdt_test_cn_cntt.json, Data/curriculum/ke_hoach_mo_hp.json, Data/curriculum/dependencies.json
    và chuyển đổi thành List[Group] và List[Course] theo đúng schema.py.
    """
    if ctdt_path is None:
        ctdt_path = _data_dir / "ctdt_test_cn_cntt.json"
    if mo_hp_path is None:
        mo_hp_path = _data_dir / "ke_hoach_mo_hp.json"
    if dependencies_path is None:
        deps_file = _data_dir / "dependencies.json"
        dependencies_path = deps_file if deps_file.exists() else None

    # Mặc định không mở nếu môn không có trong kế hoạch mở
    if default_terms_offered is None:
        default_terms_offered = []

    if load_curriculum_and_offerings is None:
        raise ImportError("Không tìm thấy load_curriculum_and_offerings trong curriculum/convert_data.py")

    groups, courses = load_curriculum_and_offerings(
        ctdt_path=ctdt_path,
        mo_hp_path=mo_hp_path,
        dependencies_path=dependencies_path,
        unique_by_id=True,
        type_code_style="desc",
        type_code_source="smart",
        default_terms_offered=default_terms_offered,
        filter_no_offerings=True
    )
    return groups, courses


# =============================================================================
# 1. HÀM ÁNH XẠ ĐỊNH DANH (BIJECTIVE INDEXING FUNCTIONS)
# =============================================================================
def build_index_mappings(raw_courses, semesters, groups):
    """
    Tạo các hàm song ánh phi_C, phi_S, phi_G giữa chuỗi định danh và chỉ số nguyên liên tục:
      - phi_C: C -> V = {0, 1, ..., N_c - 1}
      - phi_S: S -> T = {0, 1, ..., N_s - 1}
      - phi_G: G -> {0, 1, ..., N_g - 1}
    """
    # 1. phi_C
    c_keys = []
    for c in raw_courses:
        if hasattr(c, "id"):
            c_keys.append(c.id)
        elif isinstance(c, dict) and "id" in c:
            c_keys.append(c["id"])
        elif isinstance(c, dict) and "course_id" in c:
            c_keys.append(c["course_id"])
        else:
            c_keys.append(str(c))

    course_to_id = {c_code: i for i, c_code in enumerate(c_keys)}
    id_to_course = {i: c_code for c_code, i in course_to_id.items()}

    # 2. phi_S
    s_keys = [str(s) for s in semesters]
    sem_to_id = {s_code: t for t, s_code in enumerate(s_keys)}
    id_to_sem = {t: s_code for s_code, t in sem_to_id.items()}

    # 3. phi_G
    g_keys = []
    for g in groups:
        if hasattr(g, "id"):
            g_keys.append(g.id)
        elif isinstance(g, dict) and "id" in g:
            g_keys.append(g["id"])
        elif isinstance(g, dict) and "group_id" in g:
            g_keys.append(g["group_id"])
        elif isinstance(g, dict) and "ma_nhom" in g:
            g_keys.append(g["ma_nhom"])
        else:
            g_keys.append(str(g))

    group_to_id = {g_code: g for g, g_code in enumerate(g_keys)}
    id_to_group = {g: g_code for g_code, g in group_to_id.items()}

    return (
        (course_to_id, id_to_course),
        (sem_to_id, id_to_sem),
        (group_to_id, id_to_group),
    )


# =============================================================================
# 2. VECTOR TẢI LƯỢNG MÔN HỌC (W)
# =============================================================================
def extract_course_attributes(courses_data, course_to_id):
    """
    Trích xuất vector tải lượng W in N^{N_c} (hoặc ma trận W in N^{N_c x 3}):
      - W: Vector tín chỉ tích lũy W_i
      - W_theory, W_lab: Tín chỉ lý thuyết và thực hành
      - is_mandatory: 1 nếu là môn bắt buộc, 0 nếu tự chọn
    """
    Nc = len(course_to_id)
    W = np.zeros(Nc, dtype=int)
    W_theory = np.zeros(Nc, dtype=int)
    W_lab = np.zeros(Nc, dtype=int)
    is_mandatory = np.zeros(Nc, dtype=int)

    for c in courses_data:
        cid = getattr(c, "id", None) or (c.get("course_id") or c.get("id") if isinstance(c, dict) else str(c))
        if cid not in course_to_id:
            continue
        idx = course_to_id[cid]

        credits = getattr(c, "credits", None) or (c.get("credits", 0) if isinstance(c, dict) else 0)
        W[idx] = int(credits)

        th = getattr(c, "theory", None) or (c.get("theory", c.get("theory_credits", 0)) if isinstance(c, dict) else 0)
        lb = getattr(c, "lab", None) or (c.get("lab", c.get("lab_credits", 0)) if isinstance(c, dict) else 0)
        W_theory[idx] = int(th)
        W_lab[idx] = int(lb)

        type_code = getattr(c, "type_code", None) or (c.get("type_code", c.get("type", "")) if isinstance(c, dict) else "")
        if str(type_code).lower() in ("bb", "bắt buộc", "bat buoc", "mandatory"):
            is_mandatory[idx] = 1
        elif hasattr(c, "group") and hasattr(c.group, "id") and "_bb" in c.group.id.lower():
            is_mandatory[idx] = 1
        else:
            is_mandatory[idx] = 0

    return W, W_theory, W_lab, is_mandatory


# =============================================================================
# 3. TOÁN TỬ KHẢ DỤNG MỞ MÔN (MA TRẬN O)
# =============================================================================
def build_availability_matrix(
    courses_or_schedule,
    course_to_id: Dict[str, int],
    sem_to_id: Dict[str, int],
    terms_per_year: int = 3,
    fallback_open_all: bool = True,
    cohort: Optional[int] = None,
    allow_fast_track: bool = True
) -> np.ndarray:
    """
    Xây dựng Ma trận nhị phân O in {0, 1}^{N_c x N_s}:
      O_{i, t} = I( (phi_C^{-1}(i), phi_S^{-1}(t)) in SchedulePlan )
    Quy tắc phân định khóa (Cohort) & Chu kỳ mở lại hàng năm (t = terms_per_year):
      - Khi allow_fast_track=True (Mặc định): Cho phép học vượt linh hoạt. Môn học mở định kỳ
        tại mọi học kỳ trong năm có (t % terms_per_year) + 1 trùng với kỳ mở môn. Sinh viên
        được phép học vượt môn ở các năm sau miễn thỏa mãn môn tiên quyết (DAG). Điều này giúp
        tối đa hóa tải tín chỉ từng kỳ (lên sát trần C_max, ví dụ 17-20 TC) và tốt nghiệp sớm.
      - Khi allow_fast_track=False: Khóa chặt theo niên chế từng năm (Năm 1 chỉ học môn Năm 1...).
        Môn của Năm k mở lần đầu tại Kỳ cơ sở: base_term = (Year - 1) * t + (term_in_year - 1).
    """
    Nc = len(course_to_id)
    Ns = len(sem_to_id)
    O = np.zeros((Nc, Ns), dtype=int)

    # Tìm max_cohort từ dữ liệu mở môn để xác định mốc Năm 1 (ví dụ 2026 là Năm 1)
    cohorts_found = []
    if courses_or_schedule:
        for c in courses_or_schedule:
            t_off = getattr(c, "terms_offered", None) or (c.get("terms_offered") if isinstance(c, dict) else None)
            if t_off:
                for item in t_off:
                    if isinstance(item, (tuple, list)) and len(item) >= 2:
                        try:
                            cohorts_found.append(int(item[1]))
                        except (ValueError, TypeError):
                            pass
    max_cohort = max(cohorts_found) if cohorts_found else (cohort or 2026)

    if courses_or_schedule and hasattr(courses_or_schedule[0], "id"):
        for c in courses_or_schedule:
            if c.id not in course_to_id:
                continue
            i = course_to_id[c.id]

            terms_offered = getattr(c, "terms_offered", [])
            allowed_terms = getattr(c, "terms", [])

            if terms_offered:
                for item in terms_offered:
                    if isinstance(item, (tuple, list)) and len(item) >= 2:
                        term_num, c_val = item[0], item[1]
                        t_in_year = (int(term_num) - 1) % terms_per_year
                        if allow_fast_track:
                            base_term = t_in_year
                        else:
                            year_idx = max(0, max_cohort - int(c_val))
                            base_term = year_idx * terms_per_year + t_in_year
                        for rep in range(base_term, Ns, terms_per_year):
                            O[i, rep] = 1
                    elif isinstance(item, int):
                        t_in_year = (int(item) - 1) % terms_per_year
                        for rep in range(t_in_year, Ns, terms_per_year):
                            O[i, rep] = 1
            elif allowed_terms:
                for term_num in allowed_terms:
                    t_in_year = (int(term_num) - 1) % terms_per_year
                    for rep in range(t_in_year, Ns, terms_per_year):
                        O[i, rep] = 1
            elif fallback_open_all:
                O[i, :] = 1

    elif courses_or_schedule and isinstance(courses_or_schedule[0], dict):
        first = courses_or_schedule[0]
        if "semester_id" in first:
            for entry in courses_or_schedule:
                c_idx = course_to_id.get(entry["course_id"])
                t_idx = sem_to_id.get(entry["semester_id"])
                if c_idx is not None and t_idx is not None:
                    O[c_idx, t_idx] = 1
        else:
            for c_dict in courses_or_schedule:
                cid = c_dict.get("id") or c_dict.get("course_id")
                if cid not in course_to_id:
                    continue
                i = course_to_id[cid]
                terms_offered = c_dict.get("terms_offered", [])
                allowed_terms = c_dict.get("terms", [])
                if terms_offered:
                    for item in terms_offered:
                        if isinstance(item, (tuple, list)) and len(item) >= 2:
                            term_num, c_val = item[0], item[1]
                            t_in_year = (int(term_num) - 1) % terms_per_year
                            if allow_fast_track:
                                base_term = t_in_year
                            else:
                                year_idx = max(0, max_cohort - int(c_val))
                                base_term = year_idx * terms_per_year + t_in_year
                            for rep in range(base_term, Ns, terms_per_year):
                                O[i, rep] = 1
                        elif isinstance(item, int):
                            t_in_year = (int(item) - 1) % terms_per_year
                            for rep in range(t_in_year, Ns, terms_per_year):
                                O[i, rep] = 1
                elif allowed_terms:
                    for term_num in allowed_terms:
                        t_in_year = (int(term_num) - 1) % terms_per_year
                        for rep in range(t_in_year, Ns, terms_per_year):
                            O[i, rep] = 1
                elif fallback_open_all:
                    O[i, :] = 1
    else:
        O[:, :] = 1

    if fallback_open_all:
        for i in range(Nc):
            if np.sum(O[i, :]) == 0:
                O[i, :] = 1

    return O


# =============================================================================
# 4. CẤU TRÚC KHUNG CTĐT (TENSOR K = <M_must, E_opt, REQ>)
# =============================================================================
def build_curriculum_matrices(
    groups_data,
    courses_data,
    course_to_id,
    group_to_id,
    dropped_due_to_no_offering: Optional[Dict[str, List[str]]] = None,
    warnings: Optional[List[str]] = None,
):
    """
    Gom nhóm toàn bộ quy chế tốt nghiệp vào bộ K = <M^{must}, E^{opt}, REQ>:
      - M^{must} in {0, 1}^{N_g x N_c}: 1 nếu môn i bắt buộc trong nhóm g
      - E^{opt}  in {0, 1}^{N_g x N_c}: 1 nếu môn i là tự chọn trong nhóm g
      - REQ      in N^{N_g}            : Ngưỡng tín chỉ tối thiểu nhóm g
    """
    Ng = len(group_to_id)
    Nc = len(course_to_id)

    M_must = np.zeros((Ng, Nc), dtype=int)
    E_opt = np.zeros((Ng, Nc), dtype=int)
    REQ = np.zeros(Ng, dtype=int)

    c_credits = {}
    for c in courses_data:
        cid = getattr(c, "id", None) or (c.get("id") or c.get("course_id") if isinstance(c, dict) else str(c))
        cr = getattr(c, "credits", None) or (c.get("credits", 0) if isinstance(c, dict) else 0)
        c_credits[cid] = int(cr)

    for g_item in groups_data:
        gid = getattr(g_item, "id", None) or (g_item.get("id") or g_item.get("ma_nhom") or g_item.get("group_id") if isinstance(g_item, dict) else str(g_item))
        if gid not in group_to_id:
            continue
        g = group_to_id[gid]

        target = getattr(g_item, "credits_target", None)
        if target is None and isinstance(g_item, dict):
            target = g_item.get("credits_target", g_item.get("min_credits", g_item.get("so_tin_chi_yeu_cau", 0)))
        REQ[g] = int(target) if target else 0

        # Lọc danh sách môn thuộc nhóm g
        # Nhóm tự do (CN_TD) lấy trực tiếp toàn bộ danh mục môn quy định trong CTĐT của nhóm
        if gid == "CN_TD" or "_td" in gid.lower():
            raw_cids = getattr(g_item, "courses", None) or (g_item.get("courses", g_item.get("danh_sach_hoc_phan", [])) if isinstance(g_item, dict) else [])
            g_cids = []
            for item in raw_cids:
                if isinstance(item, str):
                    g_cids.append(item)
                elif isinstance(item, dict):
                    g_cids.append(item.get("ma_hoc_phan", item.get("course_id", item.get("id", ""))))
        else:
            g_cids = [
                getattr(c, "id", None) or c.get("id")
                for c in courses_data
                if (hasattr(c, "group") and hasattr(c.group, "id") and c.group.id == gid)
            ]
            if not g_cids:
                raw_cids = getattr(g_item, "courses", None) or (g_item.get("courses", g_item.get("danh_sach_hoc_phan", [])) if isinstance(g_item, dict) else [])
                for item in raw_cids:
                    if isinstance(item, str):
                        g_cids.append(item)
                    elif isinstance(item, dict):
                        g_cids.append(item.get("ma_hoc_phan", item.get("course_id", item.get("id", ""))))

        total_group_credits = sum(c_credits.get(cid, 0) for cid in g_cids)
        is_strict_mandatory = (total_group_credits <= REQ[g]) or ("_bb" in gid.lower() and total_group_credits == REQ[g])
        dropped = (dropped_due_to_no_offering or {}).get(gid) or []
        if is_strict_mandatory and dropped and warnings is not None:
            warnings.append(
                f"Group {gid} became fully mandatory because {len(dropped)} course(s) were dropped "
                f"for having no scheduled offering: {dropped}"
            )

        for cid in g_cids:
            if cid in course_to_id:
                c_idx = course_to_id[cid]
                if is_strict_mandatory:
                    M_must[g, c_idx] = 1
                else:
                    E_opt[g, c_idx] = 1

    return M_must, E_opt, REQ


# =============================================================================
# 5. TRẠNG THÁI SINH VIÊN (P) & TÍN CHỈ CÒN THIẾU (DELTA REQ)
# =============================================================================
def parse_completed_courses(
    completed_input: Any,
    course_to_id: Dict[str, int],
    courses_list: List[Any],
    cohort: int = 2025,
    current_year: int = 2026,
    terms_per_year: int = 3
) -> Tuple[np.ndarray, Dict[int, int], int]:
    """
    Xử lý thông tin môn đã học và ánh xạ vào học kỳ quá khứ:
      - Nhận completed_input (List[str], Dict[str, int], List[Tuple[str, int]], List[Dict])
      - Trả về:
          P: vector trạng thái đã hoàn thành {0, 1}^Nc
          completed_term_map: dict {course_idx: term_idx (0-indexed)}
          current_term: học kỳ hiện tại (0-indexed)
    """
    Nc = len(course_to_id)
    P = np.zeros(Nc, dtype=int)
    completed_term_map = {}

    # Xây dựng bảng tra cứu course_obj
    course_obj_map = {}
    for c in courses_list:
        cid = getattr(c, "id", None) or (c.get("id") if isinstance(c, dict) else None)
        if cid:
            course_obj_map[cid] = c

    # Bảng tra cứu học kỳ khuyến nghị theo chu kỳ đào tạo
    rec_term_map = {}
    for cid, c in course_obj_map.items():
        offerings = getattr(c, "terms_offered", [])
        if offerings:
            for t_val, c_val in offerings:
                year_offset = max(0, (2026 - int(c_val)) * terms_per_year)
                abs_term = year_offset + int(t_val) - 1  # 0-indexed
                if cid not in rec_term_map or abs_term < rec_term_map[cid]:
                    rec_term_map[cid] = abs_term

    cohort_offset = max(0, (current_year - cohort) * terms_per_year)

    if isinstance(completed_input, dict):
        for cid, t_val in completed_input.items():
            if cid in course_to_id:
                idx = course_to_id[cid]
                P[idx] = 1
                t_idx = (int(t_val) - 1) if int(t_val) >= 1 else int(t_val)
                completed_term_map[idx] = t_idx

    elif isinstance(completed_input, list):
        for item in completed_input:
            if isinstance(item, str):
                cid = item
                if cid in course_to_id:
                    idx = course_to_id[cid]
                    P[idx] = 1
                    t_idx = rec_term_map.get(cid, 0)
                    if cohort_offset > 0:
                        c_obj = course_obj_map.get(cid)
                        open_terms = [min(p[0], p[1]) for p in getattr(c_obj, "terms_offered", [])] if c_obj else [1]
                        target_mod = ((open_terms[0] if open_terms else 1) - 1) % terms_per_year
                        candidates = [t for t in range(cohort_offset) if (t % terms_per_year) == target_mod]
                        t_idx = candidates[0] if candidates else (cohort_offset - 1)
                    completed_term_map[idx] = t_idx
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                cid, t_val = item[0], item[1]
                if cid in course_to_id:
                    idx = course_to_id[cid]
                    P[idx] = 1
                    t_idx = (int(t_val) - 1) if int(t_val) >= 1 else int(t_val)
                    completed_term_map[idx] = t_idx
            elif isinstance(item, dict):
                cid = item.get("course_id") or item.get("id")
                t_val = item.get("term", 1)
                if cid and cid in course_to_id:
                    idx = course_to_id[cid]
                    P[idx] = 1
                    t_idx = (int(t_val) - 1) if int(t_val) >= 1 else int(t_val)
                    completed_term_map[idx] = t_idx

    if completed_term_map:
        current_term = max(cohort_offset, max(completed_term_map.values()) + 1)
    else:
        current_term = 0

    return P, completed_term_map, current_term


def build_student_status_and_delta(
    completed_courses: Any,
    course_to_id: Dict[str, int],
    W: np.ndarray,
    M_must: np.ndarray,
    E_opt: np.ndarray,
    REQ: np.ndarray
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Trạng thái P in {0, 1}^{N_c} và hàm tính tín chỉ còn thiếu:
      Delta REQ_g = max(0, REQ_g - sum_{i} W_i * P_i * E_{g, i}^{opt})
    """
    Nc = len(course_to_id)
    Ng = len(REQ)
    P = np.zeros(Nc, dtype=int)

    if isinstance(completed_courses, dict):
        keys = completed_courses.keys()
    elif isinstance(completed_courses, list):
        keys = [x if isinstance(x, str) else (x[0] if isinstance(x, (tuple, list)) else x.get("course_id")) for x in completed_courses]
    else:
        keys = []

    for cid in keys:
        if cid and cid in course_to_id:
            P[course_to_id[cid]] = 1

    delta_REQ = np.zeros(Ng, dtype=int)
    for g in range(Ng):
        earned_elective = sum(int(W[i]) * int(P[i]) * int(E_opt[g, i]) for i in range(Nc))
        delta_REQ[g] = max(0, int(REQ[g]) - earned_elective)

    return P, delta_REQ


# =============================================================================
# 5.B. PHÁT HIỆN MÔN NỢ TỪ CÁC KỲ QUÁ KHỨ & LỊCH HỌC LẠI VỚI KHÓA ĐÀN EM
# =============================================================================
def detect_past_debt_courses(
    courses: List[Any],
    completed_courses: Any,
    course_to_id: Dict[str, int],
    current_term: int,
    terms_per_year: int = 3,
    cohort: int = 2025,
) -> Tuple[Dict[int, int], List[Dict[str, Any]]]:
    """
    Phát hiện các môn học trong CTĐT đáng lẽ đã mở ở các kỳ quá khứ (t < current_term)
    nhưng sinh viên chưa học (môn nợ).
    Xác định kỳ tương lai đầu tiên khi khóa đàn em (khóa nhỏ tuổi hơn) học môn đó
    để bắt buộc ưu tiên học lại vào kỳ đó:
      target_term = current_term + ((earliest_term_in_year - (current_term % terms_per_year)) % terms_per_year)
    """
    debt_schedule: Dict[int, int] = {}
    debt_info_list: List[Dict[str, Any]] = []

    if current_term <= 0 or not completed_courses:
        return debt_schedule, debt_info_list

    if isinstance(completed_courses, dict):
        completed_cids = set(completed_courses.keys())
    elif isinstance(completed_courses, list):
        completed_cids = {x if isinstance(x, str) else (x[0] if isinstance(x, (tuple, list)) else x.get("course_id")) for x in completed_courses}
    else:
        completed_cids = set()

    cohorts_found = []
    for c in courses:
        t_off = getattr(c, "terms_offered", None) or (c.get("terms_offered") if isinstance(c, dict) else None)
        if t_off:
            for item in t_off:
                if isinstance(item, (tuple, list)) and len(item) >= 2:
                    try:
                        cohorts_found.append(int(item[1]))
                    except (ValueError, TypeError):
                        pass
    max_cohort = max(cohorts_found) if cohorts_found else 2026

    for c in courses:
        cid = getattr(c, "id", None) or (c.get("course_id") or c.get("id") if isinstance(c, dict) else str(c))
        if cid in completed_cids or cid not in course_to_id:
            continue
        c_idx = course_to_id[cid]

        terms_offered = getattr(c, "terms_offered", []) or (c.get("terms_offered", []) if isinstance(c, dict) else [])
        if not terms_offered:
            continue

        earliest_base_term = None
        earliest_term_in_year = None
        for item in terms_offered:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                term_num, c_val = item[0], item[1]
                year_idx = max(0, max_cohort - int(c_val))
                t_in_year = (int(term_num) - 1) % terms_per_year
                base_term = year_idx * terms_per_year + t_in_year
                if earliest_base_term is None or base_term < earliest_base_term:
                    earliest_base_term = base_term
                    earliest_term_in_year = t_in_year

        if earliest_base_term is not None and earliest_base_term < current_term:
            offset = (earliest_term_in_year - (current_term % terms_per_year)) % terms_per_year
            target_term = current_term + offset
            debt_schedule[c_idx] = target_term
            c_name = getattr(c, "name", None) or (c.get("name", "") if isinstance(c, dict) else "")
            c_credits = getattr(c, "credits", 0) or (c.get("credits", 0) if isinstance(c, dict) else 0)
            debt_info_list.append({
                "course_id": cid,
                "course_name": c_name,
                "credits": c_credits,
                "origin_term": earliest_base_term + 1,
                "target_term": target_term + 1,
                "term_in_year": earliest_term_in_year + 1,
            })

    return debt_schedule, debt_info_list


# =============================================================================
# 6. ĐỒ THỊ TIÊN QUYẾT DAG (E_{prereq}) & VECTOR ĐỘ SÂU PHỤ THUỘC (d)
# =============================================================================
def parse_prerequisites_dag(courses_or_deps, course_to_id):
    """
    Trích xuất E_{prereq} và tính vector độ sâu phụ thuộc d_i = |Descendants(i)| + 1
    thông qua thuật toán duyệt Tô-pô trên DAG.
    """
    dag_edges = []
    G = nx.DiGraph()

    for idx in course_to_id.values():
        G.add_node(idx)

    if courses_or_deps and hasattr(courses_or_deps[0], "id") and hasattr(courses_or_deps[0], "prerequisites"):
        for c in courses_or_deps:
            if c.id not in course_to_id:
                continue
            v = course_to_id[c.id]
            for p_code in c.prerequisites:
                if p_code in course_to_id:
                    u = course_to_id[p_code]
                    dag_edges.append((u, v))
                    G.add_edge(u, v)

    elif courses_or_deps and isinstance(courses_or_deps[0], (tuple, list)):
        for u_code, v_code in courses_or_deps:
            if u_code in course_to_id and v_code in course_to_id:
                u, v = course_to_id[u_code], course_to_id[v_code]
                dag_edges.append((u, v))
                G.add_edge(u, v)

    elif courses_or_deps and isinstance(courses_or_deps[0], dict):
        for d in courses_or_deps:
            u_code = d.get("source") or d.get("prereq")
            v_code = d.get("target") or d.get("course")
            if u_code in course_to_id and v_code in course_to_id:
                u, v = course_to_id[u_code], course_to_id[v_code]
                dag_edges.append((u, v))
                G.add_edge(u, v)

    if not nx.is_directed_acyclic_graph(G):
        cycles = list(nx.simple_cycles(G))
        raise ValueError(f"Lỗi: Danh mục môn học tồn tại chu trình tiên quyết kín: {cycles}")

    # Tính vector độ sâu phụ thuộc d_i = |Descendants(i)| + 1
    Nc = len(course_to_id)
    d = np.zeros(Nc, dtype=int)
    for i in range(Nc):
        if i in G:
            d[i] = len(nx.descendants(G, i)) + 1
        else:
            d[i] = 1

    return dag_edges, G, d


# Khối tốt nghiệp (TN_TC): mỗi phương án xếp trọn 1 học kỳ, chỉ được đăng ký khi đã tích lũy đủ số TC này
GRADUATION_GROUP_ID = "TN_TC"
GRADUATION_MIN_CREDITS = 110


def build_graduation_milestones(groups_data, course_to_id: Dict[str, int], min_credits: int = GRADUATION_MIN_CREDITS):
    """
    Sinh danh sách mốc [(chỉ_số_môn, min_tín_chỉ_tích_lũy)] cho các môn trong nhóm TN_TC,
    để constraints_milestones ép: x[v, t] = 1 => tín chỉ tích lũy trước kỳ t >= min_credits.
    Trả về [] nếu CTĐT không có nhóm TN_TC.
    """
    milestones = []
    for g in groups_data:
        gid = getattr(g, "id", None) or (g.get("id") or g.get("ma_nhom", "") if isinstance(g, dict) else str(g))
        if gid != GRADUATION_GROUP_ID:
            continue
        raw = getattr(g, "courses", None) or (g.get("courses", g.get("danh_sach_hoc_phan", [])) if isinstance(g, dict) else [])
        for item in raw:
            cid = item if isinstance(item, str) else item.get("ma_hoc_phan", item.get("course_id", item.get("id", "")))
            if cid in course_to_id:
                milestones.append((course_to_id[cid], int(min_credits)))
    return milestones


# =============================================================================
# 7. TRÍCH XUẤT CỤM MÔN THAY THẾ (SOS1 MUTUAL EXCLUSION)
# =============================================================================
def extract_mutually_exclusive_groups(
    groups_data,
    courses_data,
    course_to_id: Dict[str, int]
) -> List[List[int]]:
    """
    Nhận diện các tập S_{alt} subset V chỉ được chọn tối đa 1 môn (Bộ 3 KHXH đại cương).
    """
    exclusive_groups = []

    for g in groups_data:
        gid = getattr(g, "id", None) or (g.get("id") or g.get("ma_nhom", "") if isinstance(g, dict) else str(g))
        # TN_TC: khối tốt nghiệp chọn đúng 1 trong 3 phương án (Khóa luận / Thực tập / Thực tập dự án)
        if "khxh" in gid.lower() or "dc_khxh_tc" in gid.lower() or gid == GRADUATION_GROUP_ID:
            cids = [
                getattr(c, "id", None) or c.get("id")
                for c in courses_data
                if (hasattr(c, "group") and hasattr(c.group, "id") and c.group.id == gid)
            ]
            indices = [course_to_id[cid] for cid in cids if cid in course_to_id]
            if len(indices) > 1:
                exclusive_groups.append(indices)

    return exclusive_groups


# =============================================================================
# 7b. HỌC PHẦN TƯƠNG ĐƯƠNG (EQUIVALENCE MAPPING - NHIỆM VỤ 1)
# =============================================================================
def load_equivalent_courses(json_path: Optional[Union[str, Path]] = None) -> List[Any]:
    """
    Nạp danh sách nhóm học phần tương đương từ file JSON (mặc định: Data/curriculum/equivalent_courses.json).

    Mỗi phần tử JSON có dạng:
      {"equivalent_id", "name", "target_group", "credits", "courses": [...], "description"}

    Returns:
        List[EquivalentGroup] theo đúng thứ tự trong file.
    """
    path = Path(json_path) if json_path else (_data_dir / "equivalent_courses.json")
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file học phần tương đương: {path}")

    with open(path, "r", encoding="utf-8") as f:
        raw_items = json.load(f)

    groups = []
    for item in raw_items:
        groups.append(EquivalentGroup(
            equivalent_id=item["equivalent_id"],
            name=item.get("name", ""),
            target_group=item.get("target_group"),
            credits=int(item.get("credits", 0)),
            courses=list(item.get("courses", [])),
            description=item.get("description", ""),
        ))
    return groups


def apply_equivalent_credit_transfer(
    equivalent_groups: List[Any],
    completed_courses: List[str],
    course_to_id: Dict[str, int],
    M_must: np.ndarray,
) -> Tuple[List[str], List[str]]:
    """
    Quy đổi môn ĐÃ ĐỖ nằm NGOÀI danh mục hiện hành sang môn tương đương trong danh mục
    (ví dụ: sinh viên đã đỗ MTH00001 - mã cũ - thì Vi tích phân 1 (MTH00005) được xem là đã hoàn thành).

    Quy tắc: nếu nhóm có môn đã đỗ nằm ngoài danh mục và chưa có môn nào trong danh mục
    được đỗ, chọn 1 môn đại diện trong danh mục (ưu tiên môn bắt buộc) và coi như đã hoàn thành.

    Returns:
        (extra_completed, notes): danh sách mã môn trong danh mục được coi là đã đỗ thêm
        và ghi chú giải thích.
    """
    done = set(completed_courses)
    extra: List[str] = []
    notes: List[str] = []

    for eg in equivalent_groups:
        done_outside = [c for c in eg.courses if c in done and c not in course_to_id]
        catalog_members = [c for c in eg.courses if c in course_to_id]
        if not done_outside or not catalog_members:
            continue
        if any(c in done for c in catalog_members):
            continue  # Đã có môn trong danh mục được đỗ -> không cần quy đổi thêm

        representative = next(
            (c for c in catalog_members if M_must[:, course_to_id[c]].any()),
            catalog_members[0],
        )
        extra.append(representative)
        notes.append(
            f"[{eg.equivalent_id}] Môn đã đỗ {done_outside} (ngoài danh mục) được quy đổi thành "
            f"hoàn thành môn {representative}."
        )
    return extra, notes


def build_equivalent_index_groups(
    equivalent_groups: List[Any],
    course_to_id: Dict[str, int],
    group_to_id: Dict[str, int],
    P: np.ndarray,
    M_must: np.ndarray,
    E_opt: Optional[np.ndarray] = None,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Ánh xạ các nhóm tương đương sang chỉ số (index) trong đồ thị môn học.

    Mỗi phần tử trả về là dict:
      {"equivalent_id": str, "target_group": str, "target_g": int,
       "members": List[int]   # chỉ số các môn thuộc nhóm VÀ có trong danh mục hiện hành,
       "credits": int}

    target_group để trống (None) -> tự lấy nhóm CTĐT của môn đầu tiên trong nhóm có mặt trong danh mục
    (dùng cho danh mục thay thế mã cũ <-> mã mới của Khoa, nơi nhóm CTĐT phụ thuộc từng chuyên ngành).
    Nhóm không có môn nào trong danh mục hiện hành được bỏ qua (không cảnh báo).

    Nhóm bị loại (kèm cảnh báo) nếu:
      - target_group không tồn tại trong CTĐT;
      - có >= 2 môn trong nhóm đã đỗ (không thể áp SOS1);
      - có >= 2 môn trong nhóm cùng là môn BẮT BUỘC (mâu thuẫn với loại trừ).
    """
    index_groups: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for eg in equivalent_groups:
        members: List[int] = []
        for cid in eg.courses:
            if cid in course_to_id and course_to_id[cid] not in members:
                members.append(course_to_id[cid])

        if not members:
            continue

        if eg.target_group is None:
            target_g = next(
                (
                    int(g)
                    for i in members
                    for g in range(M_must.shape[0])
                    if M_must[g, i] == 1 or (E_opt is not None and E_opt[g, i] == 1)
                ),
                None,
            )
            if target_g is None:
                continue
        else:
            target_g = group_to_id.get(eg.target_group)
        if target_g is None:
            warnings.append(
                f"[{eg.equivalent_id}] Bỏ qua: target_group '{eg.target_group}' không tồn tại trong CTĐT."
            )
            continue

        if sum(1 for i in members if P[i] == 1) > 1:
            warnings.append(
                f"[{eg.equivalent_id}] Bỏ qua loại trừ: có nhiều hơn 1 môn trong nhóm đã đỗ."
            )
            continue

        if sum(1 for i in members if M_must[:, i].any()) > 1:
            warnings.append(
                f"[{eg.equivalent_id}] Bỏ qua loại trừ: nhiều môn trong nhóm cùng là môn bắt buộc của CTĐT."
            )
            continue

        index_groups.append({
            "equivalent_id": eg.equivalent_id,
            "target_group": eg.target_group if eg.target_group is not None else next(
                gid for gid, g in group_to_id.items() if g == target_g
            ),
            "target_g": target_g,
            "members": members,
            "credits": int(eg.credits),
        })

    return index_groups, warnings


# =============================================================================
# 8. PIPELINE HỢP NHẤT TOÀN DIỆN (UNIFIED HYPERGRAPH PIPELINE)
# =============================================================================
def prepare_academic_data(
    groups: Optional[List[Any]] = None,
    courses: Optional[List[Any]] = None,
    config: Optional[Any] = None,
    num_terms: int = 12,
    terms_per_year: int = 3,
    equivalent_groups: Optional[List[Any]] = None,
    **extra_data
) -> Dict[str, Any]:
    """
    Xây dựng toàn bộ Siêu đồ thị H = (V, E_{prereq}, W, O, K, P, d)
    và các cấu trúc toán học theo MATHEMATICAL_FORMULATION.md.
    Mọi tham số mở rộng qua extra_data sẽ được tích hợp vào bundle.

    Mở rộng (Nhiệm vụ 1 & 2):
      - equivalent_groups: nhóm học phần tương đương (mặc định lấy từ config.equivalent_groups;
        rỗng = không áp dụng quy đổi). Bundle bổ sung "equivalent_groups",
        "equivalent_index_groups", "equivalent_notes".
      - pinned_courses: lấy từ config.pinned_courses -> bundle["pinned_courses"].
    """
    if groups is None or courses is None:
        groups, courses = load_raw_mvp_data()

    if config is None:
        if SolverConfig is not None:
            config = SolverConfig()
        else:
            config = type("Config", (), {"completed_courses": [], "min_credits_per_term": 14, "max_credits_per_term": 20, "max_terms": 21})()

    cohort = extra_data.get("cohort", getattr(config, "cohort", 2025))
    completed = extra_data.get("completed_courses") or getattr(config, "completed_courses", [])

    # Tự động nạp các môn đã học nếu môn đó nằm trong ke_hoach_mo_hp nhưng chưa có trong CTĐT
    known_cids = {getattr(c, "id", None) or (c.get("id") if isinstance(c, dict) else None) for c in courses}
    completed_keys = list(completed.keys()) if isinstance(completed, dict) else [
        x if isinstance(x, str) else (x[0] if isinstance(x, (tuple, list)) else x.get("course_id"))
        for x in (completed or [])
    ]
    missing_cids = [cid for cid in completed_keys if cid and cid not in known_cids]

    # Học phần tương đương: môn đã đỗ NGOÀI danh mục nhưng có môn tương đương TRONG danh mục
    # (vd: mã cũ MTH00001 <-> MTH00005) thì KHÔNG nạp thành môn giả "NGOAI_CTDT". Nếu nạp, nó trở thành
    # một môn trong danh mục nên apply_equivalent_credit_transfer không bao giờ quy đổi, và ràng buộc
    # "tối đa 1 môn mỗi nhóm tương đương" khiến bài toán INFEASIBLE (môn cũ đã đỗ + môn mới bắt buộc).
    if equivalent_groups is None:
        equivalent_groups = list(getattr(config, "equivalent_groups", []) or [])
    transferable = {
        cid
        for eg in equivalent_groups
        if any(member in known_cids for member in eg.courses)
        for cid in eg.courses
    }
    missing_cids = [cid for cid in missing_cids if cid not in transferable]
    if missing_cids:
        for mcid in missing_cids:
            dummy_group = Group(id="NGOAI_CTDT", description="Môn ngoài CTĐT", credits_target=0, courses=[mcid]) if Group is not None else type("G", (), {"id": "NGOAI_CTDT"})()
            # Môn ngoài CTĐT đã hoàn thành: nạp trực tiếp thành Course object động từ danh mục mở môn (hoàn toàn không hardcode)
            c_name = f"Học phần {mcid}"
            c_credits = 3
            try:
                mo_hp_file = _data_dir / "ke_hoach_mo_hp.json"
                if mo_hp_file.exists():
                    import json as _json
                    with open(mo_hp_file, "r", encoding="utf-8") as _f:
                        for _row in _json.load(_f):
                            if _row.get("course_id") == mcid:
                                c_name = _row.get("course_name", c_name)
                                c_credits = int(_row.get("credits", c_credits))
                                break
            except Exception:
                pass
            extra_c = Course(
                id=mcid,
                name=c_name,
                credits=c_credits,
                prerequisites=[],
                terms_offered=[(1, cohort)],
                type_code="Tự chọn",
                group=dummy_group
            ) if Course is not None else {"id": mcid, "name": c_name, "credits": c_credits}
            courses.append(extra_c)

    Ns = min(num_terms, getattr(config, "max_terms", num_terms))
    semesters = [f"Term_{t+1}" for t in range(Ns)]

    (course_to_id, id_to_course), (sem_to_id, id_to_sem), (group_to_id, id_to_group) = build_index_mappings(
        raw_courses=courses,
        semesters=semesters,
        groups=groups
    )

    Nc = len(course_to_id)
    Ng = len(group_to_id)

    allow_fast_track = extra_data.get("allow_fast_track", True)
    W, W_theory, W_lab, _ = extract_course_attributes(courses, course_to_id)
    O = build_availability_matrix(
        courses,
        course_to_id,
        sem_to_id,
        terms_per_year=terms_per_year,
        cohort=cohort,
        allow_fast_track=allow_fast_track
    )
    dropped_due_to_no_offering: Dict[str, List[str]] = {
        str(k): list(v)
        for k, v in (extra_data.get("dropped_due_to_no_offering") or {}).items()
        if v
    }
    for g_item in groups:
        gid = getattr(g_item, "id", None) or (
            g_item.get("id") or g_item.get("ma_nhom") or g_item.get("group_id")
            if isinstance(g_item, dict) else None
        )
        dropped_list = (
            getattr(g_item, "dropped_due_to_no_offering", None)
            if not isinstance(g_item, dict)
            else g_item.get("dropped_due_to_no_offering")
        )
        if gid and dropped_list and gid not in dropped_due_to_no_offering:
            dropped_due_to_no_offering[gid] = list(dropped_list)

    curriculum_warnings: List[str] = []
    M_must, E_opt, REQ = build_curriculum_matrices(
        groups,
        courses,
        course_to_id,
        group_to_id,
        dropped_due_to_no_offering=dropped_due_to_no_offering,
        warnings=curriculum_warnings,
    )

    cohort = extra_data.get("cohort", getattr(config, "cohort", 2025))
    raw_completed = extra_data.get("completed_courses") or getattr(config, "completed_courses", [])
    if isinstance(raw_completed, dict):
        completed_list = list(raw_completed.keys())
    else:
        completed_list = list(raw_completed or [])

    # Học phần tương đương: quy đổi môn đã đỗ ngoài danh mục -> môn tương đương trong danh mục
    transferred, transfer_notes = apply_equivalent_credit_transfer(
        equivalent_groups, completed_list, course_to_id, M_must
    )

    full_completed_list = completed_list + transferred
    if isinstance(raw_completed, dict):
        full_completed_input = dict(raw_completed)
        for t_cid in transferred:
            full_completed_input[t_cid] = raw_completed.get(t_cid, 1)
    else:
        full_completed_input = full_completed_list

    P, completed_term_map, current_term = parse_completed_courses(
        completed_input=full_completed_input,
        course_to_id=course_to_id,
        courses_list=courses,
        cohort=cohort,
        terms_per_year=terms_per_year
    )

    raw_failed = extra_data.get("failed_courses") or getattr(config, "failed_courses", {})
    F, failed_term_map, failed_current_term = parse_completed_courses(
        completed_input=raw_failed,
        course_to_id=course_to_id,
        courses_list=courses,
        cohort=cohort,
        terms_per_year=terms_per_year
    )
    for cid_idx in range(Nc):
        if P[cid_idx] == 1 and F[cid_idx] == 1:
            F[cid_idx] = 0
            failed_term_map.pop(cid_idx, None)

    if extra_data.get("current_term") is not None:
        current_term = extra_data["current_term"]
    else:
        current_term = max(current_term, failed_current_term)

    # Đảm bảo các môn đã hoàn thành trong quá khứ luôn có bit khả dụng tại học kỳ đã học
    for cid_idx, t_idx in completed_term_map.items():
        if 0 <= t_idx < Ns:
            O[cid_idx, t_idx] = 1

    _, delta_REQ = build_student_status_and_delta(full_completed_list, course_to_id, W, M_must, E_opt, REQ)
    equivalent_index_groups, equivalent_warnings = build_equivalent_index_groups(
        equivalent_groups, course_to_id, group_to_id, P, M_must, E_opt
    )

    # Môn sinh viên tự ghim: {mã_môn: kỳ (từ 1)}
    pinned_courses = dict(getattr(config, "pinned_courses", {}) or {})
    excluded_courses = list(getattr(config, "excluded_courses", []) or [])
    raw_term_excluded = extra_data.get("term_excluded_courses") or getattr(config, "term_excluded_courses", {}) or {}
    term_excluded_courses: Dict[str, List[int]] = {}
    if isinstance(raw_term_excluded, dict):
        for cid, terms in raw_term_excluded.items():
            if isinstance(terms, (list, tuple, set)):
                term_excluded_courses[cid] = [int(t) for t in terms]
            elif isinstance(terms, (int, str)):
                term_excluded_courses[cid] = [int(terms)]
    elif isinstance(raw_term_excluded, (list, tuple)):
        for item in raw_term_excluded:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                cid, t_val = item[0], item[1]
                term_excluded_courses.setdefault(str(cid), []).append(int(t_val))

    included_courses = list(getattr(config, "included_courses", []) or [])

    dag_edges, G, d = parse_prerequisites_dag(courses, course_to_id)
    exclusive_groups = extract_mutually_exclusive_groups(groups, courses, course_to_id)
    graduation_milestones = build_graduation_milestones(groups, course_to_id)

    debt_schedule, debt_info_list = detect_past_debt_courses(
        courses=courses,
        completed_courses=completed,
        course_to_id=course_to_id,
        current_term=current_term,
        terms_per_year=terms_per_year,
        cohort=cohort
    )

    C_min = getattr(config, "min_credits_per_term", 10)
    C_max = getattr(config, "max_credits_per_term", 20)

    bundle = {
        "groups": groups,
        "courses": courses,
        "config": config,
        "cohort": cohort,
        "current_term": current_term,
        "completed_term_map": completed_term_map,
        "failed_term_map": failed_term_map,
        "debt_schedule": debt_schedule,
        "debt_info_list": debt_info_list,
        "C_min": C_min,
        "C_max": C_max,
        "Nc": Nc,
        "Ns": Ns,
        "Ng": Ng,
        "course_to_id": course_to_id,
        "id_to_course": id_to_course,
        "sem_to_id": sem_to_id,
        "id_to_sem": id_to_sem,
        "group_to_id": group_to_id,
        "id_to_group": id_to_group,
        "W": W,
        "W_theory": W_theory,
        "W_lab": W_lab,
        "O": O,
        "M_must": M_must,
        "E_opt": E_opt,
        "REQ": REQ,
        "delta_REQ": delta_REQ,
        "P": P,
        "F": F,
        "dag_edges": dag_edges,
        "G": G,
        "d": d,
        "exclusive_groups": exclusive_groups,
        "milestones": graduation_milestones,
        "terms_per_year": terms_per_year,
        "equivalent_groups": equivalent_groups,
        "equivalent_index_groups": equivalent_index_groups,
        "equivalent_notes": transfer_notes + equivalent_warnings,
        "pinned_courses": pinned_courses,
        "excluded_courses": excluded_courses,
        "term_excluded_courses": term_excluded_courses,
        "included_courses": included_courses,
        "dropped_due_to_no_offering": dropped_due_to_no_offering,
        "warnings": curriculum_warnings,
    }
    extra_warnings = list(extra_data.get("warnings") or [])
    bundle.update(extra_data)
    bundle["warnings"] = curriculum_warnings + [w for w in extra_warnings if w not in curriculum_warnings]
    return bundle
