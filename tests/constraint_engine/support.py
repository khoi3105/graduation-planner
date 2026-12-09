import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from constraints_engine.flags import ConstraintBit
from constraints_engine.solver import solve_academic_plan
from curriculum.schema import Course, Group, SolverConfig


def sample_inputs():
    group = Group("G_BB", "Required", 6, ["A0000001", "A0000002"])
    courses = [
        Course("A0000001", "Foundations", 3, [], [(1, 2025), (2, 2025)],
               "Bắt buộc", group),
        Course("A0000002", "Advanced", 3, ["A0000001"], [(2, 2025)],
               "Bắt buộc", group),
    ]
    config = SolverConfig(min_credits_per_term=0, max_credits_per_term=6,
                          max_terms=2)
    return [group], courses, config


def assert_bundle_equal(actual, expected):
    assert actual.keys() == expected.keys()
    for key in actual:
        if isinstance(actual[key], np.ndarray):
            np.testing.assert_array_equal(actual[key], expected[key])
        elif key == "G":
            assert set(actual[key].nodes) == set(expected[key].nodes)
            assert set(actual[key].edges) == set(expected[key].edges)
        else:
            assert actual[key] == expected[key], key


def solve_sample(groups, courses, config, mask=ConstraintBit.ALL_STRICT,
                 **options):
    return solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config,
        num_terms=config.max_terms,
        constraint_mask=mask,
        time_limit_seconds=5,
        num_workers=1,
        **options,
    )
