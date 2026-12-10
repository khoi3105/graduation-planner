#!/usr/bin/env python3
"""
TẦNG PHÂN TÍCH XUNG ĐỘT TOÀN DIỆN (CONFLICT ANALYSIS LAYER)
File: ComputationalThinking_Group3/constraints_engine/conflict_analyzer.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3
Thành viên phụ trách: Ngọc (Module 4 - Nhiệm vụ 2 & 3)

Thống nhất quy trình chẩn đoán xung đột thành 2 giai đoạn:

  GIAI ĐOẠN 1 - FAST PRE-CHECK (trước khi gọi CP-SAT, độ phức tạp ~ O(Nc * Ns + |E|)):
    Kiểm tra nhanh các điều kiện CẦN (necessary conditions). Nếu vi phạm thì bài toán chắc chắn
    vô nghiệm và báo lỗi nghiệp vụ ngay, không tốn thời gian chạy CP-SAT:
      * Check 0 (Môn ghim)     : môn ghim không tồn tại / kỳ ngoài [1, Ns] / trường đóng lớp / đã đỗ.
      * Check 1 (Dung lượng)   : Tổng tín chỉ cần học > sum_t C_max(t)  (= Ns * C_max).
      * Check 2 (Quá tải kỳ t) : Tổng TC các môn BẮT BUỘC chỉ mở duy nhất ở kỳ t > C_max.
      * Check 3 (Đường găng)   : Chuỗi tiên quyết (DAG) của các môn buộc phải học dài hơn Ns kỳ.

  GIAI ĐOẠN 2 - POST-SOLVE FALLBACK RELAXATION (khi CP-SAT trả về INFEASIBLE):
      * Tầng P: kiểm tra riêng các môn sinh viên ghim (bỏ ghim -> có nghiệm không? môn nào gây lỗi?).
      * Tầng 0..9: gọi cơ chế Fallback Relaxation 9 tầng sẵn có (solver.diagnose_and_relax).

Lưu ý: Pre-check tôn trọng bitmask ràng buộc - mỗi check chỉ chạy khi các bit nó dựa vào đang bật,
để không báo sai khi chính hàm fallback tắt bớt ràng buộc.
"""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple, Union

import networkx as nx
import numpy as np

from .flags import ConstraintBit, parse_mask
from .solver import (
    DiagnosticReport,
    RelaxationStep,
    RootCauseType,
    _is_rescue,
    diagnose_and_relax,
    solve_academic_plan,
)

PHASE_PRE_CHECK = "GIAI ĐOẠN 1 - FAST PRE-CHECK (chưa gọi CP-SAT)"
PHASE_POST_SOLVE = "GIAI ĐOẠN 2 - POST-SOLVE FALLBACK RELAXATION"
PHASE_BOTH = "GIAI ĐOẠN 1 (PRE-CHECK) + GIAI ĐOẠN 2 (FALLBACK RELAXATION)"


# =============================================================================
# 0. TIỆN ÍCH DÙNG CHUNG
# =============================================================================
def _course_label(data: Dict[str, Any], i: int) -> str:
    """Nhãn hiển thị '[mã] tên' của môn có chỉ số i."""
    cid = data["id_to_course"][i]
    name = next((getattr(c, "name", cid) for c in data["courses"] if c.id == cid), cid)
    return f"[{cid}] {name}"


def _caps_per_term(data: Dict[str, Any]) -> List[int]:
    """Trần tín chỉ C_max(t) của từng học kỳ (hỗ trợ term_credit_limits nếu có)."""
    cfg = data.get("config")
    c_max = int(data.get("C_max", getattr(cfg, "max_credits_per_term", 20)))
    limits = data.get("term_credit_limits") or {}
    return [int(limits[t][1]) if t in limits else c_max for t in range(data["Ns"])]


def _completed_ids(data: Dict[str, Any]) -> List[str]:
    """Danh sách mã môn đã đỗ (đã gồm môn được quy đổi từ học phần tương đương)."""
    return [data["id_to_course"][i] for i in range(data["Nc"]) if data["P"][i] == 1]


def _is_offered(course: Any, term_1based: int, terms_per_year: int = 3) -> bool:
    """
    Trường có mở môn ở học kỳ thứ `term_1based` hay không (đồng nhất với
    preprocessor.build_availability_matrix: kỳ loại (t % tpy) + 1 phải thuộc course.terms;
    môn không có dữ liệu mở lớp được coi là mở mọi kỳ).
    """
    allowed = getattr(course, "terms", None)
    if not allowed and hasattr(course, "terms_offered"):
        allowed = [min(p[0], p[1]) for p in course.terms_offered]
    if not allowed:
        return True
    return (((term_1based - 1) % terms_per_year) + 1) in allowed


# =============================================================================
# 1. TIỀN KIỂM TRA MÔN GHIM (NHIỆM VỤ 2)
# =============================================================================
def validate_pinned_courses(
    pinned_courses: Dict[str, int],
    courses: List[Any],
    completed_courses: Optional[List[str]] = None,
    num_terms: Optional[int] = None,
    terms_per_year: int = 3,
    availability: Optional[np.ndarray] = None,
    course_to_id: Optional[Dict[str, int]] = None,
) -> Tuple[bool, List[str]]:
    """
    Tiền kiểm tra tính hợp lệ của các môn sinh viên ghim TRƯỚC khi giải.

    Với mỗi cặp (mã_môn, kỳ) kiểm tra:
      1. Môn có tồn tại trong danh mục học phần không.
      2. Kỳ ghim là số nguyên trong khoảng [1, N_s] (nếu biết num_terms).
      3. Môn chưa được sinh viên hoàn thành (môn đã đỗ không thể học lại).
      4. Trường có mở lớp ở kỳ ghim không (O_{i,t} == 1).

    Args:
        pinned_courses: {mã_môn: kỳ (đánh số từ 1)}.
        courses: danh mục môn học (List[Course]).
        completed_courses: các môn đã đỗ.
        num_terms: số học kỳ N_s của bài toán (None = không kiểm tra cận trên).
        terms_per_year: số kỳ mỗi năm (dùng khi không truyền ma trận availability).
        availability: ma trận O (nếu có thì dùng thay cho tự tính lịch mở).
        course_to_id: ánh xạ mã môn sang chỉ số dùng để tra ma trận availability.

    Returns:
        (hợp_lệ, danh_sách_lỗi): hợp_lệ = True khi không có lỗi nào.
    """
    errors: List[str] = []
    course_map = {c.id: c for c in courses}
    completed = set(completed_courses or [])

    for cid, term in (pinned_courses or {}).items():
        course = course_map.get(cid)
        if course is None:
            errors.append(f"Môn ghim '{cid}' không tồn tại trong danh mục học phần.")
            continue

        label = f"[{cid}] {getattr(course, 'name', cid)}"
        if isinstance(term, bool) or not isinstance(term, (int, np.integer)):
            errors.append(f"Môn {label}: kỳ ghim phải là số nguyên (nhận được {term!r}).")
            continue
        term = int(term)

        upper = num_terms if num_terms is not None else term
        if not (1 <= term <= upper):
            errors.append(f"Môn {label}: kỳ ghim {term} nằm ngoài khoảng [1, {num_terms}].")
            continue

        if cid in completed:
            errors.append(f"Môn {label} đã hoàn thành trong quá khứ nên không thể ghim vào Kỳ {term}.")
            continue

        if availability is not None and course_to_id is not None and cid in course_to_id:
            offered = bool(availability[course_to_id[cid], term - 1])
        else:
            offered = _is_offered(course, term, terms_per_year)
        if not offered:
            errors.append(
                f"Môn {label}: trường KHÔNG mở lớp ở Kỳ {term} "
                f"(lịch mở môn theo chu kỳ chỉ có ở một số kỳ nhất định)."
            )

    return (len(errors) == 0), errors


def _validate_pins_vs_equivalence(data: Dict[str, Any]) -> List[str]:
    """Phát hiện ghim mâu thuẫn với nhóm tương đương (ghim 2 môn cùng nhóm, hoặc nhóm đã có môn đỗ)."""
    errors: List[str] = []
    pins = data.get("pinned_courses") or {}
    c2i = data["course_to_id"]
    passed = data["P"]

    for eq in data.get("equivalent_index_groups", []) or []:
        members = eq["members"]
        pinned_in_group = [data["id_to_course"][i] for i in members if data["id_to_course"][i] in pins]
        if len(pinned_in_group) > 1:
            errors.append(
                f"Nhóm tương đương {eq['equivalent_id']}: ghim đồng thời {pinned_in_group} "
                f"nhưng chỉ được học tối đa 1 môn trong nhóm."
            )
        for cid in pinned_in_group:
            for j in members:
                if j != c2i[cid] and passed[j] == 1:
                    errors.append(
                        f"Môn ghim [{cid}] thuộc nhóm tương đương {eq['equivalent_id']} "
                        f"nhưng môn tương đương [{data['id_to_course'][j]}] đã hoàn thành."
                    )
    return errors


# =============================================================================
# 2. GIAI ĐOẠN 1: FAST PRE-CHECK
# =============================================================================
def _required_credits(data: Dict[str, Any]) -> Tuple[int, List[Tuple[str, int]]]:
    """
    Cận dưới tổng tín chỉ còn phải học để thỏa nhóm CTĐT:
      need_g = sum_{i bắt buộc, chưa đỗ} W_i  +  max(0, REQ_g - tín chỉ tự chọn đã đỗ của nhóm g)
    Mỗi môn chỉ thuộc một nhóm (và học phần tương đương chỉ được tính vào 1 nhóm) nên cộng các nhóm là hợp lệ.
    Trừ phần 'slack' do môn đã đỗ có thể được quy đổi sang nhóm khác bởi học phần tương đương,
    để cận dưới luôn là điều kiện cần.
    """
    credit_values = data["W"]
    passed = data["P"]
    required_courses = data["M_must"]
    elective_courses = data["E_opt"]
    requirements = data["REQ"]
    num_courses, num_groups = data["Nc"], data["Ng"]
    id_to_group = data["id_to_group"]

    total = 0
    detail: List[Tuple[str, int]] = []
    for g in range(num_groups):
        must_need = sum(int(credit_values[i]) for i in range(num_courses) if required_courses[g, i] == 1 and passed[i] == 0)
        opt_idx = [i for i in range(num_courses) if elective_courses[g, i] == 1]
        opt_need = 0
        if opt_idx and requirements[g] > 0:
            earned = sum(int(credit_values[i]) for i in opt_idx if passed[i] == 1)
            opt_need = max(0, int(requirements[g]) - earned)
        need = must_need + opt_need
        total += need
        detail.append((id_to_group[g], need))

    slack = 0
    for eq in data.get("equivalent_index_groups", []) or []:
        g_t = eq["target_g"]
        for i in eq["members"]:
            if passed[i] == 1 and required_courses[g_t, i] == 0 and elective_courses[g_t, i] == 0 and elective_courses[:, i].any():
                slack += int(credit_values[i])
    return max(0, total - slack), detail


def _finding(root: RootCauseType, title: str, culprits: List[str], recs: List[str],
             user_message: str = "", user_fix: str = "") -> Dict[str, Any]:
    return {"root": root, "title": title, "culprits": culprits, "recs": recs,
            "user_message": user_message, "user_fix": user_fix}


def _course_name(data: Dict[str, Any], cid: str) -> str:
    """Tên môn để hiện cho người dùng (họ không biết mã môn); không tìm thấy thì dùng mã."""
    course = next((c for c in data["courses"] if c.id == cid), None)
    name = getattr(course, "name", "") if course is not None else ""
    return f'"{name}"' if name else cid


def _short_pin_errors(data: Dict[str, Any]) -> List[str]:
    """Bản rút gọn (cho người dùng) của các lỗi môn ghim: 'môn "<tên>" <vấn đề>'."""
    pins = data.get("pinned_courses") or {}
    c2i = data["course_to_id"]
    completed = set(_completed_ids(data))
    num_terms = data["Ns"]
    out: List[str] = []
    for cid, term in pins.items():
        if cid not in c2i:
            out.append(f"môn {cid} không có trong chương trình")
        elif isinstance(term, bool) or not isinstance(term, (int, np.integer)) or not 1 <= int(term) <= num_terms:
            out.append(f"môn {_course_name(data, cid)}: kỳ {term} không hợp lệ")
        elif cid in completed:
            out.append(f"môn {_course_name(data, cid)} đã học rồi")
        elif not data["O"][c2i[cid], int(term) - 1]:
            out.append(f"môn {_course_name(data, cid)} không mở lớp ở Kỳ {term}")
    if not out:
        out.append("các môn ghim trùng nhóm môn tương đương")
    return out


def _check_pins(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Check 0: tính hợp lệ của môn ghim."""
    pins = data.get("pinned_courses") or {}
    if not pins:
        return None
    ok, errors = validate_pinned_courses(
        pins, data["courses"], _completed_ids(data), num_terms=data["Ns"],
        terms_per_year=data.get("terms_per_year", 3),
        availability=data["O"], course_to_id=data["course_to_id"],
    )
    errors = errors + _validate_pins_vs_equivalence(data)
    if not errors:
        return None
    return _finding(
        RootCauseType.PINNED_COURSE_CONFLICT,
        "MÔN SINH VIÊN GHIM KHÔNG HỢP LỆ",
        errors,
        ["Sửa hoặc bỏ các môn ghim nêu trên (mã môn, kỳ ghim nằm trong lịch mở lớp của trường)."],
        user_message="Môn ghim không hợp lệ: " + "; ".join(_short_pin_errors(data)) + ".",
        user_fix="Hãy đổi kỳ hoặc bỏ ghim môn đó.",
    )


def _excluded_required_courses(data: Dict[str, Any]) -> List[str]:
    """
    Môn BẮT BUỘC (chưa đỗ) mà sinh viên loại trừ: xóa hẳn, hoặc cấm hết mọi kỳ còn mở lớp.
    Môn ghim / chọn (include) được ưu tiên hơn loại trừ nên không tính.
    """
    pins: set[str] = set(data.get("pinned_courses") or {})
    included: set[str] = set(data.get("included_courses") or [])
    excluded: set[str] = set(data.get("excluded_courses") or []) - pins - included
    term_excluded: Dict[str, Any] = data.get("term_excluded_courses") or {}
    passed = data["P"]
    required_courses = data["M_must"]
    offerings = data["O"]
    course_to_id = data["course_to_id"]
    num_terms = data["Ns"]
    current = min(int(data.get("current_term", 0) or 0), num_terms)

    blocked: List[str] = []
    for cid in sorted(excluded | (set(term_excluded) - pins)):
        i = course_to_id.get(cid)
        if i is None or passed[i] == 1 or not required_courses[:, i].any():
            continue
        if cid in excluded:
            blocked.append(cid)
            continue
        banned = {int(t) for t in term_excluded.get(cid, [])}
        if not any(offerings[i, t] == 1 and (t + 1) not in banned for t in range(current, num_terms)):
            blocked.append(cid)
    return blocked


def _check_excluded_required(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Check 0b: sinh viên loại trừ môn bắt buộc -> không bao giờ tốt nghiệp được."""
    blocked = _excluded_required_courses(data)
    if not blocked:
        return None
    names = ", ".join(_course_name(data, cid) for cid in blocked)
    return _finding(
        RootCauseType.EXCLUDED_REQUIRED,
        "SINH VIÊN LOẠI TRỪ MÔN BẮT BUỘC",
        [f"Môn bắt buộc {_course_label(data, data['course_to_id'][cid])} bị loại trừ (hoặc bị cấm ở mọi kỳ còn mở lớp)."
         for cid in blocked],
        ["Bỏ loại trừ các môn bắt buộc nêu trên."],
        user_message=f"Không thể bỏ môn {names} vì đây là môn bắt buộc.",
        user_fix="Hãy bỏ loại trừ môn này.",
    )


def _check_capacity(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Check 1: Tổng tín chỉ cần học > sum_t C_max(t) (dung lượng số học)."""
    need, detail = _required_credits(data)
    num_terms = data["Ns"]
    # Kỳ đã qua (t < current_term) không xếp thêm môn mới được nên không tính vào dung lượng.
    current = min(int(data.get("current_term", 0) or 0), num_terms)
    caps = _caps_per_term(data)[current:]
    capacity = sum(caps)
    if need <= capacity:
        return None

    future = len(caps)
    c_max = max(caps) if caps else int(data.get("C_max", 0))
    min_cap = math.ceil(need / future) if future else need
    min_terms = current + math.ceil(need / c_max) if c_max else num_terms
    big_groups = ", ".join(f"{gid}: {n} TC" for gid, n in detail if n > 0)
    return _finding(
        RootCauseType.CAPACITY_OVERFLOW,
        "DUNG LƯỢNG TÍN CHỈ KHÔNG ĐỦ (Ns x Cmax < TỔNG TÍN CHỈ CẦN HỌC)",
        [
            f"Dung lượng tối đa: {future} kỳ x {c_max} TC/kỳ = {capacity} TC.",
            f"Tổng tín chỉ còn phải học theo CTĐT: tối thiểu {need} TC ({big_groups}).",
            f"Độ hụt: {need - capacity} TC.",
        ],
        [
            f"Nâng trần tín chỉ lên tối thiểu {min_cap} TC/kỳ (giữ nguyên {num_terms} kỳ).",
            f"Hoặc kéo dài lộ trình lên tối thiểu {min_terms} kỳ (giữ trần {c_max} TC/kỳ).",
        ],
        user_message=f"Còn {need} TC phải học nhưng {future} kỳ x {c_max} TC chỉ chứa được {capacity} TC.",
        user_fix=f"Hãy nâng trần lên {min_cap} TC/kỳ hoặc tăng lên {min_terms} kỳ.",
    )


def _check_forced_term_overload(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Check 2: Các môn BẮT BUỘC chỉ mở duy nhất ở kỳ t có tổng tín chỉ vượt trần C_max."""
    credit_values = data["W"]
    passed = data["P"]
    required_courses = data["M_must"]
    offerings = data["O"]
    num_courses, num_terms = data["Nc"], data["Ns"]
    caps = _caps_per_term(data)

    forced: Dict[int, List[int]] = {}
    never_open: List[str] = []
    for i in range(num_courses):
        if passed[i] == 1 or not required_courses[:, i].any():
            continue
        open_terms = [t for t in range(num_terms) if offerings[i, t] == 1]
        if not open_terms:
            never_open.append(_course_label(data, i))
        elif len(open_terms) == 1:
            forced.setdefault(open_terms[0], []).append(i)

    culprits: List[str] = []
    recs: List[str] = []
    for c in never_open:
        culprits.append(f"Môn bắt buộc {c} không mở lớp ở bất kỳ kỳ nào trong {num_terms} kỳ xét.")
    for t, idxs in sorted(forced.items()):
        load = sum(int(credit_values[i]) for i in idxs)
        if load > caps[t]:
            names = ", ".join(_course_label(data, i) for i in idxs)
            culprits.append(
                f"Kỳ {t + 1}: các môn bắt buộc chỉ mở duy nhất ở kỳ này ({names}) "
                f"tổng {load} TC > trần {caps[t]} TC/kỳ."
            )
            recs.append(f"Nâng trần Kỳ {t + 1} lên tối thiểu {load} TC hoặc xin Khoa mở thêm lớp ở kỳ khác cho các môn trên.")
    if not culprits:
        return None
    if never_open:
        recs.append("Kiến nghị Khoa bổ sung lịch mở lớp cho các môn bắt buộc không có kỳ mở.")
    if never_open:
        user_message = f"Có {len(never_open)} môn bắt buộc không mở lớp ở kỳ nào."
        user_fix = "Cần xin Khoa mở lớp cho các môn này."
    else:
        user_message = "Có kỳ bị quá tải vì nhiều môn bắt buộc chỉ mở đúng kỳ đó."
        user_fix = "Hãy nâng trần tín chỉ hoặc xin mở thêm lớp ở kỳ khác."
    return _finding(
        RootCauseType.OFFERING_CONFLICT,
        "QUÁ TẢI MÔN BẮT BUỘC CHỈ MỞ DUY NHẤT Ở MỘT KỲ (BẾ TẮC LỊCH TRƯỜNG)",
        culprits, recs, user_message=user_message, user_fix=user_fix,
    )


def _forced_courses(data: Dict[str, Any]) -> set:
    """
    Tập môn BUỘC phải học = môn bắt buộc (chưa đỗ) + môn sinh viên ghim,
    đóng kín theo các môn học trước (tiên quyết) chưa đỗ.
    """
    passed = data["P"]
    required_courses = data["M_must"]
    prerequisite_graph = data["G"]
    failed = data.get("F")
    c2i = data["course_to_id"]

    forced = {i for i in range(data["Nc"]) if passed[i] == 0 and required_courses[:, i].any()}
    for cid in (data.get("pinned_courses") or {}):
        i = c2i.get(cid)
        if i is not None and passed[i] == 0:
            forced.add(i)

    stack = list(forced)
    while stack:
        v = stack.pop()
        for u in prerequisite_graph.predecessors(v):
            if passed[u] == 0 and not (failed is not None and failed[u] == 1) and u not in forced:
                forced.add(u)
                stack.append(u)
    return forced


def _forced_critical_path(data: Dict[str, Any]) -> List[int]:
    """Chuỗi tiên quyết dài nhất (theo số môn) trong tập môn BUỘC phải học."""
    forced = _forced_courses(data)
    if not forced:
        return []
    sub = data["G"].subgraph(forced)
    failed = data.get("F")
    if failed is not None and np.any(failed):
        sub = sub.copy()
        sub.remove_edges_from([(u, v) for u, v in list(sub.edges()) if failed[u] == 1])
    return nx.dag_longest_path(sub)


def _earliest_terms(data: Dict[str, Any]) -> Dict[int, Tuple[Optional[int], Optional[int]]]:
    """
    Kỳ sớm nhất (0-based) có thể học mỗi môn buộc học, xét CẢ thứ tự môn học trước LẪN lịch mở lớp
    (chưa xét trần tín chỉ, nên đây là cận dưới). Trả về {môn: (kỳ sớm nhất | None, môn học trước gây chờ | None)}.
    None = không mở lớp trong toàn bộ khung kỳ của `data`.
    """
    prerequisite_graph = data["G"]
    passed = data["P"]
    offerings = data["O"]
    num_terms = data["Ns"]
    failed = data.get("F")
    current = min(int(data.get("current_term", 0) or 0), num_terms)
    forced = _forced_courses(data)
    result: Dict[int, Tuple[Optional[int], Optional[int]]] = {}
    for i in nx.topological_sort(prerequisite_graph.subgraph(forced)):
        start, gate, blocked = current, None, False
        for u in prerequisite_graph.predecessors(i):
            if passed[u] == 1 or (failed is not None and failed[u] == 1):
                continue
            t_u = result.get(u, (None, None))[0]
            if t_u is None:
                blocked = True
                break
            if t_u + 1 > start:
                start, gate = t_u + 1, u
        first_open = None if blocked else next((t for t in range(start, num_terms) if offerings[i, t] == 1), None)
        result[i] = (first_open, gate)
    return result


def _describe_option(params: Dict[str, int], base: Dict[str, int]) -> str:
    """'học 11 kỳ', 'giữ 8 kỳ, tối đa 20 TC/kỳ', 'học 12 kỳ, bỏ sàn tín chỉ'..."""
    parts = [f"học {params['terms']} kỳ" if params["terms"] != base["terms"] else f"giữ {base['terms']} kỳ"]
    if params["max_credits"] != base["max_credits"]:
        parts.append(f"tối đa {params['max_credits']} TC/kỳ")
    if params["min_credits"] != base["min_credits"]:
        parts.append("bỏ sàn tín chỉ" if params["min_credits"] <= 0 else f"sàn {params['min_credits']} TC/kỳ")
    return ", ".join(parts)


def explain_why_no_plan(
    data: Dict[str, Any], num_terms: int, max_credits: int, min_credits: int, fix_params: Optional[Dict[str, int]] = None,
) -> List[str]:
    """
    Tối đa 2 lý do ngắn, cụ thể (có số liệu và TÊN môn) vì sao không xếp được lộ trình như yêu cầu.

    `data` nên được dựng với khung kỳ dài hơn `num_terms` (để biết môn chậm nhất rơi vào kỳ nào);
    `num_terms`, `max_credits`, `min_credits` là thiết lập gốc của người dùng.
    """
    reasons: List[str] = []
    current = min(int(data.get("current_term", 0) or 0), int(data["Ns"]))
    names = lambda i: _course_name(data, data["id_to_course"][i])  # noqa: E731

    # 1. Sức chứa: số tín chỉ còn lại không vừa (số kỳ còn lại x trần).
    need, _ = _required_credits(data)
    future = max(num_terms - current, 0)
    capacity = future * max_credits
    if need > capacity:
        reasons.append(f"Còn {need} TC phải học, nhưng {future} kỳ còn lại x {max_credits} TC chỉ chứa được {capacity} TC.")

    # 2. Thời gian: môn buộc học có kỳ sớm nhất (theo môn học trước + lịch mở lớp) vượt số kỳ cho phép.
    earliest = _earliest_terms(data)
    failed = data.get("F")
    never = [i for i, (t, _) in earliest.items() if t is None and all(
        data["P"][u] == 1 or (failed is not None and failed[u] == 1) or earliest.get(u, (0, None))[0] is not None
        for u in data["G"].predecessors(i))]
    late: Dict[int, int] = {}
    for course_index, (term, _) in earliest.items():
        if term is not None and term + 1 > num_terms:
            late[course_index] = term
    if late:
        i = max(late, key=late.__getitem__)
        gate = earliest[i][1]
        why = f" vì phải học sau môn {names(gate)}" if gate is not None else " (trường chưa mở lớp sớm hơn)"
        reasons.append(f"Môn {names(i)} sớm nhất chỉ học được ở Kỳ {late[i] + 1}{why}, nên không xong trong {num_terms} kỳ.")
    elif never:
        reasons.append(f"Môn {names(never[0])} không mở lớp trong thời gian tới.")

    # 3. Sàn tín chỉ: lộ trình chỉ xếp được khi bỏ sàn.
    if min_credits > 0 and min_credits >= max_credits - 2:
        # Sàn sát trần: mỗi kỳ phải học gần đúng một con số, rất khó ghép các môn 2-4 TC cho vừa.
        exact = f"đúng {max_credits} TC" if min_credits == max_credits else f"{min_credits}-{max_credits} TC"
        reasons.append(f"Sàn và trần tín chỉ quá sát nhau: kỳ nào cũng phải học {exact}, khó ghép vừa các môn.")
    elif min_credits > 0 and (fix_params or {}).get("min_credits", min_credits) < min_credits:
        reasons.append(f"Sàn {min_credits} TC/kỳ bắt kỳ nào cũng phải học đủ {min_credits} TC, không chia vừa các môn còn lại.")

    return reasons[:2]


def _min_terms_for_critical_path(data: Dict[str, Any]) -> int:
    """Số kỳ tối thiểu (tính cả các kỳ đã qua) để học hết chuỗi tiên quyết dài nhất."""
    path = _forced_critical_path(data)
    return min(int(data.get("current_term", 0) or 0), data["Ns"]) + len(path)


def _check_critical_path(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Check 3: Chuỗi tiên quyết dài nhất (tính theo số môn) của các môn BUỘC phải học không vừa số kỳ còn lại.
    Mỗi cạnh tiên quyết u -> v đòi hỏi u học ở kỳ nghiêm ngặt trước v nên chuỗi k môn cần >= k kỳ,
    và chỉ các kỳ từ current_term trở đi mới xếp được môn mới.
    """
    num_terms = data["Ns"]
    current = min(int(data.get("current_term", 0) or 0), num_terms)
    path = _forced_critical_path(data)
    if current + len(path) <= num_terms:
        return None

    need_terms = current + len(path)
    chain = " -> ".join(_course_label(data, i) for i in path)
    return _finding(
        RootCauseType.HORIZON_TOO_SHORT,
        "ĐƯỜNG GĂNG TIÊN QUYẾT DÀI HƠN SỐ HỌC KỲ (CHUỖI DAG > Ns)",
        [
            f"Chuỗi tiên quyết dài {len(path)} môn (cần >= {need_terms} kỳ) nhưng chỉ có {num_terms} kỳ.",
            f"Chuỗi: {chain}",
        ],
        [f"Kéo dài lộ trình lên tối thiểu {need_terms} kỳ.", "Xin học vượt / học hè để rút ngắn chuỗi tiên quyết."],
        user_message=f"Chuỗi môn tiên quyết cần ít nhất {need_terms} kỳ, chỉ có {num_terms} kỳ.",
        user_fix=f"Hãy tăng lên {need_terms} kỳ.",
    )


def fast_pre_check(
    data_bundle: Dict[str, Any],
    config: Optional[Any] = None,
    constraint_mask: Union[int, str, ConstraintBit] = ConstraintBit.ALL_STRICT,
) -> Optional[DiagnosticReport]:
    """
    GIAI ĐOẠN 1: Kiểm tra nhanh các lỗi nghiệp vụ hiển nhiên TRƯỚC khi gọi CP-SAT.

    Args:
        data_bundle: siêu đồ thị H do preprocessor.prepare_academic_data tạo ra.
        config: SolverConfig (mặc định lấy data_bundle["config"]).
        constraint_mask: bitmask đang áp dụng; mỗi check chỉ chạy khi các bit nó dựa vào được bật.

    Returns:
        None nếu vượt qua mọi check (cần gọi CP-SAT); ngược lại DiagnosticReport (phase 1,
        solver_skipped=True, không có fallback_output) mô tả toàn bộ xung đột phát hiện được.
        Nếu có lỗi về môn ghim (không thể mô hình hóa) thì chỉ báo lỗi ghim.
    """
    data = dict(data_bundle)
    if config is not None:
        data["config"] = config
    mask = parse_mask(constraint_mask)

    findings: List[Dict[str, Any]] = []

    # Check 0: môn ghim không hợp lệ -> lỗi nghiêm trọng, báo riêng
    pin_finding = _check_pins(data) or _check_excluded_required(data)
    if pin_finding:
        findings = [pin_finding]
    else:
        has = lambda *bits: all(mask & int(bit) for bit in bits)  # noqa: E731
        constraint_bit = ConstraintBit
        if has(constraint_bit.CREDIT_LOAD_LIMITS, constraint_bit.CURRICULUM_REQUIREMENTS):
            f = _check_capacity(data)
            if f:
                findings.append(f)
        if has(constraint_bit.OFFERING_SCHEDULE, constraint_bit.CREDIT_LOAD_LIMITS, constraint_bit.CURRICULUM_REQUIREMENTS, constraint_bit.PASS_AND_UNIQUENESS):
            f = _check_forced_term_overload(data)
            if f:
                findings.append(f)
        if has(constraint_bit.PREREQUISITE_DAG, constraint_bit.CURRICULUM_REQUIREMENTS, constraint_bit.PASS_AND_UNIQUENESS):
            f = _check_critical_path(data)
            if f:
                findings.append(f)

    if not findings:
        return None

    culprits = [line for f in findings for line in f["culprits"]]
    recs = [line for f in findings for line in f["recs"]]
    titles = [f["title"] for f in findings]
    history = [
        RelaxationStep(
            level=0,
            rule_name=f"Pre-check #{k + 1}: {f['title']}",
            description="Vi phạm điều kiện cần -> chắc chắn vô nghiệm",
            status="PRE_CHECK_FAILED",
            is_feasible=False,
        )
        for k, f in enumerate(findings)
    ]
    return DiagnosticReport(
        is_infeasible=True,
        root_cause_type=findings[0]["root"],
        root_cause_title=titles[0] if len(titles) == 1 else f"PHÁT HIỆN {len(titles)} XUNG ĐỘT NGHIỆP VỤ: " + " | ".join(titles),
        culprits=culprits,
        explanation=(
            "Bài toán bị loại ngay ở bước kiểm tra nhanh vì vi phạm điều kiện cần của CTĐT/lịch trường; "
            "bộ giải CP-SAT chưa được gọi nên không tốn thời gian giải."
        ),
        relaxed_condition="",
        relaxation_reason="",
        diagnostic_limitations=(
            "Pre-check chỉ kiểm tra các điều kiện CẦN: vượt qua pre-check chưa đảm bảo bài toán có nghiệm "
            "(khi đó CP-SAT và Fallback Relaxation sẽ chẩn đoán tiếp)."
        ),
        actionable_recommendations=recs,
        relaxation_history=history,
        fallback_output=None,
        relaxed_mask=None,
        phase=PHASE_PRE_CHECK,
        solver_skipped=True,
        user_message=findings[0]["user_message"],
        user_fix=findings[0]["user_fix"],
    )


# =============================================================================
# 3. GIẢI THÍCH MÔN GHIM XUNG ĐỘT (DÙNG CHO TẦNG P)
# =============================================================================
def _prereq_chain(data: Dict[str, Any], i: int, memo: Dict[int, List[int]]) -> List[int]:
    """Chuỗi tiên quyết CHƯA ĐỖ dài nhất kết thúc tại môn i (gồm cả i)."""
    if i in memo:
        return memo[i]
    best: List[int] = []
    for u in data["G"].predecessors(i):
        if data["P"][u] == 0:
            cand = _prereq_chain(data, u, memo)
            if len(cand) > len(best):
                best = cand
    memo[i] = best + [i]
    return memo[i]


def _explain_pin(data: Dict[str, Any], cid: str, term: int) -> str:
    """Giải thích bằng số liệu vì sao ghim môn `cid` vào kỳ `term` mâu thuẫn."""
    i = data["course_to_id"][cid]
    pins = data.get("pinned_courses") or {}
    credit_values, caps = data["W"], _caps_per_term(data)
    reasons: List[str] = []

    chain = _prereq_chain(data, i, {})
    if term < len(chain):
        names = " -> ".join(_course_label(data, k) for k in chain)
        reasons.append(
            f"chuỗi tiên quyết chưa hoàn thành dài {len(chain) - 1} môn nên sớm nhất chỉ học được ở "
            f"Kỳ {len(chain)} (chuỗi: {names})"
        )

    for u in data["G"].predecessors(i):
        u_id = data["id_to_course"][u]
        if data["P"][u] == 0 and u_id in pins and pins[u_id] >= term:
            reasons.append(f"môn tiên quyết [{u_id}] lại được ghim ở Kỳ {pins[u_id]} (không đứng trước Kỳ {term})")

    if 1 <= term <= len(caps):
        load = sum(int(credit_values[data["course_to_id"][c]]) for c, t in pins.items() if t == term and c in data["course_to_id"])
        if load > caps[term - 1]:
            reasons.append(f"tổng tín chỉ các môn ghim ở Kỳ {term} là {load} TC vượt trần {caps[term - 1]} TC/kỳ")

    if not reasons:
        reasons.append(
            "xung đột với tổ hợp ràng buộc khác (lịch mở môn của các môn tiên quyết, tải tín chỉ các kỳ lân cận, ...)"
        )
    return f"{_course_label(data, i)} ghim Kỳ {term}: " + "; ".join(reasons) + "."


def _short_pin_reason(data: Dict[str, Any], cid: str, term: int) -> str:
    """Lý do ngắn gọn (cho người dùng) vì sao không ghim được `cid` vào kỳ `term`."""
    i = data["course_to_id"][cid]
    pins = data.get("pinned_courses") or {}
    chain = _prereq_chain(data, i, {})
    if term < len(chain):
        return f"phải học trước {len(chain) - 1} môn khác, sớm nhất là Kỳ {len(chain)}"
    for u in data["G"].predecessors(i):
        u_id = data["id_to_course"][u]
        if data["P"][u] == 0 and u_id in pins and pins[u_id] >= term:
            return f"môn học trước {_course_name(data, u_id)} được ghim cùng kỳ hoặc muộn hơn"
    offerings = data["O"]
    for u in data["G"].predecessors(i):
        if data["P"][u] == 1:
            continue
        open_terms = [t + 1 for t in range(data["Ns"]) if offerings[u, t] == 1]
        if not open_terms or open_terms[0] >= term:
            u_id = data["id_to_course"][u]
            when = f"chỉ mở từ Kỳ {open_terms[0]}" if open_terms else "không mở lớp"
            return f"phải học trước môn {_course_name(data, u_id)}, mà môn này {when}"
    caps = _caps_per_term(data)
    if 1 <= term <= len(caps):
        load = sum(int(data["W"][data["course_to_id"][c]]) for c, t in pins.items()
                   if t == term and c in data["course_to_id"])
        if load > caps[term - 1]:
            return f"các môn ghim ở Kỳ {term} vượt trần {caps[term - 1]} TC"
    return "không xếp vừa cùng các môn khác ở kỳ này"


# =============================================================================
# 4. LỚP ĐIỀU PHỐI HAI GIAI ĐOẠN
# =============================================================================
class ConflictAnalysisLayer:
    """
    Tầng phân tích xung đột thống nhất hai giai đoạn (xem docstring module).

    Cách dùng cơ bản:
        layer = ConflictAnalysisLayer(num_workers=4, time_limit_per_trial=6.0)
        report = layer.pre_check(bundle, constraint_mask)   # Giai đoạn 1 (None = qua)
        ...
        report = layer.diagnose(groups, courses, config, num_terms, terms_per_year)  # Giai đoạn 2
    """

    def __init__(self, num_workers: int = 4, time_limit_per_trial: float = 6.0):
        self.num_workers = num_workers
        self.time_limit_per_trial = time_limit_per_trial

    # ---- Giai đoạn 1 -------------------------------------------------------
    @staticmethod
    def pre_check(
        data_bundle: Dict[str, Any],
        constraint_mask: Union[int, str, ConstraintBit] = ConstraintBit.ALL_STRICT,
    ) -> Optional[DiagnosticReport]:
        """Giai đoạn 1: gọi fast_pre_check (trả None nếu hợp lệ)."""
        return fast_pre_check(data_bundle, constraint_mask=constraint_mask)

    @staticmethod
    def pins_only_check(data_bundle: Dict[str, Any]) -> Optional[DiagnosticReport]:
        """Chỉ kiểm tra tính hợp lệ của môn ghim (dùng khi tắt pre-check đầy đủ)."""
        # Mask NONE -> chỉ Check 0 (môn ghim) được chạy trong fast_pre_check
        return fast_pre_check(data_bundle, constraint_mask=ConstraintBit.NONE)

    # ---- Giai đoạn 2 -------------------------------------------------------
    def diagnose(
        self,
        groups: Optional[List[Any]],
        courses: Optional[List[Any]],
        config: Optional[Any],
        num_terms: int = 12,
        terms_per_year: int = 3,
        **options,
    ) -> DiagnosticReport:
        """
        Giai đoạn 2: chẩn đoán sau khi CP-SAT trả INFEASIBLE.
          1. Tầng P: nếu có môn ghim, thử bỏ ghim để xác định ghim có phải nguyên nhân.
          2. Ngược lại (hoặc ghim không phải nguyên nhân): Fallback Relaxation 9 tầng.
        """
        pin_report = self._diagnose_pinned_courses(groups, courses, config, num_terms, terms_per_year, **options)
        if pin_report is not None:
            return pin_report

        report = diagnose_and_relax(
            groups=groups, courses=courses, config=config,
            num_terms=num_terms, terms_per_year=terms_per_year,
            num_workers=self.num_workers, time_limit_per_trial=self.time_limit_per_trial,
            **options,
        )
        report.phase = PHASE_POST_SOLVE
        self._explain_for_user(report, groups, courses, config, num_terms, terms_per_year, **options)
        return report

    # ---- Giải thích cho người dùng: vì sao + các lựa chọn --------------------
    _LOOKAHEAD_TERMS = 8   # khung kỳ dư ra để biết môn chậm nhất rơi vào kỳ nào
    _MAX_OPTIONS = 3

    def _explain_for_user(self, report, groups, courses, config, num_terms, terms_per_year, **options) -> None:
        """Điền report.user_reasons (vì sao) và report.user_options (các thiết lập đã kiểm chứng là xếp được)."""
        if config is None:
            return
        max_tc = int(getattr(config, "max_credits_per_term", 20))
        min_tc = int(getattr(config, "min_credits_per_term", 0) or 0)
        # Lịch mở lớp (ma trận O) được dựng theo config.max_terms, nên phải nới cả nó.
        wide_cfg = copy.deepcopy(config)
        wide_cfg.max_terms = num_terms + self._LOOKAHEAD_TERMS
        wide = self._explain_bundle(groups, courses, wide_cfg, wide_cfg.max_terms, terms_per_year, **options)
        report.user_reasons = explain_why_no_plan(wide, num_terms, max_tc, min_tc, report.fix_params)
        if report.fallback_output is None:
            return

        completed = frozenset(wide["id_to_course"][i] for i in range(wide["Nc"]) if wide["P"][i] == 1)
        base = {"terms": num_terms, "max_credits": max_tc, "min_credits": min_tc}
        chosen = {**base, **report.fix_params} if report.fix_params else None

        def feasible(params: Dict[str, int]) -> bool:
            cfg = copy.deepcopy(config)
            cfg.max_terms = params["terms"]
            cfg.max_credits_per_term = params["max_credits"]
            cfg.min_credits_per_term = params["min_credits"]
            out = solve_academic_plan(
                groups=groups, courses=courses, config=cfg,
                num_terms=params["terms"], terms_per_year=terms_per_year,
                constraint_mask=ConstraintBit.ALL_STRICT | ConstraintBit.COHORT_SCHEDULE,
                time_limit_seconds=self.time_limit_per_trial, num_workers=self.num_workers,
                auto_fallback=False, **options,
            )
            return _is_rescue(out, completed)

        # Cận dưới để không thử những thiết lập chắc chắn vô nghiệm.
        earliest = _earliest_terms(wide)
        known: List[int] = []
        for term, _ in earliest.values():
            if term is not None:
                known.append(term)
        min_terms_by_time: int = max(known) + 1 if known else num_terms
        need, _ = _required_credits(wide)
        current = min(int(wide.get("current_term", 0) or 0), int(wide["Ns"]))

        found: List[Dict[str, int]] = []
        floors: List[int] = [min_tc] + ([0] if min_tc > 0 else [])
        # (a) Giữ số kỳ, nâng trần — chỉ khi số kỳ đủ về mặt thời gian.
        if min_terms_by_time <= num_terms and num_terms > current:
            start: int = max(max_tc + 1, math.ceil(need / (num_terms - current)))
            for floor in floors:
                maxes: List[int] = ([max_tc] if floor != min_tc and max_tc >= start - 1 else []) + list(range(start, start + 10, 2))
                hit = next((p for p in (dict(base, max_credits=m, min_credits=floor) for m in maxes)
                            if feasible(p)), None)
                if hit:
                    found.append(hit)
                    break
        # (b) Giữ trần, kéo dài số kỳ.
        if max_tc > 0:
            start: int = max(num_terms + 1, min_terms_by_time, current + math.ceil(need / max_tc))
            for floor in floors:
                hit = next((p for p in (dict(base, terms=t, min_credits=floor) for t in range(start, start + 6))
                            if feasible(p)), None)
                if hit:
                    found.append(hit)
                    break

        ordered = ([chosen] if chosen else []) + [p for p in found if p != chosen]
        report.user_options = [
            {"text": _describe_option(p, base), "params": {k: v for k, v in p.items() if v != base[k]},
             "current": p == chosen}
            for p in ordered[: self._MAX_OPTIONS]
        ]

    def rescue_after_pre_check(
        self,
        pre_report: DiagnosticReport,
        groups: Optional[List[Any]],
        courses: Optional[List[Any]],
        config: Optional[Any],
        num_terms: int = 12,
        terms_per_year: int = 3,
        **options,
    ) -> DiagnosticReport:
        """
        Pre-check đã khẳng định vô nghiệm; nếu người dùng muốn lộ trình cứu nguy thì chạy giai đoạn 2
        (bỏ qua bước giải CP-SAT nguyên bản vốn chắc chắn INFEASIBLE) rồi gộp hai báo cáo.
        Lỗi môn ghim không hợp lệ không thể cứu nguy tự động nên trả nguyên báo cáo pre-check.
        """
        if pre_report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT:
            return pre_report
        if pre_report.root_cause_type == RootCauseType.EXCLUDED_REQUIRED:
            return self._rescue_excluded_required(pre_report, groups, courses, config, num_terms, terms_per_year, **options)

        report = self.diagnose(groups, courses, config, num_terms, terms_per_year, **options)
        report.pre_check_findings = list(pre_report.culprits)
        report.phase = PHASE_BOTH
        return report

    def _rescue_excluded_required(
        self, pre_report: DiagnosticReport, groups, courses, config, num_terms: int, terms_per_year: int, **options,
    ) -> DiagnosticReport:
        """Lộ trình cứu nguy: giữ lại các môn bắt buộc bị loại trừ, các lựa chọn khác giữ nguyên."""
        if config is None:
            return pre_report
        blocked = set(_excluded_required_courses(
            self._explain_bundle(groups, courses, config, num_terms, terms_per_year, **options)))
        cfg = copy.deepcopy(config)
        cfg.excluded_courses = [c for c in (getattr(cfg, "excluded_courses", None) or []) if c not in blocked]
        cfg.term_excluded_courses = {
            c: t for c, t in (getattr(cfg, "term_excluded_courses", None) or {}).items() if c not in blocked
        }
        opts = {k: v for k, v in options.items() if k not in ("excluded_courses", "term_excluded_courses")}
        out = solve_academic_plan(
            groups=groups, courses=courses, config=cfg,
            num_terms=num_terms, terms_per_year=terms_per_year,
            constraint_mask=ConstraintBit.ALL_STRICT | ConstraintBit.COHORT_SCHEDULE,
            time_limit_seconds=self.time_limit_per_trial, num_workers=self.num_workers,
            auto_fallback=False, **opts,
        )
        if out.status in ("OPTIMAL", "FEASIBLE"):
            pre_report.fallback_output = out
            pre_report.relaxed_condition = "Giữ lại các môn bắt buộc bị loại trừ"
            pre_report.user_fix = "Hãy bỏ loại trừ môn này."
        pre_report.phase = PHASE_BOTH
        return pre_report

    # ---- Tầng P: môn ghim --------------------------------------------------
    def _diagnose_pinned_courses(
        self,
        groups: Optional[List[Any]],
        courses: Optional[List[Any]],
        config: Optional[Any],
        num_terms: int,
        terms_per_year: int,
        **options,
    ) -> Optional[DiagnosticReport]:
        """
        Tầng P (Nhiệm vụ 2): xác định các môn ghim gây INFEASIBLE.
          - Giải lại với TOÀN BỘ ràng buộc nhưng không ghim: nếu vẫn vô nghiệm -> ghim không phải
            nguyên nhân duy nhất, trả None để chạy Fallback 9 tầng.
          - Nếu có nghiệm: thử gỡ từng ghim (leave-one-out) để chỉ ra môn gây lỗi; nghiệm sau khi gỡ
            là lộ trình cứu nguy (các ghim còn lại vẫn được giữ).
        """
        pins: Dict[str, int] = dict(getattr(config, "pinned_courses", {}) or {})
        if not pins or config is None:
            return None

        history: List[RelaxationStep] = []

        def _solve(subset: Dict[str, int]):
            cfg = copy.deepcopy(config)
            cfg.pinned_courses = dict(subset)
            return solve_academic_plan(
                groups=groups, courses=courses, config=cfg,
                num_terms=num_terms, terms_per_year=terms_per_year,
                constraint_mask=ConstraintBit.ALL_STRICT_WITH_COHORT,
                time_limit_seconds=self.time_limit_per_trial,
                num_workers=self.num_workers,
                auto_fallback=False, **options,
            )

        ok = lambda solution: solution.status in ("OPTIMAL", "FEASIBLE")  # noqa: E731

        out_no_pin = _solve({})
        history.append(RelaxationStep(
            level=0, rule_name="Tầng P.0: Bỏ toàn bộ môn ghim", label="Bỏ tất cả môn ghim",
            description=f"Gỡ {len(pins)} môn ghim", status=out_no_pin.status, is_feasible=ok(out_no_pin),
        ))
        if not ok(out_no_pin):
            return None  # Vô nghiệm kể cả khi không ghim -> nguyên nhân nằm ở ràng buộc khác

        single_culprits: List[str] = []
        rescue = out_no_pin
        bundle_for_explain = self._explain_bundle(groups, courses, config, num_terms, terms_per_year, **options)
        if len(pins) > 1:
            for cid, term in pins.items():
                out = _solve({k: v for k, v in pins.items() if k != cid})
                history.append(RelaxationStep(
                    level=0, rule_name=f"Tầng P.1: Chỉ gỡ ghim [{cid}] (Kỳ {term})", label=f"Chỉ bỏ ghim môn {_course_name(bundle_for_explain, cid)}",
                    description="Leave-one-out", status=out.status, is_feasible=ok(out),
                ))
                if ok(out):
                    if not single_culprits:
                        rescue = out
                    single_culprits.append(cid)

        culprit_ids = single_culprits or list(pins)
        culprit_lines = [_explain_pin(bundle_for_explain, cid, pins[cid]) for cid in culprit_ids]
        first = culprit_ids[0]
        if single_culprits and len(pins) > 1:
            user_fix = f"Hãy bỏ ghim môn {_course_name(bundle_for_explain, first)} hoặc ghim vào kỳ khác."
        else:
            user_fix = "Hãy bỏ ghim hoặc ghim vào kỳ khác."
        user_message = (
            f"Không học được môn {_course_name(bundle_for_explain, first)} ở Kỳ {pins[first]}: "
            + _short_pin_reason(bundle_for_explain, first, pins[first]) + "."
        )

        if single_culprits and len(pins) > 1:
            scope = (
                f"Chỉ cần gỡ ghim của MỘT trong các môn {culprit_ids} là có nghiệm."
                if len(single_culprits) > 1 else f"Chỉ cần gỡ ghim môn [{culprit_ids[0]}] là có nghiệm."
            )
            relaxed = f"Gỡ ghim [{culprit_ids[0]}] (Kỳ {pins[culprit_ids[0]]}), giữ các ghim còn lại"
        else:
            scope = (
                "Các ghim xung đột với nhau/với CTĐT; chỉ khi gỡ tổ hợp ghim mới có nghiệm."
                if len(pins) > 1 else f"Gỡ ghim môn [{culprit_ids[0]}] là có nghiệm."
            )
            relaxed = "Gỡ toàn bộ môn ghim: " + ", ".join(f"[{c}] (Kỳ {pins[c]})" for c in culprit_ids)

        return DiagnosticReport(
            is_infeasible=True,
            root_cause_type=RootCauseType.PINNED_COURSE_CONFLICT,
            root_cause_title="MÔN SINH VIÊN GHIM XUNG ĐỘT VỚI TIÊN QUYẾT / TẢI TÍN CHỈ / LỊCH TRƯỜNG",
            culprits=culprit_lines,
            explanation=(
                "Bài toán có nghiệm khi KHÔNG ghim nhưng vô nghiệm khi giữ ghim. " + scope
            ),
            relaxed_condition=relaxed,
            relaxation_reason="Bỏ ràng buộc cứng x[i,t] = 1 của môn ghim gây xung đột.",
            diagnostic_limitations=(
                "Chẩn đoán theo phương pháp gỡ từng ghim (leave-one-out); lộ trình cứu nguy vẫn tuân thủ "
                "100% ràng buộc CTĐT và các ghim còn lại."
            ),
            actionable_recommendations=[
                "Chọn kỳ ghim muộn hơn kỳ mà các môn tiên quyết hoàn thành (xem chuỗi tiên quyết ở trên).",
                "Giảm số môn ghim trong cùng một kỳ để không vượt trần tín chỉ.",
                "Hoặc dùng lộ trình cứu nguy bên dưới (đã gỡ ghim gây lỗi).",
            ],
            relaxation_history=history,
            fallback_output=rescue,
            relaxed_mask=ConstraintBit.ALL_STRICT,
            phase=PHASE_POST_SOLVE,
            user_message=user_message,
            user_fix=user_fix,
        )

    @staticmethod
    def _explain_bundle(groups, courses, config, num_terms, terms_per_year, **options) -> Dict[str, Any]:
        """Dựng lại siêu đồ thị chỉ để lấy số liệu giải thích (chi phí thấp, không gọi CP-SAT)."""
        from .preprocessor import prepare_academic_data

        return prepare_academic_data(
            groups=groups, courses=courses, config=config,
            num_terms=num_terms, terms_per_year=terms_per_year, **options,
        )
