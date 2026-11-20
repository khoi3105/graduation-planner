"""Test MTD-01 (contract/validation) và MTD-02 (validator độc lập). Metadata ở đây là GIẢ LẬP."""
import dataclasses

import pytest

from constraints_engine.replacement_models import (
    CourseMetadata, CourseRecord, GroupRecord, PlanStatus, PlanningSnapshot, Policy,
    ReplacementRequest, baseline_metrics, compute_data_hash, list_candidates,
    validate_request, validate_snapshot,
)
from constraints_engine.solution_validator import context_from_baseline, validate_plan

REV = "synthetic-r1"


def meta(cid, **kw):
    base = dict(course_id=cid, domains=("AI",), level="UG", learning_mode="LEC",
                source="SYNTHETIC", reviewer="fixture", revision=REV, approved=True, synthetic=True)
    base.update(kw)
    return CourseMetadata(**base)


def make_snapshot(**over):
    # Nhóm tự chọn G cần 3 TC: A (baseline kỳ 1) hoặc B (mở kỳ 1); horizon 2.
    courses = (
        CourseRecord("A", 3, offered_terms=(1,)),
        CourseRecord("B", 3, offered_terms=(1,)),
        CourseRecord("M", 3, offered_terms=(0, 1)),
    )
    groups = (GroupRecord("G", 3, ("A", "B")), GroupRecord("REQ", 3, ("M",), mandatory=("M",)))
    kw = dict(
        plan_id="p", revision=7, horizon=2, current_term=0, courses=courses, groups=groups,
        history={}, baseline_assignment=(("M", 0), ("A", 1)),
        metadata={"A": meta("A"), "B": meta("B"), "M": meta("M")}, metadata_revision=REV,
    )
    kw.update(over)
    return PlanningSnapshot(**kw)


def request_for(snap, **over):
    kw = dict(source_course_id="A", target_course_id="B",
              expected_baseline_revision=snap.revision,
              expected_data_hash=compute_data_hash(snap))
    kw.update(over)
    return ReplacementRequest(**kw)


def codes(snap, **over):
    return validate_request(snap, request_for(snap, **over)).reason_codes


# ------------------------------------------------------------------ MTD-01
def test_valid_request_passes():
    snap = make_snapshot()
    assert validate_request(snap, request_for(snap)).ok


def test_hash_is_stable_and_sensitive():
    s1, s2 = make_snapshot(), make_snapshot()
    assert compute_data_hash(s1) == compute_data_hash(s2)
    assert compute_data_hash(s1) != compute_data_hash(make_snapshot(pins={"A": 1}))


@pytest.mark.parametrize("over,code", [
    (dict(target_course_id="A"), "SOURCE_EQUALS_TARGET"),
    (dict(target_course_id="Z"), "UNKNOWN_TARGET_COURSE"),
    (dict(expected_baseline_revision=1), "STALE_BASELINE_REVISION"),
    (dict(expected_data_hash="x"), "STALE_DATA_HASH"),
    (dict(preferred_courses={"B": True}), "PREFERENCE_WEIGHT_INVALID"),
    (dict(preferred_courses={"B": 6}), "PREFERENCE_WEIGHT_INVALID"),
    (dict(preferred_courses={"B": 2.0}), "PREFERENCE_WEIGHT_INVALID"),
    (dict(preferred_courses={"Q": 2}), "PREFERENCE_UNKNOWN_COURSE"),
])
def test_request_rejections(over, code):
    snap = make_snapshot()
    result = validate_request(snap, request_for(snap, **over))
    assert not result.ok and code in result.reason_codes


def test_target_in_baseline_or_passed_rejected():
    snap = make_snapshot(baseline_assignment=(("M", 0), ("A", 1), ("B", 0)))
    assert "TARGET_ALREADY_IN_BASELINE" in codes(snap)
    snap = make_snapshot(history={"B": 0}, current_term=1, baseline_assignment=(("A", 1),))
    assert "TARGET_ALREADY_PASSED" in codes(snap)


def test_source_pinned_requires_pin_change_not_autounpin():
    snap = make_snapshot(pins={"A": 1})
    result = validate_request(snap, request_for(snap))
    assert result.status is PlanStatus.INVALID_REQUEST and "PIN_CHANGE_REQUIRED" in result.reason_codes
    assert snap.pins == {"A": 1}


def test_required_source_or_target_rejected():
    snap = make_snapshot(baseline_assignment=(("A", 1),))
    assert "SOURCE_IS_REQUIRED" in codes(snap, source_course_id="M", target_course_id="B") \
        or "SOURCE_NOT_IN_FUTURE_BASELINE" in codes(snap, source_course_id="M", target_course_id="B")
    snap = make_snapshot()
    assert "TARGET_IS_REQUIRED" in codes(snap, target_course_id="M")


def test_metadata_mismatch_not_equivalent():
    snap = make_snapshot(metadata={"A": meta("A"), "B": meta("B", level="PG"), "M": meta("M")})
    assert "LEVEL_MISMATCH" in codes(snap)
    snap = make_snapshot(metadata={"A": meta("A"), "B": meta("B", learning_mode="LAB"), "M": meta("M")})
    assert "MODE_MISMATCH" in codes(snap)
    snap = make_snapshot(metadata={"A": meta("A"), "B": meta("B", domains=("DB",)), "M": meta("M")})
    assert "NO_COMMON_DOMAIN" in codes(snap)


def test_missing_or_unapproved_metadata_is_insufficient_data():
    snap = make_snapshot(metadata={"A": meta("A")})
    r = validate_request(snap, request_for(snap))
    assert r.status is PlanStatus.INSUFFICIENT_DATA and "TARGET_METADATA_MISSING" in r.reason_codes
    snap = make_snapshot(metadata={"A": meta("A"), "B": meta("B", approved=False)})
    assert "TARGET_METADATA_NOT_APPROVED" in codes(snap)
    snap = make_snapshot(metadata={"A": meta("A"), "B": meta("B", revision="old")})
    assert "TARGET_METADATA_NOT_APPROVED" in codes(snap)


def test_credit_mismatch_rejected():
    courses = (CourseRecord("A", 3, offered_terms=(1,)), CourseRecord("B", 2, offered_terms=(1,)),
               CourseRecord("M", 3, offered_terms=(0,)))
    snap = make_snapshot(courses=courses)
    assert "CREDITS_DIFFER_OR_NONPOSITIVE" in codes(snap)


@pytest.mark.parametrize("policy_kw,code", [
    (dict(scope="BATCH"), "SCOPE_NOT_SUPPORTED"),
    (dict(preserve_deadline=False), "DEADLINE_RELAXATION_NOT_SUPPORTED"),
    (dict(allow_extra_future_credits=True), "EXTRA_CREDITS_NOT_SUPPORTED"),
    (dict(effective_mask=0b1), "MASK_MISSING_REQUIRED_RULES"),
    (dict(effective_mask=0b1111111111), "MASK_BITS_NOT_SUPPORTED"),
    (dict(unsupported_features=("equivalence",)), "FEATURE_EQUIVALENCE_NOT_SUPPORTED"),
])
def test_unsupported_policy_never_silently_disabled(policy_kw, code):
    snap = make_snapshot(policy=Policy(**policy_kw))
    r = validate_request(snap, request_for(snap))
    assert not r.ok and code in r.reason_codes
    if code != "MASK_MISSING_REQUIRED_RULES" or True:
        assert r.status in (PlanStatus.UNSUPPORTED_POLICY, PlanStatus.INVALID_REQUEST)


def test_history_must_precede_current_term():
    snap = make_snapshot(history={"M": 0}, current_term=1, baseline_assignment=(("A", 1),))
    assert not validate_snapshot(snap)
    bad = dataclasses.replace(snap, history={"M": 1})  # term == current_term: không phải quá khứ
    assert any(i.code == "HISTORY_TERM_NOT_PAST" for i in validate_snapshot(bad))
    bad = dataclasses.replace(bad, history={"M": None})
    assert any(i.code == "HISTORY_TERM_MISSING" for i in validate_snapshot(bad))


def test_baseline_metrics_uses_future_only():
    # M đã đỗ ở kỳ 4; không còn môn tương lai -> T_base = 0, C_base = 0.
    snap = make_snapshot(history={"M": 4}, current_term=5, horizon=8,
                         baseline_assignment=(), groups=(GroupRecord("REQ", 3, ("M",), mandatory=("M",)),))
    assert baseline_metrics(snap) == (0, 0)
    assert baseline_metrics(make_snapshot()) == (2, 6)


def test_list_candidates_flags_unverified():
    snap = make_snapshot()
    cl = list_candidates(snap, "A")
    assert cl.eligible == ("B",) and cl.verified is False
    assert "M" in cl.rejected


# ------------------------------------------------------------------ MTD-02
GOOD = (("M", 0), ("B", 1))


def vp(snap, assignment=GOOD, **kw):
    rc = context_from_baseline(snap, "A", "B")
    return validate_plan(snap, assignment, rc if kw.pop("ctx", True) else None)


def test_valid_replacement_plan_passes():
    r = vp(make_snapshot())
    assert r.ok, r.errors


@pytest.mark.parametrize("assignment,code", [
    ((("B", 1),), "MANDATORY_MISSING"),                        # thiếu bắt buộc
    ((("M", 0), ("B", 0)), "NOT_OFFERED"),                     # sai kỳ mở
    ((("M", 0), ("A", 1), ("B", 1)), "SOURCE_STILL_PRESENT"),
    ((("M", 0), ("B", 1), ("B", 1)), "DUPLICATE_COURSE"),      # đếm đôi
    ((("M", 0), ("B", 1), ("Z", 1)), "UNKNOWN_COURSE"),
    ((("M", 0),), "TARGET_MISSING"),
    ((("M", 0), ("B", 2)), "TERM_OUT_OF_HORIZON"),
])
def test_mutations_detected(assignment, code):
    assert code in vp(make_snapshot(), assignment).codes()


def test_deadline_and_budget_detected():
    courses = (CourseRecord("A", 3, offered_terms=(0, 1)), CourseRecord("B", 3, offered_terms=(0, 1, 2)),
               CourseRecord("M", 3, offered_terms=(0, 1, 2)))
    snap = make_snapshot(courses=courses, horizon=3)
    codes_ = vp(snap, (("M", 0), ("B", 2))).codes()
    assert "DEADLINE_EXCEEDED" in codes_
    extra = (("M", 0), ("B", 1), ("A", 0))
    assert "FUTURE_CREDIT_BUDGET_EXCEEDED" in vp(snap, extra).codes()


def test_pin_lost_detected():
    snap = make_snapshot(pins={"M": 0})
    assert "PIN_VIOLATED" in vp(snap, (("B", 1), ("M", 1))).codes()


def test_past_and_relearn_detected():
    snap = make_snapshot(history={"M": 0}, current_term=1, baseline_assignment=(("A", 1),),
                         groups=(GroupRecord("G", 3, ("A", "B")),))
    assert "COURSE_IN_PAST" in vp(snap, (("B", 0),)).codes()
    assert "RELEARN_PASSED_COURSE" in vp(snap, (("M", 1), ("B", 1))).codes()


def test_history_not_double_counted_for_groups():
    # M đỗ ở lịch sử, không xếp lại; nhóm REQ vẫn đạt, không báo thiếu.
    snap = make_snapshot(history={"M": 0}, current_term=1, baseline_assignment=(("A", 1),))
    assert vp(snap, (("B", 1),)).ok


def test_credit_ceiling_and_prerequisite():
    courses = (CourseRecord("A", 3, offered_terms=(1,)), CourseRecord("B", 3, offered_terms=(1,), prerequisites=("M",)),
               CourseRecord("M", 3, offered_terms=(0, 1)))
    snap = make_snapshot(courses=courses)
    assert "PREREQUISITE_VIOLATED" in vp(snap, (("M", 1), ("B", 1))).codes()
    snap = make_snapshot(policy=Policy(max_credits_per_term=3))
    assert "CREDIT_CEILING_EXCEEDED" in vp(snap, (("M", 1), ("B", 1)), ctx=False).codes()


def test_group_with_no_candidates_not_skipped():
    groups = (GroupRecord("EMPTY", 3, ()),) + make_snapshot().groups
    snap = make_snapshot(groups=groups)
    assert "GROUP_CREDITS_SHORT" in vp(snap).codes()


def test_exclusive_violation_and_unsupported_mask():
    snap = make_snapshot(exclusive_groups=(("M", "B"),), policy=Policy(effective_mask=0b111111))
    assert "EXCLUSIVE_VIOLATED" in vp(snap).codes()
    snap = make_snapshot(policy=Policy(effective_mask=0b11111 | 1 << 8))
    r = vp(snap)
    assert not r.ok and r.unsupported  # không skip im lặng


def test_validator_does_not_mutate_snapshot():
    snap = make_snapshot()
    before = compute_data_hash(snap)
    vp(snap)
    assert compute_data_hash(snap) == before
