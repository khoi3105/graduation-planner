"""Regression tests for unreachable Tier 2 (CREDIT_MILESTONES) gate in diagnose_and_relax (TASK-04)."""

from constraints_engine.solver import RootCauseType, diagnose_and_relax
from curriculum.schema import Course, Group, SolverConfig


def test_tier2_milestone_relaxation_triggers_from_bundle_milestones():
    """
    When TN_TC auto-populates bundle['milestones'] (110 TC) and the only blocker is
    the milestone threshold (not capacity, not continuity), Tier 2 must fire and report
    RootCauseType.MILESTONE_RESTRICTION. Before fixing line 879 (`if options.get("milestones"):`),
    Tier 2 was skipped and fell through to later tiers or unrescuable.
    """
    g_bb = Group("G_BB", "Core", 12, ["C1", "C2", "C3", "C4"])
    g_tn = Group("TN_TC", "Graduation", 10, ["CAP"])
    all_terms = [(1, 2025), (2, 2025), (3, 2025)]
    courses = [
        Course(f"C{k}", f"Core {k}", 3, [], list(all_terms), "Bắt buộc", g_bb)
        for k in range(1, 5)
    ] + [
        Course("CAP", "Capstone", 10, [], list(all_terms), "Tự chọn", g_tn),
    ]
    cfg = SolverConfig(min_credits_per_term=0, max_credits_per_term=12, max_terms=4)

    report = diagnose_and_relax(
        groups=[g_bb, g_tn],
        courses=courses,
        config=cfg,
        num_terms=4,
        terms_per_year=3,
        num_workers=1,
    )

    assert report.is_infeasible is True
    assert report.root_cause_type == RootCauseType.MILESTONE_RESTRICTION
    assert report.fallback_output is not None
    assert report.fallback_output.status in ("OPTIMAL", "FEASIBLE")
    assert any(step.level == 2 and step.is_feasible for step in report.relaxation_history)


def test_tier2_skipped_when_curriculum_has_no_milestones():
    """Curricula without TN_TC have bundle['milestones'] == [], keeping Tier 2 skipped."""
    g_bb = Group("G_BB", "Core", 9, ["C1", "C2", "C3"])
    all_terms = [(1, 2025), (2, 2025), (3, 2025)]
    courses = [
        Course("C1", "C1", 3, [], list(all_terms), "Bắt buộc", g_bb),
        Course("C2", "C2", 3, ["C1"], list(all_terms), "Bắt buộc", g_bb),
        Course("C3", "C3", 3, ["C2"], list(all_terms), "Bắt buộc", g_bb),
    ]
    cfg = SolverConfig(min_credits_per_term=0, max_credits_per_term=9, max_terms=2)

    report = diagnose_and_relax(
        groups=[g_bb],
        courses=courses,
        config=cfg,
        num_terms=2,
        terms_per_year=3,
        num_workers=1,
    )

    assert not any(step.level == 2 for step in report.relaxation_history)
