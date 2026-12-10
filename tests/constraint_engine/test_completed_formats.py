"""prepare_academic_data treats every accepted completed_courses format the same way."""
from __future__ import annotations

import pytest

from constraints_engine.preprocessor import prepare_academic_data
from curriculum.schema import Course, EquivalentGroup, Group, SolverConfig

FORMATS = {
    "codes": ["A", "OLD"],
    "mapping": {"A": 2, "OLD": 3},
    "tuples": [("A", 2), ("OLD", 3)],
    "course_id_dicts": [{"course_id": "A", "term": 2}, {"course_id": "OLD", "term": 3}],
    "id_dicts": [{"id": "A", "term": 2}, {"id": "OLD", "term": 3}],
}


def _bundle(completed):
    group = Group(id="G", description="G", credits_target=8, courses=["A", "NEW", "C"])
    courses = [
        Course(id=cid, name=cid, credits=4, prerequisites=[], terms_offered=[(1, 2025)], type_code="Tự chọn", group=group)
        for cid in group.courses
    ]
    equivalent = EquivalentGroup(
        equivalent_id="EQ", name="EQ", target_group="G", credits=4, courses=["OLD", "NEW"], description="",
    )
    return prepare_academic_data(
        [group], courses, SolverConfig(), completed_courses=completed, equivalent_groups=[equivalent],
    )


@pytest.mark.parametrize("name", FORMATS)
def test_completed_formats_mark_courses_and_equivalents(name):
    bundle = _bundle(FORMATS[name])
    ids = bundle["course_to_id"]

    assert set(ids) == {"A", "NEW", "C"}  # "OLD" is transferred, not added as an outside course
    assert [int(bundle["P"][ids[cid]]) for cid in ("A", "NEW", "C")] == [1, 1, 0]
    assert int(bundle["delta_REQ"][0]) == 0
    if name != "codes":
        assert bundle["completed_term_map"][ids["A"]] == 1  # the stated term is kept
