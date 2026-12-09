import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from constraints_engine.preprocessor import load_raw_mvp_data
from constraints_engine.solver import solve_academic_plan
from curriculum.schema import SolverConfig


@pytest.fixture(scope="module")
def mvp_solution():
    groups, courses = load_raw_mvp_data()
    config = SolverConfig(
        min_credits_per_term=0,
        max_credits_per_term=24,
        max_terms=12,
    )
    output = solve_academic_plan(groups=groups, courses=courses, config=config, constraint_mask="11111111",
                                 time_limit_seconds=15, num_workers=1)
    return groups, courses, output
