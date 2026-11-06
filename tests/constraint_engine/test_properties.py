"""Hypothesis properties for pure preprocessing and bitmask behavior."""

from hypothesis import given, settings, strategies as st

from constraints_engine.flags import parse_mask
from constraints_engine.preprocessor import prepare_academic_data
from mvp.schema import Course, Group, SolverConfig


@given(st.integers(min_value=0, max_value=255))
def test_parse_mask_accepts_equivalent_integer_binary_and_hex_forms(mask):
    assert parse_mask(mask) == mask
    assert parse_mask(format(mask, "08b")) == mask
    assert parse_mask(hex(mask)) == mask


@given(st.integers(min_value=1, max_value=8))
@settings(max_examples=20, deadline=None)
def test_preprocessor_builds_a_dag_for_generated_prerequisite_chain(length):
    group = Group("G_BB", "Generated required group", length,
                  [f"C{i:07d}" for i in range(length)])
    courses = [
        Course(
            f"C{i:07d}",
            f"Course {i}",
            1,
            [f"C{i - 1:07d}"] if i else [],
            [(1, 2025)],
            "Bắt buộc",
            group,
        )
        for i in range(length)
    ]

    bundle = prepare_academic_data(
        [group],
        courses,
        SolverConfig(min_credits_per_term=0, max_credits_per_term=8,
                     max_terms=length),
        num_terms=length,
    )

    assert bundle["Nc"] == length
    assert bundle["dag_edges"] == [(i, i + 1) for i in range(length - 1)]
    assert len(bundle["G"].nodes) == length
    assert len(bundle["G"].edges) == length - 1
