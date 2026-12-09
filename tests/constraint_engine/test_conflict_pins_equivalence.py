"""Checks for the Conflict Analysis Layer, pinned courses and equivalent courses."""

import pytest

from constraints_engine.conflict_analyzer import (
    PHASE_BOTH,
    PHASE_POST_SOLVE,
    PHASE_PRE_CHECK,
    fast_pre_check,
    validate_pinned_courses,
)
from constraints_engine.flags import ConstraintBit
from constraints_engine.preprocessor import (
    apply_equivalent_credit_transfer,
    load_equivalent_courses,
    load_raw_mvp_data,
    prepare_academic_data,
)
from constraints_engine.solver import DiagnosticReport, RootCauseType, SolverOutput
from curriculum.schema import Course, EquivalentGroup, Group, SolverConfig
from tests.constraint_engine.support import solve_sample

SOLVED = {"OPTIMAL", "FEASIBLE"}


def _config(max_credits=6, max_terms=2, **extra):
    return SolverConfig(min_credits_per_term=0, max_credits_per_term=max_credits,
                        max_terms=max_terms, **extra)


def _bundle(groups, courses, config):
    return prepare_academic_data(groups=groups, courses=courses, config=config,
                                 num_terms=config.max_terms)


def _terms(output):
    return {
        course.course_id: term.term
        for term in output.schedule
        for course in term.courses
    }


def _diagnostic_report(output: SolverOutput) -> DiagnosticReport:
    report = output.diagnostic_report
    assert isinstance(report, DiagnosticReport)
    return report


def _chain(length, terms=((1, 2025), (2, 2025))):
    """Required courses C1 -> C2 -> ... where each one needs the previous one."""
    ids = [f"C{k}" for k in range(1, length + 1)]
    group = Group("G_BB", "Required", 3 * length, ids)
    courses = [
        Course(cid, cid, 3, ids[k - 1:k] if k else [], list(terms), "Bắt buộc", group)
        for k, cid in enumerate(ids)
    ]
    return [group], courses


def _independent_pair(terms=((1, 2025), (2, 2025))):
    """Two required courses without prerequisites."""
    group = Group("G_BB", "Required", 6, ["A", "B"])
    courses = [
        Course(cid, cid, 3, [], list(terms), "Bắt buộc", group) for cid in ("A", "B")
    ]
    return [group], courses


def _electives():
    """Pick 6 of 9 elective credits; E1 and E2 are declared equivalent."""
    group = Group("G_TC", "Elective", 6, ["E1", "E2", "E3"])
    courses = [
        Course(cid, cid, 3, [], [(1, 2025)], "Tự chọn", group)
        for cid in ("E1", "E2", "E3")
    ]
    equivalent = EquivalentGroup("EQ_TEST", "E1 or E2", "G_TC", 3, ["E1", "E2"])
    return [group], courses, equivalent


# --- Pinned courses ---------------------------------------------------------

def test_validate_pinned_courses_accepts_an_open_term():
    _, courses = _independent_pair()

    assert validate_pinned_courses({"B": 2}, courses, num_terms=2) == (True, [])


@pytest.mark.parametrize(
    ("pins", "completed", "expected"),
    [
        ({"NOPE": 1}, [], "không tồn tại"),
        ({"A": 9}, [], "nằm ngoài khoảng"),
        ({"A": True}, [], "phải là số nguyên"),
        ({"A": 1}, ["A"], "đã hoàn thành"),
        ({"C2": 1}, [], "KHÔNG mở lớp"),
    ],
)
def test_validate_pinned_courses_reports_each_invalid_pin(pins, completed, expected):
    _, pair = _independent_pair()
    _, chain = _chain(2, terms=((2, 2025),))

    valid, errors = validate_pinned_courses(pins, pair + chain,
                                            completed_courses=completed, num_terms=2)

    assert not valid
    assert len(errors) == 1
    assert expected in errors[0]


def test_pinned_course_is_scheduled_in_the_pinned_term():
    groups, courses = _independent_pair()

    free = solve_sample(groups, courses, _config())
    pinned = solve_sample(groups, courses, _config(pinned_courses={"B": 2}))

    assert _terms(free) == {"A": 1, "B": 1}
    assert pinned.status in SOLVED
    assert _terms(pinned) == {"A": 1, "B": 2}


def test_invalid_pin_is_rejected_before_the_solver_runs():
    groups, courses = _chain(2)
    courses[1].terms_offered = [(2, 2025)]

    output = solve_sample(groups, courses, _config(pinned_courses={"C2": 1}))
    report = _diagnostic_report(output)

    assert output.status == "INFEASIBLE"
    assert report is not None
    assert report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT
    assert report.solver_skipped
    assert report.phase == PHASE_PRE_CHECK
    assert output.schedule == []


def test_pin_breaking_a_prerequisite_is_diagnosed_and_rescued():
    groups, courses = _chain(2)
    config = _config(pinned_courses={"C1": 2, "C2": 2})

    output = solve_sample(groups, courses, config, auto_fallback=True)
    report = _diagnostic_report(output)

    assert output.status == "INFEASIBLE"
    assert report is not None
    assert report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT
    assert not report.solver_skipped
    assert report.phase == PHASE_POST_SOLVE
    assert report.fallback_output is not None
    assert report.fallback_output.status in SOLVED
    assert _terms(output) == {"C1": 1, "C2": 2}


# --- Conflict Analysis Layer: fast pre-check --------------------------------

def test_pre_check_passes_a_feasible_problem():
    groups, courses = _chain(3)

    assert fast_pre_check(_bundle(groups, courses, _config(max_credits=9, max_terms=3))) is None


def test_pre_check_detects_credit_capacity_overflow():
    groups, courses = _independent_pair()

    report = fast_pre_check(_bundle(groups, courses, _config(max_credits=2)))

    assert report is not None
    assert report.is_infeasible
    assert report.root_cause_type == RootCauseType.CAPACITY_OVERFLOW
    assert report.solver_skipped
    assert report.fallback_output is None
    assert any("Độ hụt: 2 TC" in line for line in report.culprits)


def test_pre_check_detects_required_courses_overloading_their_only_term():
    groups, courses = _independent_pair(terms=((1, 2025),))

    report = fast_pre_check(_bundle(groups, courses, _config(max_credits=4)))

    assert report is not None
    assert report.root_cause_type == RootCauseType.OFFERING_CONFLICT
    assert any("Kỳ 1" in line and "6 TC" in line for line in report.culprits)


def test_pre_check_detects_prerequisite_chain_longer_than_horizon():
    groups, courses = _chain(3)

    report = fast_pre_check(_bundle(groups, courses, _config(max_credits=9)))

    assert report is not None
    assert report.root_cause_type == RootCauseType.HORIZON_TOO_SHORT
    assert any("C1 -> [C2] C2 -> [C3] C3" in line for line in report.culprits)


def test_pre_check_skips_checks_whose_constraints_are_disabled():
    groups, courses = _independent_pair()
    bundle = _bundle(groups, courses, _config(max_credits=2))
    mask = ConstraintBit.ALL_STRICT & ~ConstraintBit.CREDIT_LOAD_LIMITS

    assert fast_pre_check(bundle, constraint_mask=mask) is None


def test_solver_returns_pre_check_report_without_solving():
    groups, courses = _independent_pair()

    output = solve_sample(groups, courses, _config(max_credits=2), pre_check=True)
    report = _diagnostic_report(output)

    assert output.status == "INFEASIBLE"
    assert report is not None
    assert report.root_cause_type == RootCauseType.CAPACITY_OVERFLOW
    assert report.solver_skipped
    assert output.error_message is not None
    assert "DUNG LƯỢNG TÍN CHỈ KHÔNG ĐỦ" in output.error_message


def test_auto_fallback_merges_pre_check_findings_into_the_diagnosis():
    groups, courses = _independent_pair()

    output = solve_sample(groups, courses, _config(max_credits=2), auto_fallback=True)
    report = _diagnostic_report(output)

    assert output.status == "INFEASIBLE"
    assert report is not None
    assert report.phase == PHASE_BOTH
    assert report.pre_check_findings
    assert not report.solver_skipped


# --- Equivalent courses -----------------------------------------------------

def test_equivalent_catalogue_is_well_formed():
    groups, courses = load_raw_mvp_data()
    group_ids = {group.id for group in groups}
    catalogue = {course.id for course in courses}

    equivalents = load_equivalent_courses()

    assert len(equivalents) == 140
    assert len({eq.equivalent_id for eq in equivalents}) == len(equivalents)
    for eq in equivalents:
        assert len(set(eq.courses)) == len(eq.courses) >= 2, eq.equivalent_id
        assert eq.credits > 0, eq.equivalent_id
        assert eq.target_group is None or eq.target_group in group_ids, eq.equivalent_id
        # The official list only maps old codes to new ones: two courses of the
        # current curriculum must never be declared interchangeable.
        assert len(catalogue & set(eq.courses)) <= 1, eq.equivalent_id


def test_equivalent_catalogue_matches_official_rows():
    by_id = {eq.equivalent_id: eq for eq in load_equivalent_courses()}

    assert by_id["EQ_008"].courses == ["MTH00005", "MTH00003", "TTH026"]
    assert by_id["EQ_036"].courses == ["CSC14003", "CTT303"]
    assert by_id["EQ_052"].courses == ["CSC15001", "CSC11101", "CTT621"]
    assert by_id["EQ_141"].courses == ["CSC16109", "CTT481"]
    assert "EQ_013" not in by_id


def test_equivalent_group_without_target_uses_the_group_of_its_catalogue_course():
    groups, courses, _ = _electives()
    auto = EquivalentGroup("EQ_AUTO", "auto", None, 3, ["E1", "E2"])

    bundle = _bundle(groups, courses,
                     _config(max_credits=9, max_terms=1, equivalent_groups=[auto]))

    assert [eq["target_group"] for eq in bundle["equivalent_index_groups"]] == ["G_TC"]


def test_at_most_one_course_of_an_equivalent_group_is_selected():
    groups, courses, equivalent = _electives()

    output = solve_sample(groups, courses,
                          _config(max_credits=9, max_terms=1, equivalent_groups=[equivalent]))
    selected = set(_terms(output))

    assert output.status in SOLVED
    assert "E3" in selected
    assert len(selected & {"E1", "E2"}) == 1


def test_pinning_two_equivalent_courses_is_rejected():
    groups, courses, equivalent = _electives()
    config = _config(max_credits=9, max_terms=1, equivalent_groups=[equivalent],
                     pinned_courses={"E1": 1, "E2": 1})

    report = _diagnostic_report(solve_sample(groups, courses, config))

    assert report is not None
    assert report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT
    assert any("EQ_TEST" in line for line in report.culprits)


def test_pinning_a_course_whose_equivalent_is_already_passed_is_rejected():
    groups, courses, equivalent = _electives()
    config = _config(max_credits=9, max_terms=1, equivalent_groups=[equivalent],
                     completed_courses=["E1"], pinned_courses={"E2": 1})

    report = _diagnostic_report(solve_sample(groups, courses, config))

    assert report is not None
    assert report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT
    assert any("[E1]" in line and "đã hoàn thành" in line for line in report.culprits)


def test_equivalent_group_with_unknown_target_is_ignored_with_a_warning():
    groups, courses, _ = _electives()
    unknown = EquivalentGroup("EQ_BAD", "bad", "NO_SUCH_GROUP", 3, ["E1", "E2"])

    bundle = _bundle(groups, courses,
                     _config(max_credits=9, max_terms=1, equivalent_groups=[unknown]))

    assert bundle["equivalent_index_groups"] == []
    assert any("NO_SUCH_GROUP" in note for note in bundle["equivalent_notes"])


def test_credit_transfer_picks_the_catalogue_course_for_a_passed_old_code():
    equivalent = EquivalentGroup("EQ_OLD", "old code", "G_BB", 3, ["C1", "OLD001"])
    groups, courses = _chain(2)
    bundle = _bundle(groups, courses, _config())

    extra, notes = apply_equivalent_credit_transfer(
        [equivalent], ["OLD001"], bundle["course_to_id"], bundle["M_must"])

    assert extra == ["C1"]
    assert "OLD001" in notes[0]


def test_passed_old_code_counts_as_its_equivalent_required_course():
    equivalent = EquivalentGroup("EQ_OLD", "old code", "G_BB", 3, ["C1", "OLD001"])
    groups, courses = _chain(2)
    config = _config(equivalent_groups=[equivalent], completed_courses=["OLD001"])

    bundle = _bundle(groups, list(courses), config)
    output = solve_sample(groups, list(courses), config)

    assert "OLD001" not in bundle["course_to_id"]
    assert bundle["P"][bundle["course_to_id"]["C1"]] == 1
    assert output.status in SOLVED
    assert set(_terms(output)) == {"C1", "C2"}


@pytest.mark.parametrize(
    ("old_code", "current_code"),
    [("MTH00003", "MTH00005"), ("TTH026", "MTH00005"), ("CTT303", "CSC14003")],
)
def test_passed_old_code_counts_as_the_current_course_in_the_real_curriculum(
        old_code, current_code):
    groups, courses = load_raw_mvp_data()
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=24, max_terms=12,
                          completed_courses=[old_code],
                          equivalent_groups=load_equivalent_courses())

    bundle = prepare_academic_data(groups=groups, courses=courses, config=config)

    assert old_code not in bundle["course_to_id"]
    assert bundle["P"][bundle["course_to_id"][current_code]] == 1
    assert any(old_code in note for note in bundle["equivalent_notes"])


def test_real_curriculum_stays_solvable_with_the_official_equivalences():
    groups, courses = load_raw_mvp_data()
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=24, max_terms=12,
                          completed_courses=["MTH00003"],
                          equivalent_groups=load_equivalent_courses())

    output = solve_sample(groups, courses, config, mask="11111111")

    assert output.status in SOLVED
