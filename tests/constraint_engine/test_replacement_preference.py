"""MTD-05: tầng mục tiêu sở thích (preference -> disruption -> legacy). Dữ liệu GIẢ LẬP."""
import dataclasses

from ortools.sat.python import cp_model

from constraints_engine.replacement_models import (
    CourseRecord, GroupRecord, PlanStatus,
)
from constraints_engine.replacement_service import preview_replacement
from tests.constraint_engine.test_replacement_contract import make_snapshot, meta, request_for


def three_way():
    # Nhóm G cần 3 TC chọn 1 trong A, B, C (đều mở kỳ 1); baseline chọn A.
    courses = (CourseRecord("A", 3, offered_terms=(1,)), CourseRecord("B", 3, offered_terms=(1,)),
               CourseRecord("C", 3, offered_terms=(1,)), CourseRecord("M", 3, offered_terms=(0, 1)))
    groups = (GroupRecord("G", 3, ("A", "B", "C")), GroupRecord("REQ", 3, ("M",), mandatory=("M",)))
    md = {c: meta(c) for c in "ABCM"}
    return make_snapshot(courses=courses, groups=groups, metadata=md)


def test_default_path_single_legacy_stage():
    snap = make_snapshot()
    pv = preview_replacement(snap, request_for(snap))
    assert [s.name for s in pv.stages] == ["legacy"]
    assert pv.preference_score is None and not pv.lexicographic_optimal


def test_preference_stages_and_score():
    snap = three_way()
    pv = preview_replacement(snap, request_for(snap, preferred_courses={"B": 3, "C": 5}))
    assert pv.status is PlanStatus.VERIFIED_NO_DELAY
    assert [s.name for s in pv.stages] == ["preference", "disruption", "legacy"]
    assert pv.preference_score == 3  # B bắt buộc (hard) -> C không thể cùng B
    assert pv.preference_optimal and pv.lexicographic_optimal
    assert pv.schedule is not None
    assert dict(pv.schedule).keys() == {"M", "B"}


def test_weights_do_not_change_feasible_set():
    snap = three_way()
    base = preview_replacement(snap, request_for(snap))
    w = preview_replacement(snap, request_for(snap, preferred_courses={"M": 5}))
    assert base.status is w.status is PlanStatus.VERIFIED_NO_DELAY
    assert base.schedule is not None and w.schedule is not None
    assert dict(base.schedule).keys() == dict(w.schedule).keys()


def test_infeasible_stays_infeasible_with_preference():
    snap = make_snapshot(baseline_assignment=(("M", 0), ("A", 0)),
                         courses=(CourseRecord("A", 3, offered_terms=(0,)),
                                  CourseRecord("B", 3, offered_terms=(1,)),
                                  CourseRecord("M", 3, offered_terms=(0, 1))))
    pv = preview_replacement(snap, request_for(snap, preferred_courses={"B": 5}))
    assert pv.status is PlanStatus.INFEASIBLE_UNDER_POLICY


# ---- mock trạng thái solver
class FakeSolver:
    """Bọc CpSolver thật nhưng ép trạng thái ở lần gọi thứ `fail_at`."""
    calls = 0
    fail_at = 1
    forced = cp_model.UNKNOWN

    def __init__(self):
        self._real = cp_model.CpSolver()
        self.parameters = self._real.parameters
        self._forced = False

    def solve(self, model):
        FakeSolver.calls += 1
        code = self._real.solve(model)
        if FakeSolver.calls == FakeSolver.fail_at:
            self._forced = True
            return FakeSolver.forced
        self._forced = False
        return code

    def status_name(self, c):
        return self._real.status_name(c)

    def value(self, v):
        return self._real.value(v)

    @property
    def objective_value(self):
        return self._real.objective_value

    @property
    def best_objective_bound(self):
        return self._real.best_objective_bound


def run_fake(fail_at, forced):
    FakeSolver.calls, FakeSolver.fail_at, FakeSolver.forced = 0, fail_at, forced
    snap = three_way()
    return preview_replacement(snap, request_for(snap, preferred_courses={"B": 3}), solver_factory=FakeSolver)


def test_unknown_first_stage_is_timeout_not_infeasible():
    pv = run_fake(1, cp_model.UNKNOWN)
    assert pv.status is PlanStatus.UNVERIFIED_TIMEOUT and pv.schedule is None


def test_unknown_later_stage_keeps_incumbent():
    pv = run_fake(2, cp_model.UNKNOWN)
    assert pv.status is PlanStatus.VERIFIED_NO_DELAY and pv.schedule is not None
    assert not pv.lexicographic_optimal


def test_feasible_stage_stops_with_incumbent_not_lexicographic():
    pv = run_fake(1, cp_model.FEASIBLE)
    assert pv.status is PlanStatus.VERIFIED_NO_DELAY and not pv.lexicographic_optimal
    assert len(pv.stages) == 1


def test_model_invalid_is_model_error():
    pv = run_fake(1, cp_model.MODEL_INVALID)
    assert pv.status is PlanStatus.MODEL_ERROR and "MODEL_INVALID" in pv.reason_codes


def test_infeasible_after_lock_is_invariant_failure():
    pv = run_fake(2, cp_model.INFEASIBLE)
    assert pv.status is PlanStatus.MODEL_ERROR and "INVARIANT_INFEASIBLE_AFTER_LOCK" in pv.reason_codes


def test_global_budget_exhausted_returns_incumbent_or_timeout():
    snap = three_way()
    pol = dataclasses.replace(snap.policy, global_time_limit_seconds=1e-9)
    snap = dataclasses.replace(snap, policy=pol)
    pv = preview_replacement(snap, request_for(snap, preferred_courses={"B": 3}))
    assert pv.status is PlanStatus.UNVERIFIED_TIMEOUT
