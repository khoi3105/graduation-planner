"""Regression tests verifying Bit 8 (COHORT_SCHEDULE) enforcement inside _diagnose_pinned_courses (TASK-02)."""

from constraints_engine.conflict_analyzer import ConflictAnalysisLayer
from constraints_engine.flags import ConstraintBit
from constraints_engine.solver import RootCauseType, solve_academic_plan
from curriculum.schema import Course, Group, SolverConfig


def _mid_program_fixture(
    courses_spec,
    *,
    max_credits: int = 6,
    max_terms: int = 6,
    completed=None,
    pins=None,
):
    """
    Build a mid-program fixture (DONE1 completed at Term 3 -> current_term = 3).
    Unfinished courses use cohort 2025 while DONE1 uses 2026 so max_cohort=2026
    gives earliest_base_term >= 3 when unfinished courses are offered in terms (1..3, 2025).
    """
    completed = dict(completed or {"DONE1": 3})
    total_credits = sum(spec["credits"] for spec in courses_spec) + 3
    grp = Group("G_BB", "Core", total_credits, ["DONE1"] + [s["id"] for s in courses_spec])
    courses = [
        Course("DONE1", "Done", 3, [], [(1, 2026)], "Bắt buộc", grp),
    ]
    for spec in courses_spec:
        courses.append(
            Course(
                spec["id"],
                spec["id"],
                spec["credits"],
                list(spec.get("prereqs", [])),
                list(spec.get("terms_offered", [(1, 2025), (2, 2025), (3, 2025)])),
                "Bắt buộc",
                grp,
            )
        )
    cfg = SolverConfig(
        min_credits_per_term=0,
        max_credits_per_term=max_credits,
        max_terms=max_terms,
        completed_courses=list(completed),
        pinned_courses=dict(pins or {}),
    )
    return [grp], courses, cfg, completed


def test_diagnose_pinned_courses_does_not_stuff_unfinished_courses_into_past_terms():
    """
    With current_term=3, num_terms=5, C_max=6 (future capacity = 12 TC) and 24 TC of
    unfinished mandatory courses, removing pins is still INFEASIBLE because uncompleted
    courses cannot be scheduled in t < current_term. Under the old ALL_STRICT mask (Bit 8 off),
    the solver stuffed all 24 TC into past terms 1..3 and misdiagnosed a pin conflict.
    """
    specs = [{"id": f"U{k}", "credits": 6} for k in range(1, 5)]
    groups, courses, cfg, completed = _mid_program_fixture(
        specs, max_credits=6, max_terms=5, pins={"U1": 4, "U2": 4}
    )

    layer = ConflictAnalysisLayer(num_workers=1, time_limit_per_trial=6.0)
    report = layer._diagnose_pinned_courses(
        groups=groups,
        courses=courses,
        config=cfg,
        num_terms=5,
        terms_per_year=3,
        completed_courses=completed,
        cohort=2025,
    )

    assert report is None


def test_diagnose_pinned_courses_rescue_schedules_uncompleted_only_in_future_terms():
    """
    When removing conflicting pins produces a genuine rescue for a mid-program student
    (current_term=3), every uncompleted course in the rescue schedule must be at term > 3.
    """
    specs = [
        {"id": "C1", "credits": 3},
        {"id": "C2", "credits": 3, "prereqs": ["C1"]},
        {"id": "C3", "credits": 3},
    ]
    groups, courses, cfg, completed = _mid_program_fixture(
        specs, max_credits=6, max_terms=6, pins={"C1": 5, "C2": 5}
    )

    layer = ConflictAnalysisLayer(num_workers=1, time_limit_per_trial=6.0)
    report = layer._diagnose_pinned_courses(
        groups=groups,
        courses=courses,
        config=cfg,
        num_terms=6,
        terms_per_year=3,
        completed_courses=completed,
        cohort=2025,
    )

    assert report is not None
    assert report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT
    assert report.fallback_output is not None
    assert report.fallback_output.status in ("OPTIMAL", "FEASIBLE")

    for ts in report.fallback_output.schedule:
        for sc in ts.courses:
            if sc.course_id not in completed:
                assert ts.term > 3, (
                    f"Uncompleted course {sc.course_id} illegally placed in past Term {ts.term}"
                )


def test_diagnose_pinned_courses_first_term_student_unchanged():
    """current_term == 0 makes Bit 8's past-term block a no-op; pin diagnosis works identically."""
    grp = Group("G_BB", "Core", 6, ["C1", "C2"])
    courses = [
        Course("C1", "C1", 3, [], [(1, 2025), (2, 2025)], "Bắt buộc", grp),
        Course("C2", "C2", 3, ["C1"], [(1, 2025), (2, 2025)], "Bắt buộc", grp),
    ]
    cfg = SolverConfig(
        min_credits_per_term=0,
        max_credits_per_term=6,
        max_terms=2,
        completed_courses=[],
        pinned_courses={"C1": 2, "C2": 2},
    )

    out = solve_academic_plan(
        groups=[grp],
        courses=courses,
        config=cfg,
        num_terms=2,
        terms_per_year=3,
        constraint_mask=ConstraintBit.ALL_STRICT_WITH_COHORT,
        auto_fallback=True,
        num_workers=1,
    )

    assert out.diagnostic_report is not None
    assert out.diagnostic_report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT
    assert out.diagnostic_report.fallback_output is not None
    assert out.diagnostic_report.fallback_output.status in ("OPTIMAL", "FEASIBLE")


def test_past_term_unoffered_pin_still_triggers_upstream_precheck():
    """A pin targeting an unoffered past term still fails upstream in fast_pre_check."""
    specs = [{"id": "C1", "credits": 3, "terms_offered": [(1, 2025)]}]
    groups, courses, cfg, completed = _mid_program_fixture(
        specs, max_credits=6, max_terms=6, pins={"C1": 2}
    )

    out = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=cfg,
        num_terms=6,
        terms_per_year=3,
        completed_courses=completed,
        cohort=2025,
        constraint_mask=ConstraintBit.ALL_STRICT_WITH_COHORT,
        pre_check=True,
        auto_fallback=False,
        num_workers=1,
    )

    assert out.status == "INFEASIBLE"
    assert out.diagnostic_report is not None
    assert out.diagnostic_report.solver_skipped is True
    assert out.diagnostic_report.root_cause_type == RootCauseType.PINNED_COURSE_CONFLICT
