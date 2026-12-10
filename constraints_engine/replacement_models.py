"""DTO và validation cho tính năng thay môn tự chọn A -> B (MTD-01).

Trạng thái: PROPOSED / PENDING_REVIEW (R2). Chỉ là lớp dữ liệu thuần Python;
KHÔNG import solver, không đụng CP-SAT, không đổi SolverConfig/presets.

Quy ước:
  * Chỉ số kỳ (term) là 0-based, tuyệt đối trên trục thời gian của kế hoạch.
  * history: {course_id: term}; mọi term phải < current_term.
  * baseline_assignment / assignment: chỉ chứa môn CHƯA đỗ (P=0), dạng (course_id, term).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional, Tuple

MODEL_VERSION = "replacement-mvp-0.1"

# Bit mà validator độc lập hiện hỗ trợ / bắt buộc (khớp flags.ConstraintBit, nhưng không import).
SUPPORTED_MASK_BITS = 0b111111        # bit 0..5
REQUIRED_MASK_BITS = 0b011111         # bit 0..4 (đã đỗ, lịch mở, tải, tiên quyết, CTĐT)


class PlanStatus(str, Enum):
    VERIFIED_NO_DELAY = "VERIFIED_NO_DELAY"
    INFEASIBLE_UNDER_POLICY = "INFEASIBLE_UNDER_POLICY"
    UNVERIFIED_TIMEOUT = "UNVERIFIED_TIMEOUT"
    INVALID_REQUEST = "INVALID_REQUEST"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    UNSUPPORTED_POLICY = "UNSUPPORTED_POLICY"
    MODEL_ERROR = "MODEL_ERROR"


@dataclass(frozen=True)
class Issue:
    code: str
    rule: str
    message: str = ""
    course: Optional[str] = None
    term: Optional[int] = None


@dataclass(frozen=True)
class CourseRecord:
    id: str
    credits: int
    prerequisites: Tuple[str, ...] = ()
    corequisites: Tuple[str, ...] = ()
    # None = không rõ lịch mở (không suy đoán); tuple rỗng = không mở kỳ nào.
    offered_terms: Optional[Tuple[int, ...]] = None


@dataclass(frozen=True)
class GroupRecord:
    id: str
    credits_target: int
    courses: Tuple[str, ...]
    mandatory: Tuple[str, ...] = ()


@dataclass(frozen=True)
class CourseMetadata:
    course_id: str
    domains: Tuple[str, ...]
    level: str
    learning_mode: str
    source: str
    reviewer: str
    revision: str
    approved: bool = False
    synthetic: bool = False


@dataclass(frozen=True)
class Policy:
    scope: str = "TERM_LEVEL"
    preserve_deadline: bool = True
    allow_extra_future_credits: bool = False
    global_time_limit_seconds: float = 30.0
    seed: int = 0
    workers: int = 1
    effective_mask: int = REQUIRED_MASK_BITS
    max_credits_per_term: int = 20
    min_credits_per_term: int = 0
    # Tính năng snapshot dùng mà validator chưa hỗ trợ, vd "equivalence", "senior_exemption".
    unsupported_features: Tuple[str, ...] = ()


@dataclass(frozen=True)
class PlanningSnapshot:
    plan_id: str
    revision: int
    horizon: int
    current_term: int
    courses: Tuple[CourseRecord, ...]
    groups: Tuple[GroupRecord, ...]
    history: Mapping[str, int]
    baseline_assignment: Tuple[Tuple[str, int], ...]
    pins: Mapping[str, int] = field(default_factory=dict)
    exclusive_groups: Tuple[Tuple[str, ...], ...] = ()
    metadata: Mapping[str, CourseMetadata] = field(default_factory=dict)
    metadata_revision: str = ""
    policy: Policy = field(default_factory=Policy)
    model_version: str = MODEL_VERSION
    terms_per_year: int = 3
    cohort: Optional[int] = None
    calendar_id: str = ""

    def course_map(self) -> Dict[str, CourseRecord]:
        return {c.id: c for c in self.courses}


@dataclass(frozen=True)
class ReplacementRequest:
    source_course_id: str
    target_course_id: str
    expected_baseline_revision: int
    expected_data_hash: str
    preferred_courses: Mapping[str, int] = field(default_factory=dict)
    policy: Optional[Policy] = None  # None -> dùng snapshot.policy


@dataclass(frozen=True)
class RequestValidation:
    ok: bool
    status: Optional[PlanStatus] = None
    reason_codes: Tuple[str, ...] = ()
    messages: Tuple[str, ...] = ()


@dataclass(frozen=True)
class CandidateList:
    source_course_id: str
    eligible: Tuple[str, ...]
    rejected: Mapping[str, Tuple[str, ...]]
    verified: bool = False  # eligible-unverified: chưa qua preview/solver


# --------------------------------------------------------------------------- hashing
def _canonical(obj: Any) -> Any:
    if isinstance(obj, Enum):
        return obj.value
    if hasattr(obj, "__dataclass_fields__"):
        field_names: List[str] = sorted(str(name) for name in obj.__dataclass_fields__)
        return {name: _canonical(getattr(obj, name)) for name in field_names}
    if isinstance(obj, Mapping):
        return {str(k): _canonical(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (list, tuple)):
        return [_canonical(v) for v in obj]
    if isinstance(obj, (set, frozenset)):
        return sorted(_canonical(v) for v in obj)
    return obj


def _hash(obj: Any) -> str:
    text = json.dumps(_canonical(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_data_hash(snapshot: PlanningSnapshot) -> str:
    """Hash chuẩn hóa dữ liệu đầu vào (không gồm baseline; baseline có revision riêng)."""
    return _hash({
        "model_version": snapshot.model_version,
        "courses": sorted(snapshot.courses, key=lambda c: c.id),
        "groups": sorted(snapshot.groups, key=lambda g: g.id),
        "history": snapshot.history,
        "pins": snapshot.pins,
        "exclusive": sorted(sorted(g) for g in snapshot.exclusive_groups),
        "metadata": snapshot.metadata,
        "metadata_revision": snapshot.metadata_revision,
        "horizon": snapshot.horizon,
        "current_term": snapshot.current_term,
        "terms_per_year": snapshot.terms_per_year,
        "cohort": snapshot.cohort,
        "calendar_id": snapshot.calendar_id,
        "policy": snapshot.policy,
    })


def compute_request_hash(request: ReplacementRequest) -> str:
    return _hash(request)


# --------------------------------------------------------------------------- snapshot
def validate_snapshot(snapshot: PlanningSnapshot) -> List[Issue]:
    """Kiểm tính hợp lệ cấu trúc của snapshot (không dùng solver)."""
    issues: List[Issue] = []
    ids = {c.id for c in snapshot.courses}
    if len(ids) != len(snapshot.courses):
        issues.append(Issue("DUPLICATE_COURSE_ID", "snapshot", "Trùng mã môn trong danh mục"))
    if isinstance(snapshot.current_term, bool) or not isinstance(snapshot.current_term, int) \
            or not 0 <= snapshot.current_term <= snapshot.horizon:
        issues.append(Issue("BAD_CURRENT_TERM", "snapshot", "current_term phải nằm trong [0, horizon]"))
    for cid, term in snapshot.history.items():
        if cid not in ids:
            issues.append(Issue("UNKNOWN_COURSE", "history", course=cid))
        if isinstance(term, bool) or not isinstance(term, int):
            issues.append(Issue("HISTORY_TERM_MISSING", "history",
                                "Lịch sử không có kỳ cần semantics được duyệt", course=cid))
        elif not 0 <= term < snapshot.current_term:
            issues.append(Issue("HISTORY_TERM_NOT_PAST", "history", course=cid, term=term))
    for cid, term in snapshot.pins.items():
        if cid not in ids:
            issues.append(Issue("UNKNOWN_COURSE", "pins", course=cid))
        elif cid in snapshot.history:
            issues.append(Issue("PIN_ON_PASSED_COURSE", "pins", course=cid, term=term))
        elif isinstance(term, bool) or not isinstance(term, int) \
                or not snapshot.current_term <= term < snapshot.horizon:
            issues.append(Issue("PIN_TERM_OUT_OF_RANGE", "pins", course=cid, term=term))
    seen = set()
    for cid, term in snapshot.baseline_assignment:
        if cid in seen:
            issues.append(Issue("DUPLICATE_ASSIGNMENT", "baseline", course=cid, term=term))
        seen.add(cid)
        if cid not in ids:
            issues.append(Issue("UNKNOWN_COURSE", "baseline", course=cid))
        elif cid in snapshot.history:
            issues.append(Issue("BASELINE_CONTAINS_PASSED", "baseline", course=cid, term=term))
    return issues


def baseline_metrics(snapshot: PlanningSnapshot) -> Tuple[int, int]:
    """(T_base, C_base): T_base = max(term+1 của baseline P=0, 0); C_base = tổng TC tương lai.

    T_base KHÔNG lấy từ độ dài lịch hay max_terms, và không bị lịch sử kéo dài.
    """
    cmap = snapshot.course_map()
    t_base = max((t + 1 for _, t in snapshot.baseline_assignment), default=0)
    c_base = sum(cmap[c].credits for c, _ in snapshot.baseline_assignment if c in cmap)
    return t_base, c_base


# --------------------------------------------------------------------------- request
def _mandatory_ids(snapshot: PlanningSnapshot) -> set:
    return {cid for g in snapshot.groups for cid in g.mandatory}


def _pair_issues(snapshot: PlanningSnapshot, a: str, b: str) -> List[Tuple[PlanStatus, str]]:
    """Điều kiện cặp (A, B); trả về danh sách (status, reason_code)."""
    out: List[Tuple[PlanStatus, str]] = []
    cmap = snapshot.course_map()
    baseline_ids = {c for c, _ in snapshot.baseline_assignment}
    inv = PlanStatus.INVALID_REQUEST

    for label, cid in (("SOURCE", a), ("TARGET", b)):
        if cid not in cmap:
            out.append((inv, f"UNKNOWN_{label}_COURSE"))
    if out:
        return out
    if a == b:
        return [(inv, "SOURCE_EQUALS_TARGET")]
    if a not in baseline_ids:
        out.append((inv, "SOURCE_NOT_IN_FUTURE_BASELINE"))
    if a in snapshot.history:
        out.append((inv, "SOURCE_ALREADY_PASSED"))
    if b in snapshot.history:
        out.append((inv, "TARGET_ALREADY_PASSED"))
    if b in baseline_ids:
        out.append((inv, "TARGET_ALREADY_IN_BASELINE"))
    if a in snapshot.pins:
        out.append((inv, "PIN_CHANGE_REQUIRED"))
    mandatory = _mandatory_ids(snapshot)
    if a in mandatory:
        out.append((inv, "SOURCE_IS_REQUIRED"))
    if b in mandatory:
        out.append((inv, "TARGET_IS_REQUIRED"))

    shared = [g for g in snapshot.groups if a in g.courses and b in g.courses
              and a not in g.mandatory and b not in g.mandatory]
    if not shared:
        out.append((inv, "NOT_DIRECT_ELECTIVE_ALTERNATIVE"))
    ca, cb = cmap[a].credits, cmap[b].credits
    if ca != cb or ca <= 0:
        out.append((inv, "CREDITS_DIFFER_OR_NONPOSITIVE"))

    ma, mb = snapshot.metadata.get(a), snapshot.metadata.get(b)
    for label, m in (("SOURCE", ma), ("TARGET", mb)):
        if m is None:
            out.append((PlanStatus.INSUFFICIENT_DATA, f"{label}_METADATA_MISSING"))
        elif not m.approved or m.revision != snapshot.metadata_revision:
            out.append((PlanStatus.INSUFFICIENT_DATA, f"{label}_METADATA_NOT_APPROVED"))
    if ma is not None and mb is not None and not any(
            c[0] == PlanStatus.INSUFFICIENT_DATA for c in out):
        if not set(ma.domains) & set(mb.domains):
            out.append((inv, "NO_COMMON_DOMAIN"))
        if ma.level != mb.level:
            out.append((inv, "LEVEL_MISMATCH"))
        if ma.learning_mode != mb.learning_mode:
            out.append((inv, "MODE_MISMATCH"))
    return out


def _policy_issues(policy: Policy) -> List[Tuple[PlanStatus, str]]:
    out: List[Tuple[PlanStatus, str]] = []
    uns, inv = PlanStatus.UNSUPPORTED_POLICY, PlanStatus.INVALID_REQUEST
    if policy.scope != "TERM_LEVEL":
        out.append((uns, "SCOPE_NOT_SUPPORTED"))
    if not policy.preserve_deadline:
        out.append((uns, "DEADLINE_RELAXATION_NOT_SUPPORTED"))
    if policy.allow_extra_future_credits:
        out.append((uns, "EXTRA_CREDITS_NOT_SUPPORTED"))
    if policy.effective_mask & ~SUPPORTED_MASK_BITS:
        out.append((uns, "MASK_BITS_NOT_SUPPORTED"))
    if policy.effective_mask & REQUIRED_MASK_BITS != REQUIRED_MASK_BITS:
        out.append((uns, "MASK_MISSING_REQUIRED_RULES"))
    if policy.min_credits_per_term > 0:
        out.append((uns, "MIN_CREDIT_LOAD_NOT_SUPPORTED"))
    for feat in policy.unsupported_features:
        out.append((uns, f"FEATURE_{feat.upper()}_NOT_SUPPORTED"))
    if not policy.global_time_limit_seconds > 0:
        out.append((inv, "BAD_TIME_LIMIT"))
    return out


def validate_request(snapshot: PlanningSnapshot, request: ReplacementRequest) -> RequestValidation:
    policy = request.policy or snapshot.policy
    found: List[Tuple[PlanStatus, str]] = []

    structural = validate_snapshot(snapshot)
    if structural:
        found += [(PlanStatus.INVALID_REQUEST, f"SNAPSHOT_{i.code}") for i in structural]
    if request.expected_baseline_revision != snapshot.revision:
        found.append((PlanStatus.INVALID_REQUEST, "STALE_BASELINE_REVISION"))
    if request.expected_data_hash != compute_data_hash(snapshot):
        found.append((PlanStatus.INVALID_REQUEST, "STALE_DATA_HASH"))

    ids = {c.id for c in snapshot.courses}
    for cid, w in request.preferred_courses.items():
        if cid not in ids:
            found.append((PlanStatus.INVALID_REQUEST, "PREFERENCE_UNKNOWN_COURSE"))
        if isinstance(w, bool) or not isinstance(w, int) or not 1 <= w <= 5:
            found.append((PlanStatus.INVALID_REQUEST, "PREFERENCE_WEIGHT_INVALID"))

    found += _policy_issues(policy)
    found += _pair_issues(snapshot, request.source_course_id, request.target_course_id)

    if not found:
        return RequestValidation(True)
    order = [PlanStatus.INVALID_REQUEST, PlanStatus.UNSUPPORTED_POLICY, PlanStatus.INSUFFICIENT_DATA]
    top = next(s for s in order if any(f[0] == s for f in found))
    codes = tuple(dict.fromkeys(c for _, c in found))
    return RequestValidation(False, top, codes, codes)


def list_candidates(snapshot: PlanningSnapshot, source: str) -> CandidateList:
    """Ứng viên 'eligible-unverified': qua điều kiện cặp, CHƯA qua solver.

    Danh sách rỗng/top-K không chứng minh vô nghiệm.
    """
    eligible: List[str] = []
    rejected: Dict[str, Tuple[str, ...]] = {}
    for c in sorted(snapshot.courses, key=lambda course: course.id):
        if c.id == source:
            continue
        issues = _pair_issues(snapshot, source, c.id)
        if issues:
            rejected[c.id] = tuple(code for _, code in issues)
        else:
            eligible.append(c.id)
    return CandidateList(source, tuple(eligible), rejected, verified=False)
