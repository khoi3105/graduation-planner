"""MTD-03: ràng buộc chọn môn bắt buộc/loại trừ cho yêu cầu thay môn. PENDING_REVIEW (R2).

Chữ ký helper: (model, x, y, data) -> List[str] (mô tả luật đã áp dụng).
Không thuộc bit nào; chỉ chạy khi solver nhận option `replacement`.
"""
from typing import Any, Dict, List, Sequence, Tuple

from ortools.sat.python import cp_model


def _resolve(data: Dict[str, Any], ids: Sequence[str], label: str) -> List[int]:
    c2i = data["course_to_id"]
    passed = data["P"]
    out: List[int] = []
    for cid in ids:
        if cid not in c2i:
            raise ValueError(f"{label}: mã môn không tồn tại: {cid}")
        i = c2i[cid]
        if int(passed[i]) == 1:
            raise ValueError(f"{label}: môn đã đỗ không thể chọn/loại: {cid}")
        out.append(i)
    return out


def add_course_selection_constraints(
    model: cp_model.CpModel,
    x: Dict[Tuple[int, int], cp_model.IntVar],
    y: Dict[int, cp_model.IntVar],
    data: Dict[str, Any],
) -> List[str]:
    """required -> y=1; excluded -> y=0. Mã sai/đã đỗ -> ValueError (không bỏ qua im lặng)."""
    del x
    opts = data.get("replacement") or {}
    required = list(opts.get("required", ()))
    excluded = list(opts.get("excluded", ()))
    if set(required) & set(excluded):
        raise ValueError("required và excluded giao nhau")
    applied: List[str] = []
    for i, cid in zip(_resolve(data, required, "required"), required):
        model.add(y[i] == 1)
        applied.append(f"SELECT: bắt buộc chọn {cid}")
    for i, cid in zip(_resolve(data, excluded, "excluded"), excluded):
        model.add(y[i] == 0)
        applied.append(f"SELECT: loại {cid}")
    return applied
