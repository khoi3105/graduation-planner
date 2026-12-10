#!/usr/bin/env python3
"""
RÀNG BUỘC 8 (BIT 7): TÍNH LIÊN TỤC CỦA LỘ TRÌNH HỌC (CONTIGUOUS STUDY & SUMMER GAP)
Theo Mục 8 và các đề xuất cải tiến:
  - Mặc định: Sinh viên học các học kỳ liên tục, không ngắt quãng bỏ trống kỳ ở giữa:
      is_active_{t} <= is_active_{t - 1}, forall t in {1, ..., N_s - 1}
  - Hỗ trợ cờ allow_summer_gap: Cho phép sinh viên chủ động nghỉ kỳ hè (Kỳ 3) mà không
    bị coi là ngắt quãng lộ trình học (Kỳ 1 năm sau chỉ cần phụ thuộc vào Kỳ 2 năm trước).
  - Hỗ trợ quy tắc số học kỳ tối thiểu liên tục (min_consecutive_semesters).
"""

from typing import Any, Dict, Optional

from ortools.sat.python import cp_model


def add_contiguous_study_constraints(
    model: cp_model.CpModel,
    *args,
    **kwargs
) -> bool:
    """
    Ràng buộc tính liên tục của lộ trình học.
    Hỗ trợ chữ ký chuẩn: (model, x, y, data) hoặc (model, is_active, Ns).
    """
    is_active = {}
    num_terms = 0
    current_term = 0
    data: Optional[Dict[str, Any]] = None

    # Trường hợp 1: (model, x, y, data)
    if len(args) >= 3 and isinstance(args[2], dict):
        settings = args[2]
        data = settings
        is_active = settings.get("is_active", {})
        num_terms = settings.get("Ns", 0)
        current_term = settings.get("current_term", 0)
    # Trường hợp 2: (model, data)
    elif len(args) >= 1 and isinstance(args[0], dict):
        settings = args[0]
        data = settings
        is_active = settings.get("is_active", {})
        num_terms = settings.get("Ns", 0)
        current_term = settings.get("current_term", 0)
    # Trường hợp 3: Legacy (model, is_active, Ns)
    elif len(args) >= 2:
        is_active = args[0]
        num_terms = args[1]
        current_term = kwargs.get("current_term", 0)

    if not is_active or num_terms <= 1:
        return False

    options: Dict[str, Any]
    if data is not None:
        options = data
    else:
        options = kwargs
    allow_summer_gap = options.get("allow_summer_gap", False)
    terms_per_year = options.get("terms_per_year", 3)
    min_consecutive: Any = options.get("min_consecutive_semesters")

    # Chỉ áp dụng tính liên tục cho các học kỳ tương lai (t >= current_term).
    start_t = max(1, current_term + 1)

    for t in range(start_t, num_terms):
        if t not in is_active:
            continue

        if allow_summer_gap and terms_per_year == 3:
            term_type = (t % terms_per_year) + 1  # 1: Thu (Fall), 2: Xuân (Spring), 3: Hè (Summer)
            
            if term_type == 1 and (t - 2) in is_active:
                # Kỳ 1 (Fall) đi sau Kỳ 3 (Summer t-1):
                # Cho phép nghỉ kỳ hè -> Kỳ Fall chỉ cần ràng buộc liên tục với Kỳ Spring (t - 2)
                model.add(is_active[t] <= is_active[t - 2])
            elif term_type == 3 and (t - 1) in is_active:
                # Kỳ hè: tùy chọn, nếu học hè thì kỳ trước (Spring) phải active
                model.add(is_active[t] <= is_active[t - 1])
            elif (t - 1) in is_active:
                # Các kỳ còn lại (Spring sau Fall): tuân thủ trật tự chặt
                model.add(is_active[t] <= is_active[t - 1])
        else:
            # Mặc định: Không bỏ trống bất kỳ học kỳ nào
            if (t - 1) in is_active:
                model.add(is_active[t] <= is_active[t - 1])

    # Quy tắc số học kỳ liên tục tối thiểu (nếu được chỉ định)
    if min_consecutive is not None:
        consecutive_count = int(min_consecutive)
        if consecutive_count <= 1:
            return True
        k = consecutive_count
        for t in range(start_t, num_terms - k + 1):
            if t in is_active and (t - 1) in is_active:
                # Nếu bắt đầu kích hoạt tại t (is_active[t] == 1 và is_active[t-1] == 0):
                # Ép buộc k kỳ tiếp theo phải active
                is_start_t = model.new_bool_var(f"is_start_{t}")
                model.add(is_active[t] - is_active[t - 1] >= 1).only_enforce_if(is_start_t)
                model.add(is_active[t] - is_active[t - 1] <= 0).only_enforce_if(is_start_t.Not())
                for offset in range(1, k):
                    if (t + offset) in is_active:
                        model.add(is_active[t + offset] == 1).only_enforce_if(is_start_t)

    return True
