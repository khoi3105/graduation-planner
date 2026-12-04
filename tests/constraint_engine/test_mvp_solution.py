"""Validation of solver output against the MVP curriculum contract."""

from constraints_engine.preprocessor import load_raw_mvp_data


def test_mvp_curriculum_has_valid_group_membership():
    groups, courses = load_raw_mvp_data()
    course_ids = {course.id for course in courses}

    # 9 nhóm cũ + nhóm tốt nghiệp TN_TC (chọn 1 trong 3 phương án)
    assert len(groups) == 10
    assert len(course_ids) == len(courses)
    assert all(group.credits_target > 0 for group in groups)
    assert all(set(group.courses) <= course_ids for group in groups)


def test_mvp_solution_covers_every_group_credit_target(mvp_solution):
    groups, courses, output = mvp_solution

    assert output.status in {"OPTIMAL", "FEASIBLE"}
    course_by_id = {course.id: course for course in courses}
    scheduled = [course for term in output.schedule for course in term.courses]
    scheduled_ids = [course.course_id for course in scheduled]
    scheduled_set = set(scheduled_ids)

    assert len(scheduled_ids) == len(scheduled_set)
    assert scheduled_set <= set(course_by_id)
    assert all(
        course.credits == course_by_id[course.course_id].credits
        for course in scheduled
    )
    assert sum(course.credits for course in scheduled) >= sum(
        group.credits_target for group in groups
    )

    group_by_id = {group.id: group for group in groups}
    allocated_credits_by_group = {group.id: 0 for group in groups}
    for course in scheduled:
        assert course.group_id in group_by_id
        assert course.course_id in group_by_id[course.group_id].courses
        allocated_credits_by_group[course.group_id] += course.credits

    assert all(
        allocated_credits_by_group[group.id] >= group.credits_target
        for group in groups
    )


def test_mvp_solution_respects_prerequisites_and_offerings(mvp_solution):
    _, courses, output = mvp_solution
    course_by_id = {course.id: course for course in courses}
    term_by_course = {
        course.course_id: term.term
        for term in output.schedule
        for course in term.courses
    }

    for course_id, term in term_by_course.items():
        course = course_by_id[course_id]
        for prerequisite in course.prerequisites:
            if prerequisite in term_by_course:
                assert term_by_course[prerequisite] < term
        term_type = (term - 1) % 3 + 1
        assert term_type in course.terms


def test_mvp_solution_respects_term_credit_ceiling(mvp_solution):
    _, _, output = mvp_solution

    assert all(term.total_credits <= 24 for term in output.schedule)


def test_mvp_solution_has_no_empty_term_before_a_loaded_term(mvp_solution):
    _, _, output = mvp_solution
    loads = [term.total_credits for term in output.schedule]
    last_loaded = max(
        (index for index, load in enumerate(loads) if load > 0), default=-1
    )

    assert all(load > 0 for load in loads[: last_loaded + 1])


GRADUATION_OPTIONS = {"CSC10251", "CSC10252", "CSC10204"}


def test_mvp_graduation_block_keeps_all_three_options():
    groups, courses = load_raw_mvp_data()
    graduation = next(group for group in groups if group.id == "TN_TC")

    assert set(graduation.courses) == GRADUATION_OPTIONS
    assert {course.id for course in courses} >= GRADUATION_OPTIONS


def test_mvp_solution_picks_exactly_one_graduation_option(mvp_solution):
    _, _, output = mvp_solution
    scheduled = {course.course_id for term in output.schedule for course in term.courses}

    assert len(scheduled & GRADUATION_OPTIONS) == 1


def test_mvp_graduation_option_starts_after_110_credits(mvp_solution):
    _, _, output = mvp_solution
    earned = 0
    for term in output.schedule:
        ids = {course.course_id for course in term.courses}
        if ids & GRADUATION_OPTIONS:
            assert earned >= 110
        earned += term.total_credits
