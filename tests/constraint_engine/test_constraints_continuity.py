"""Regression tests for Bit 7 (CONTIGUOUS_STUDY) enforcement logging (TASK-01)."""

from ortools.sat.python import cp_model

from constraints_engine.constraints.constraints_continuity import (
    add_contiguous_study_constraints,
)
from constraints_engine.flags import ConstraintBit
from constraints_engine.wrapper import apply_constraints_by_bitmask


def _build_vars(num_courses: int, num_terms: int):
    model = cp_model.CpModel()
    x = {(i, t): model.new_bool_var(f"x_{i}_{t}") for i in range(num_courses) for t in range(num_terms)}
    y = {i: model.new_bool_var(f"y_{i}") for i in range(num_courses)}
    return model, x, y


def test_bit7_without_bit2_does_not_log_applied_rules():
    """Bit 7 with empty is_active (Bit 2 off) must NOT claim BIT_7 was applied."""
    model, x, y = _build_vars(num_courses=2, num_terms=4)
    data = {"Nc": 2, "Ns": 4, "is_active": {}}

    applied_rules = apply_constraints_by_bitmask(
        model, x, y, data, mask=ConstraintBit.CONTIGUOUS_STUDY
    )

    assert "BIT_7: CONTIGUOUS_STUDY" not in applied_rules
    assert applied_rules == []


def test_bit7_single_term_horizon_does_not_log_applied_rules():
    """Ns <= 1 short-circuits Bit 7 and must not log BIT_7 as applied."""
    model, x, y = _build_vars(num_courses=2, num_terms=1)
    data = {
        "Nc": 2,
        "Ns": 1,
        "is_active": {0: model.new_bool_var("active_0")},
    }

    applied_rules = apply_constraints_by_bitmask(
        model, x, y, data, mask=ConstraintBit.CONTIGUOUS_STUDY
    )

    assert "BIT_7: CONTIGUOUS_STUDY" not in applied_rules


def test_bit2_and_bit7_enabled_logs_contiguous_study():
    """Bit 2 populates is_active, so Bit 7 adds constraints and logs BIT_7."""
    model, x, y = _build_vars(num_courses=2, num_terms=4)
    data = {
        "Nc": 2,
        "Ns": 4,
        "W": [3, 3],
        "P": [0, 0],
        "C_min": 0,
        "C_max": 6,
    }

    applied_rules = apply_constraints_by_bitmask(
        model,
        x,
        y,
        data,
        mask=ConstraintBit.CREDIT_LOAD_LIMITS | ConstraintBit.CONTIGUOUS_STUDY,
    )

    assert "BIT_2: CREDIT_LOAD_LIMITS" in applied_rules
    assert "BIT_7: CONTIGUOUS_STUDY" in applied_rules


def test_add_contiguous_study_constraints_direct_return_bool():
    """Direct calls return False on no-op and True when constraints are added."""
    model, x, y = _build_vars(num_courses=2, num_terms=4)
    assert add_contiguous_study_constraints(model, x, y, {"is_active": {}, "Ns": 4}) is False

    is_active = {t: model.new_bool_var(f"a_{t}") for t in range(4)}
    assert (
        add_contiguous_study_constraints(model, x, y, {"is_active": is_active, "Ns": 4})
        is True
    )
