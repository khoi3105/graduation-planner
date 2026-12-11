"""MTD-04: service preview -> solver -> validator. Metadata GIẢ LẬP."""
import copy

from constraints_engine.replacement_models import (
    CourseRecord, PlanStatus, Policy, compute_data_hash,
)
from constraints_engine.replacement_service import preview_replacement, rank_replacements
from tests.constraint_engine.test_replacement_contract import make_snapshot, request_for


def test_verified_swap_end_to_end():
    snap = make_snapshot()
    pv = preview_replacement(snap, request_for(snap))
    assert pv.status is PlanStatus.VERIFIED_NO_DELAY, (pv.status, pv.reason_codes)
    assert pv.schedule is not None
    assert pv.changes is not None
    assert pv.validation is not None
    assert dict(pv.schedule).keys() == {"M", "B"}
    assert pv.changes.removed == ("A",) and pv.changes.added == ("B",)
    assert pv.delay_terms == 0 and pv.new_future_credits == pv.baseline_future_credits == 6
    assert pv.validation.ok and pv.relaxations == ()


def test_invalid_request_short_circuits():
    snap = make_snapshot()
    pv = preview_replacement(snap, request_for(snap, expected_baseline_revision=1))
    assert pv.status is PlanStatus.INVALID_REQUEST and pv.schedule is None


def test_infeasible_when_target_opens_after_deadline():
    # B chỉ mở kỳ 1, baseline A ở kỳ 0 -> T_base = 1 => B (kỳ 1) vượt hạn chót.
    snap = make_snapshot(baseline_assignment=(("M", 0), ("A", 0)),
                         courses=(CourseRecord("A", 3, offered_terms=(0,)),
                                  CourseRecord("B", 3, offered_terms=(1,)),
                                  CourseRecord("M", 3, offered_terms=(0, 1))))
    pv = preview_replacement(snap, request_for(snap))
    assert pv.status is PlanStatus.INFEASIBLE_UNDER_POLICY and pv.schedule is None


def test_no_mutation_and_repeatable():
    snap = make_snapshot()
    req = request_for(snap)
    before, h = copy.deepcopy(snap), compute_data_hash(snap)
    p1 = preview_replacement(snap, req)
    p2 = preview_replacement(snap, req)
    assert snap == before and compute_data_hash(snap) == h
    assert p1.schedule is not None and p2.schedule is not None
    assert p1.schedule == p2.schedule and p1.status == p2.status


def test_unsupported_policy_not_solved():
    snap = make_snapshot()
    req = request_for(snap, policy=Policy(allow_extra_future_credits=True))
    pv = preview_replacement(snap, req)
    assert pv.status is PlanStatus.UNSUPPORTED_POLICY and pv.solver_status is None


def test_pinned_other_course_respected():
    snap = make_snapshot(pins={"M": 0})
    pv = preview_replacement(snap, request_for(snap))
    assert pv.status is PlanStatus.VERIFIED_NO_DELAY
    assert pv.schedule is not None
    assert dict(pv.schedule)["M"] == 0


def test_history_not_in_schedule():
    snap = make_snapshot(history={"M": 0}, current_term=1, baseline_assignment=(("A", 1),))
    pv = preview_replacement(snap, request_for(snap))
    assert pv.status is PlanStatus.VERIFIED_NO_DELAY, (pv.status, pv.reason_codes)
    assert pv.schedule is not None
    assert dict(pv.schedule) == {"B": 1}


def test_rank_replacements_lists_verified_only():
    snap = make_snapshot()
    batch = rank_replacements(snap, "A")
    assert len(batch.previews) == 1
    preview = batch.previews[0]
    assert preview.changes is not None
    assert preview.changes.added == ("B",)
    assert "M" in batch.skipped  # M là môn bắt buộc, bị loại ở bước điều kiện cặp


def test_preview_carries_evidence_fields():
    snap = make_snapshot()
    pv = preview_replacement(snap, request_for(snap))
    assert any(r.startswith("DEADLINE") for r in pv.active_constraints)
    assert any(r.startswith("BUDGET") for r in pv.active_constraints)
    assert "SYNTHETIC_METADATA" in pv.assumptions and pv.scope == "TERM_LEVEL"
    assert pv.metadata_revision == snap.metadata_revision and pv.workers == 1
    assert pv.stages[0].optimal in (True, False) and pv.stages[0].bound is not None
