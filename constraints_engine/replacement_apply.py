"""MTD-06: apply tùy chọn qua repository in-memory có compare-and-swap. PENDING_REVIEW (R2).

Không ghi đĩa/DB. Apply chỉ thay baseline_assignment của snapshot khi preview còn mới
(revision + data_hash + pins khớp) và preview là VERIFIED_NO_DELAY.
"""
from __future__ import annotations

import dataclasses
import threading
from typing import Dict, Optional, Protocol, Tuple

from .replacement_models import PlanStatus, PlanningSnapshot, compute_data_hash
from .replacement_service import ReplacementPreview


class ConflictError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class PlanRepository(Protocol):
    def get(self, plan_id: str) -> PlanningSnapshot: ...
    def compare_and_swap(self, plan_id: str, expected_revision: int, new: PlanningSnapshot) -> bool: ...


class InMemoryPlanRepository:
    def __init__(self, *snapshots: PlanningSnapshot):
        self._lock = threading.Lock()
        self._plans: Dict[str, PlanningSnapshot] = {s.plan_id: s for s in snapshots}

    def get(self, plan_id: str) -> PlanningSnapshot:
        with self._lock:
            return self._plans[plan_id]  # snapshot là frozen -> an toàn khi trả ra

    def compare_and_swap(self, plan_id: str, expected_revision: int, new: PlanningSnapshot) -> bool:
        with self._lock:
            cur = self._plans.get(plan_id)
            if cur is None or cur.revision != expected_revision:
                return False
            self._plans[plan_id] = new
            return True


def apply_preview(preview: ReplacementPreview, expected_revision: int,
                  repository: PlanRepository, plan_id: Optional[str] = None) -> PlanningSnapshot:
    """Áp preview đã verify. Ném ConflictError(code) khi stale/không hợp lệ; không sửa gì khi lỗi."""
    if preview.status is not PlanStatus.VERIFIED_NO_DELAY or preview.schedule is None:
        raise ConflictError("PREVIEW_NOT_APPLICABLE")
    if preview.validation is None or not preview.validation.ok:
        raise ConflictError("PREVIEW_NOT_VALIDATED")
    pid = plan_id or preview.preview_id.split(":", 1)[0]
    current = repository.get(pid)
    if expected_revision != preview.baseline_revision:
        raise ConflictError("STALE_EXPECTED_REVISION")
    if current.revision != expected_revision:
        raise ConflictError("STALE_BASELINE_REVISION")
    if compute_data_hash(current) != preview.data_hash:
        raise ConflictError("STALE_DATA_HASH")  # gồm cả đổi pin/metadata/lịch sử
    new = dataclasses.replace(current, revision=current.revision + 1,
                              baseline_assignment=tuple(preview.schedule))
    if not repository.compare_and_swap(pid, expected_revision, new):
        raise ConflictError("CAS_FAILED")
    return new
