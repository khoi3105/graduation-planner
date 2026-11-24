"""Compare how a course's offered terms are derived, to debug "pin rejected" mismatches.

    python -m planner.check_offerings CSC11117 [query-string]      e.g. "cohort=2025&years=4"

Prints the raw course data, the slot-based estimate, and what the engine's availability matrix
says (the matrix is what pin validation uses).
"""
from __future__ import annotations

import sys
from urllib.parse import parse_qs

from .request import PlanRequest, resolve_horizon
from .service import build_config, engine_offered_terms, load_inputs
from .sources import expand_offered_terms, resolve_curriculum_path


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    cid = sys.argv[1]
    request = PlanRequest.from_query(parse_qs(sys.argv[2] if len(sys.argv) > 2 else ""))
    horizon = resolve_horizon(request)
    curriculum, major = resolve_curriculum_path(request.major, request.ctdt)
    inputs = load_inputs(request, curriculum, major)

    course = next((c for c in inputs.all_courses if c.id == cid), None)
    if course is None:
        raise SystemExit(f"{cid} is not in the curriculum")
    engine = engine_offered_terms(inputs, build_config(inputs, request, horizon), horizon, request)

    print(f"course            : {cid} {getattr(course, 'name', '')}")
    print(f"has an offering   : {cid in {c.id for c in inputs.courses}}")
    print(f"course.terms      : {getattr(course, 'terms', None)}")
    print(f"course.terms_offered: {getattr(course, 'terms_offered', None)}")
    print(f"horizon           : {horizon.terms} terms, {horizon.terms_per_year} per year; cohort {inputs.cohort}; "
          f"last completed term {inputs.last_done_term}")
    print(f"slot estimate     : {expand_offered_terms(course.terms, horizon.terms, horizon.terms_per_year)}")
    print(f"engine matrix     : {engine.get(cid) if engine is not None else 'unavailable (see log)'}")


if __name__ == "__main__":
    main()
