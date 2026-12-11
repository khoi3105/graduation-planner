"""Validator độc lập cho lịch học (MTD-02). PROPOSED / PENDING_REVIEW (R2).

Không import solver/constraints và không gọi add_constraints; kiểm tra trực tiếp trên
PlanningSnapshot + assignment primitive (course_id, term). Luật nào mask yêu cầu mà
validator chưa hỗ trợ sẽ bị báo UNSUPPORTED, không bị bỏ qua im lặng.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from .replacement_models import (
    Issue,
    PlanningSnapshot,
    SUPPORTED_MASK_BITS,
    baseline_metrics,
)

VALIDATOR_VERSION = "validator-0.1"


@dataclass(frozen=True)
class RequestContext:
    """Điều kiện riêng của yêu cầu thay môn."""
    source_course_id: str
    target_course_id: str
    t_base: int
    c_base: int
    required: Tuple[str, ...] = ()
    excluded: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ValidationReport:
    ok: bool
    errors: Tuple[Issue, ...]
    unsupported: Tuple[Issue, ...] = ()
    validator_version: str = VALIDATOR_VERSION
    checked_rules: Tuple[str, ...] = ()

    def codes(self) -> Tuple[str, ...]:
        return tuple(e.code for e in self.errors)


def context_from_baseline(snapshot: PlanningSnapshot, source: str, target: str) -> RequestContext:
    t_base, c_base = baseline_metrics(snapshot)
    return RequestContext(source, target, t_base, c_base)


def validate_plan(
    snapshot: PlanningSnapshot,
    assignment: Iterable[Tuple[str, int]],
    request_context: Optional[RequestContext] = None,
) -> ValidationReport:
    errs: List[Issue] = []
    unsup: List[Issue] = []
    checked: List[str] = []
    cmap = snapshot.course_map()
    cur, horizon = snapshot.current_term, snapshot.horizon
    mask = snapshot.policy.effective_mask
    items = list(assignment)

    def err(code: str, rule: str, course: Optional[str] = None, term_number: Optional[int] = None, msg: str = ""):
        errs.append(Issue(code, rule, msg, course, term_number))

    for bit in range(10):
        if mask >> bit & 1 and not (SUPPORTED_MASK_BITS >> bit & 1):
            unsup.append(Issue("MASK_BIT_NOT_VALIDATED", f"bit{bit}", f"Validator chưa hỗ trợ bit {bit}"))
    for feat in snapshot.policy.unsupported_features:
        unsup.append(Issue("FEATURE_NOT_VALIDATED", feat))

    # --- mã / kỳ / trùng lặp / lịch sử
    checked.append("identity")
    placed: Dict[str, int] = {}
    for cid, term in items:
        if cid not in cmap:
            err("UNKNOWN_COURSE", "identity", cid, term)
            continue
        if isinstance(term, bool) or not isinstance(term, int):
            err("BAD_TERM_TYPE", "identity", cid, None)
            continue
        if cid in placed:
            err("DUPLICATE_COURSE", "uniqueness", cid, term)
            continue
        placed[cid] = term
        if cid in snapshot.history:
            err("RELEARN_PASSED_COURSE", "pass", cid, term)
        if not 0 <= term < horizon:
            err("TERM_OUT_OF_HORIZON", "identity", cid, term)
        elif term < cur:
            err("COURSE_IN_PAST", "history", cid, term)

    # --- pins
    checked.append("pins")
    for cid, term in snapshot.pins.items():
        if placed.get(cid) != term:
            err("PIN_VIOLATED", "pins", cid, term)

    # --- lịch mở
    if mask & 0b10:
        checked.append("offering")
        for cid, term in placed.items():
            offered = cmap[cid].offered_terms
            if offered is None:
                err("OFFERING_DATA_MISSING", "offering", cid, term)
            elif term not in offered:
                err("NOT_OFFERED", "offering", cid, term)

    # --- tiên quyết / song hành
    if mask & 0b1000:
        checked.append("prerequisite")
        for cid, term in placed.items():
            for pre in cmap[cid].prerequisites:
                if pre in snapshot.history:
                    continue
                if pre not in placed or placed[pre] >= term:
                    err("PREREQUISITE_VIOLATED", "prerequisite", cid, term, f"cần {pre} trước")
            for co in cmap[cid].corequisites:
                if co in snapshot.history:
                    continue
                if co not in placed or placed[co] > term:
                    err("COREQUISITE_VIOLATED", "prerequisite", cid, term, f"cần {co} cùng/trước")

    # --- tải tín chỉ mỗi kỳ (history không cộng vì khác kỳ và đã < cur)
    if mask & 0b100:
        checked.append("credit_load")
        load: Dict[int, int] = defaultdict(int)
        for cid, term in placed.items():
            load[term] += cmap[cid].credits
        for term, total in sorted(load.items()):
            if total > snapshot.policy.max_credits_per_term:
                err("CREDIT_CEILING_EXCEEDED", "credit_load", None, term, f"{total}")

    # --- CTĐT: bắt buộc + chỉ tiêu tín chỉ mỗi nhóm (không bỏ nhóm rỗng)
    if mask & 0b10000:
        checked.append("curriculum")
        have = set(snapshot.history) | set(placed)
        for g in snapshot.groups:
            for cid in g.mandatory:
                if cid not in have:
                    err("MANDATORY_MISSING", "curriculum", cid)
            total = sum(cmap[c].credits for c in g.courses if c in have and c in cmap)
            if total < g.credits_target:
                err("GROUP_CREDITS_SHORT", "curriculum", None, None, f"{g.id}: {total}/{g.credits_target}")

    # --- loại trừ (SOS1)
    if mask & 0b100000:
        checked.append("mutually_exclusive")
        have = set(snapshot.history) | set(placed)
        for grp in snapshot.exclusive_groups:
            taken = [c for c in grp if c in have]
            if len(taken) > 1:
                err("EXCLUSIVE_VIOLATED", "mutually_exclusive", None, None, ",".join(sorted(taken)))

    # --- điều kiện riêng yêu cầu thay môn
    if request_context is not None:
        checked.append("replacement")
        rc = request_context
        if rc.source_course_id in placed:
            err("SOURCE_STILL_PRESENT", "replacement", rc.source_course_id)
        if rc.target_course_id not in placed:
            err("TARGET_MISSING", "replacement", rc.target_course_id)
        for cid in rc.required:
            if cid not in placed and cid not in snapshot.history:
                err("REQUIRED_MISSING", "replacement", cid)
        for cid in rc.excluded:
            if cid in placed:
                err("EXCLUDED_PRESENT", "replacement", cid)
        for cid, term in placed.items():
            if term + 1 > rc.t_base:
                err("DEADLINE_EXCEEDED", "deadline", cid, term, f"T_base={rc.t_base}")
        future = sum(cmap[c].credits for c in placed)
        if future > rc.c_base:
            err("FUTURE_CREDIT_BUDGET_EXCEEDED", "budget", None, None, f"{future}>{rc.c_base}")

    return ValidationReport(not errs and not unsup, tuple(errs), tuple(unsup), VALIDATOR_VERSION, tuple(checked))
