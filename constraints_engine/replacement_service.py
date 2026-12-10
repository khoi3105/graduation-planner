"""MTD-04: dịch vụ preview thay môn tự chọn A -> B. PENDING_REVIEW (R2).

Chỉ xem trước (preview), KHÔNG ghi/sửa snapshot, config hay dữ liệu đầu vào.
Luồng: validate request -> baseline metrics -> mô hình sạch (strict, không fallback)
-> giải CP-SAT -> validator độc lập -> diff. Lọc/timeout không bao giờ thành INFEASIBLE.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ortools.sat.python import cp_model

from curriculum.schema import Course, Group, SolverConfig
from .preprocessor import prepare_academic_data
from .replacement_models import (
    CandidateList,
    PlanStatus,
    PlanningSnapshot,
    ReplacementRequest,
    baseline_metrics,
    compute_data_hash,
    compute_request_hash,
    list_candidates,
    validate_request,
)
from .solution_validator import RequestContext, VALIDATOR_VERSION, ValidationReport, validate_plan
from .solver import build_cpsat_academic_model

SERVICE_VERSION = "replacement-service-0.1"
RELATION_TYPE = "ELECTIVE_ALTERNATIVE"


@dataclass(frozen=True)
class StageResult:
    name: str
    solver_status: str
    objective: Optional[int] = None
    wall_seconds: float = 0.0
    bound: Optional[float] = None
    optimal: bool = False


@dataclass(frozen=True)
class Changes:
    removed: Tuple[str, ...] = ()
    added: Tuple[str, ...] = ()
    moved: Tuple[Tuple[str, int, int], ...] = ()  # (course, từ kỳ, đến kỳ), 0-based


@dataclass(frozen=True)
class ReplacementPreview:
    preview_id: str
    baseline_revision: int
    data_hash: str
    request_hash: str
    model_version: str
    validator_version: str
    service_version: str
    relation_type: str
    status: PlanStatus
    reason_codes: Tuple[str, ...] = ()
    solver_status: Optional[str] = None
    stages: Tuple[StageResult, ...] = ()
    schedule: Optional[Tuple[Tuple[str, int], ...]] = None  # (course, term 0-based), chỉ môn tương lai
    baseline_finish_term: Optional[int] = None
    new_finish_term: Optional[int] = None
    finish_delta_terms: Optional[int] = None
    delay_terms: Optional[int] = None
    baseline_future_credits: Optional[int] = None
    new_future_credits: Optional[int] = None
    preference_score: Optional[int] = None
    preference_optimal: bool = False
    lexicographic_optimal: bool = False
    changes: Optional[Changes] = None
    validation: Optional[ValidationReport] = None
    relaxations: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    assumptions: Tuple[str, ...] = ()
    scope: str = "TERM_LEVEL"
    metadata_revision: str = ""
    active_constraints: Tuple[str, ...] = ()
    seed: int = 0
    workers: int = 1


@dataclass(frozen=True)
class CandidateBatch:
    source_course_id: str
    previews: Tuple[ReplacementPreview, ...]
    skipped: Mapping[str, Tuple[str, ...]]
    verified_count: int = 0
    note: str = "Danh sách rỗng/top-K không chứng minh vô nghiệm."


# --------------------------------------------------------------------------- model building
def build_clean_bundle(snapshot: PlanningSnapshot, replacement: Dict[str, Any]) -> Dict[str, Any]:
    """Dựng dữ liệu solver MỚI từ snapshot (bản sao course/group riêng, không dùng lại giữa các lần gọi)."""
    horizon = snapshot.horizon
    group_objs: Dict[str, Group] = {
        g.id: Group(g.id, g.id, g.credits_target, list(g.courses)) for g in snapshot.groups
    }
    filler = Group("NO_GROUP", "no group", 0, [])
    courses: List[Course] = []
    for rec in snapshot.courses:
        grp = next((group_objs[g.id] for g in snapshot.groups if rec.id in g.courses), None)
        if grp is None:
            grp = filler
            filler.courses.append(rec.id)
        courses.append(Course(rec.id, rec.id, rec.credits, list(rec.prerequisites), [], "", grp))
    groups = list(group_objs.values())
    if filler.courses:
        groups.append(filler)

    policy = snapshot.policy
    cfg = SolverConfig(
        min_credits_per_term=policy.min_credits_per_term,
        max_credits_per_term=policy.max_credits_per_term,
        max_terms=horizon,
        completed_courses={cid: term + 1 for cid, term in snapshot.history.items()},
        pinned_courses={cid: term + 1 for cid, term in snapshot.pins.items()},
    )
    bundle = prepare_academic_data(
        groups, courses, cfg, num_terms=horizon, terms_per_year=max(horizon, 1),
        cohort=snapshot.cohort if snapshot.cohort is not None else 2025,
        current_term=snapshot.current_term,
        replacement=dict(replacement),
    )
    c2i = bundle["course_to_id"]
    # Lịch mở: lấy đúng từ snapshot (không lặp theo năm); None/rỗng = không mở.
    offerings = bundle["O"]
    offerings[:, :] = 0
    for rec in snapshot.courses:
        for t in rec.offered_terms or ():
            if 0 <= t < bundle["Ns"]:
                offerings[c2i[rec.id], t] = 1
    for cid, t in snapshot.history.items():  # giữ quy ước preprocessor cho môn đã đỗ
        if 0 <= t < bundle["Ns"]:
            offerings[c2i[cid], t] = 1
    bundle["exclusive_groups"] = [[c2i[c] for c in g if c in c2i] for g in snapshot.exclusive_groups]
    bundle["equivalent_index_groups"] = []
    edges = [(c2i[p], c2i[r.id]) for r in snapshot.courses for p in r.corequisites if p in c2i]
    bundle["coreq_edges"] = edges
    return bundle


def _extract(solver: cp_model.CpSolver, x, bundle) -> Tuple[Tuple[str, int], ...]:
    out = []
    for i in range(bundle["Nc"]):
        if int(bundle["P"][i]) == 1:
            continue
        for t in range(bundle["Ns"]):
            if solver.value(x[i, t]) == 1:
                out.append((bundle["id_to_course"][i], t))
    return tuple(sorted(out, key=lambda a: (a[1], a[0])))


def _diff(baseline: Mapping[str, int], new: Mapping[str, int]) -> Changes:
    removed = tuple(sorted(c for c in baseline if c not in new))
    added = tuple(sorted(c for c in new if c not in baseline))
    moved = tuple(sorted((c, baseline[c], new[c]) for c in baseline if c in new and baseline[c] != new[c]))
    return Changes(removed, added, moved)


# --------------------------------------------------------------------------- preview
@dataclass
class StagedRun:
    outcome: str                      # OK | INFEASIBLE | UNKNOWN | ERROR
    solver_status: Optional[str] = None
    schedule: Optional[Tuple[Tuple[str, int], ...]] = None
    stages: Tuple[StageResult, ...] = ()
    preference_score: Optional[int] = None
    preference_optimal: bool = False
    lexicographic_optimal: bool = False
    reasons: Tuple[str, ...] = ()


def _legacy_expr(model: cp_model.CpModel):
    """Biểu thức mục tiêu legacy đọc lại từ proto (không đổi objective.py)."""
    objective = model.proto.objective
    return sum(
        int(coefficient) * model.get_int_var_from_proto_index(int(variable_index))
        for variable_index, coefficient in zip(objective.vars, objective.coeffs)
    )


def run_stages(model, x, bundle, policy, started, preferred, baseline_map,
               solver_factory=None) -> StagedRun:
    """Giải theo tầng. Không có preferred -> 1 tầng legacy (hành vi mặc định).

    Có preferred: max preference -> min disruption -> min legacy. Tầng OPTIMAL khóa giá trị;
    FEASIBLE dừng với incumbent; UNKNOWN giữ incumbent trước; INFEASIBLE sau khi khóa tối ưu
    từ cùng mô hình cứng = vi phạm bất biến (ERROR); luôn copy assignment ngay khi có witness.
    """
    make_solver = solver_factory or cp_model.CpSolver
    c2i = bundle["course_to_id"]
    legacy = _legacy_expr(model)
    stages_spec: List[Tuple[str, Any, bool]]  # (tên, biểu thức, maximize?)
    if preferred:
        pref = sum(int(w) * 1 * _y(c2i[c], x, bundle) for c, w in preferred.items())
        disrupt = _disruption_expr(x, bundle, baseline_map)
        stages_spec = [("preference", pref, True), ("disruption", disrupt, False), ("legacy", legacy, False)]
    else:
        stages_spec = [("legacy", legacy, False)]

    results: List[StageResult] = []
    best: Optional[Tuple[Tuple[str, int], ...]] = None
    last_name: Optional[str] = None
    all_optimal = True
    pref_value: Optional[int] = None
    pref_opt = False
    for idx, (sname, expr, maximize) in enumerate(stages_spec):
        solver = make_solver()
        remaining = policy.global_time_limit_seconds - (time.monotonic() - started)
        if remaining <= 0:
            all_optimal = False
            break
        solver.parameters.max_time_in_seconds = float(remaining)
        solver.parameters.num_workers = int(policy.workers)
        solver.parameters.random_seed = int(policy.seed)
        if maximize:
            model.maximize(expr)
        else:
            model.minimize(expr)
        code = solver.solve(model)
        stage_status = solver.status_name(code)
        last_name = stage_status
        value = None
        if code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            value = int(round(solver.objective_value))
            best = _extract(solver, x, bundle)  # copy ngay khi có witness
        bound = solver.best_objective_bound if value is not None else None
        results.append(StageResult(sname, stage_status, value, time.monotonic() - started, bound,
                                   code == cp_model.OPTIMAL))
        if code == cp_model.MODEL_INVALID:
            return StagedRun("ERROR", last_name, None, tuple(results), reasons=("MODEL_INVALID",))
        if code == cp_model.INFEASIBLE:
            if idx == 0:
                return StagedRun("INFEASIBLE", last_name, None, tuple(results))
            return StagedRun("ERROR", last_name, None, tuple(results), reasons=("INVARIANT_INFEASIBLE_AFTER_LOCK",))
        if code == cp_model.UNKNOWN:
            all_optimal = False
            if best is None:
                return StagedRun("UNKNOWN", last_name, None, tuple(results))
            break
        if code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return StagedRun("ERROR", last_name, None, tuple(results), reasons=(f"SOLVER_STATUS_{last_name}",))
        if sname == "preference":
            pref_value, pref_opt = value, code == cp_model.OPTIMAL
        if code == cp_model.FEASIBLE:
            all_optimal = False
            break
        if value is None:
            return StagedRun("ERROR", last_name, None, tuple(results), reasons=("MISSING_OBJECTIVE_VALUE",))
        model.add(expr == value)  # khóa tối ưu của tầng này
    if best is None:
        return StagedRun("UNKNOWN", last_name, None, tuple(results))
    return StagedRun("OK", last_name, best, tuple(results), pref_value,
                     pref_opt if preferred else False, bool(preferred) and all_optimal and len(results) == len(stages_spec))


def _y(i, x, bundle):
    return sum(x[i, t] for t in range(bundle["Ns"]))


def _disruption_expr(x, bundle, baseline_map):
    """1 điểm cho mỗi môn baseline tương lai bị bỏ hoặc dời kỳ, 1 cho mỗi môn mới."""
    c2i = bundle["course_to_id"]
    terms = []
    for cid, t in baseline_map.items():
        if cid in c2i and 0 <= t < bundle["Ns"]:
            terms.append(1 - x[c2i[cid], t])
    base_ids = set(baseline_map)
    for i in range(bundle["Nc"]):
        cid = bundle["id_to_course"][i]
        if int(bundle["P"][i]) == 0 and cid not in base_ids:
            terms.append(sum(x[i, t] for t in range(bundle["Ns"])))
    return sum(terms)


def preview_replacement(snapshot: PlanningSnapshot, request: ReplacementRequest,
                        solver_factory=None) -> ReplacementPreview:
    started = time.monotonic()
    data_hash = compute_data_hash(snapshot)
    request_hash = compute_request_hash(request)
    t_base, c_base = baseline_metrics(snapshot)

    active: Tuple[str, ...] = ()

    def make(preview_status: PlanStatus, reason_codes=(), **kw) -> ReplacementPreview:
        return ReplacementPreview(
            preview_id=f"{snapshot.plan_id}:{snapshot.revision}:{request_hash[:12]}",
            baseline_revision=snapshot.revision, data_hash=data_hash, request_hash=request_hash,
            model_version=snapshot.model_version, validator_version=VALIDATOR_VERSION,
            service_version=SERVICE_VERSION, relation_type=RELATION_TYPE,
            status=preview_status, reason_codes=tuple(reason_codes), active_constraints=active,
            metadata_revision=snapshot.metadata_revision,
            assumptions=("SYNTHETIC_METADATA",) if any(m.synthetic for m in snapshot.metadata.values()) else (),
            seed=(request.policy or snapshot.policy).seed, workers=(request.policy or snapshot.policy).workers,
            baseline_finish_term=t_base, baseline_future_credits=c_base, **kw)

    check = validate_request(snapshot, request)
    if not check.ok:
        status = check.status if check.status is not None else PlanStatus.MODEL_ERROR
        return make(status, check.reason_codes)

    policy = request.policy or snapshot.policy
    a, b = request.source_course_id, request.target_course_id
    replacement = dict(current_term=snapshot.current_term, t_base=t_base, c_base=c_base,
                       required=[b], excluded=[a])
    try:
        bundle = build_clean_bundle(snapshot, replacement)
        model, x, y_variables, rules = build_cpsat_academic_model(bundle, policy.effective_mask)
        del y_variables
        active = tuple(rules)
    except Exception as exc:  # lỗi dựng mô hình không phải bằng chứng vô nghiệm
        return make(PlanStatus.MODEL_ERROR, (f"BUILD_ERROR:{type(exc).__name__}",))

    run = run_stages(model, x, bundle, policy, started, request.preferred_courses,
                     dict(snapshot.baseline_assignment), solver_factory=solver_factory)
    name, stages, schedule = run.solver_status, run.stages, run.schedule
    if run.outcome == "INFEASIBLE":
        return make(PlanStatus.INFEASIBLE_UNDER_POLICY, ("NO_SCHEDULE_UNDER_POLICY",),
                    solver_status=name, stages=stages)
    if run.outcome == "UNKNOWN":
        return make(PlanStatus.UNVERIFIED_TIMEOUT, ("TIME_LIMIT_NO_WITNESS",),
                    solver_status=name, stages=stages)
    if run.outcome != "OK":
        return make(PlanStatus.MODEL_ERROR, tuple(run.reasons) or (f"SOLVER_STATUS_{name}",),
                    solver_status=name, stages=stages)
    if schedule is None:
        return make(PlanStatus.MODEL_ERROR, ("MISSING_WITNESS",), solver_status=name, stages=stages)

    ctx = RequestContext(a, b, t_base, c_base, required=(b,), excluded=(a,))
    report = validate_plan(snapshot, schedule, ctx)
    if not report.ok or report.unsupported:
        reasons = tuple(report.codes()) + tuple(u.code for u in report.unsupported)
        return make(PlanStatus.MODEL_ERROR, ("VALIDATOR_REJECTED_WITNESS",) + reasons,
                    solver_status=name, stages=stages, validation=report)
    stage = stages

    new_map = dict(schedule)
    new_finish = max((t + 1 for t in new_map.values()), default=0)
    new_credits = sum(c.credits for c in snapshot.courses if c.id in new_map)
    return make(
        PlanStatus.VERIFIED_NO_DELAY, (), solver_status=name, stages=stage, schedule=schedule,
        preference_score=run.preference_score, preference_optimal=run.preference_optimal,
        lexicographic_optimal=run.lexicographic_optimal,
        new_finish_term=new_finish, finish_delta_terms=new_finish - t_base,
        delay_terms=max(0, new_finish - t_base),
        new_future_credits=new_credits,
        changes=_diff(dict(snapshot.baseline_assignment), new_map), validation=report,
    )


def rank_replacements(snapshot: PlanningSnapshot, source: str, policy=None, limit: int = 5) -> CandidateBatch:
    """Preview từng ứng viên eligible-unverified; chỉ trả về những cái VERIFIED_NO_DELAY, tối đa `limit`."""
    cands: CandidateList = list_candidates(snapshot, source)
    data_hash = compute_data_hash(snapshot)
    verified: List[ReplacementPreview] = []
    skipped: Dict[str, Tuple[str, ...]] = dict(cands.rejected)
    for target in cands.eligible:
        req = ReplacementRequest(source, target, snapshot.revision, data_hash, policy=policy)
        pv = preview_replacement(snapshot, req)
        if pv.status is PlanStatus.VERIFIED_NO_DELAY:
            verified.append(pv)
        else:
            skipped[target] = (pv.status.value,) + pv.reason_codes
    def change_count(preview: ReplacementPreview) -> int:
        changes = preview.changes or Changes()
        return len(changes.removed) + len(changes.added) + len(changes.moved)

    verified.sort(key=lambda preview: (change_count(preview), preview.request_hash))
    return CandidateBatch(source, tuple(verified[:limit]), skipped, verified_count=len(verified))
