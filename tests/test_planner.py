"""Unit tests for the pure parts of the planner package (no solver or data files needed)."""
from types import SimpleNamespace

import pytest

from planner.explain import ExplainContext, explain_course
from planner.graph import CourseGraph
from planner.request import BadRequest, PlanRequest, resolve_horizon
from planner.sources import cohort_year, expand_offered_terms


def course(cid, prereqs=(), terms=(1,)):
    return SimpleNamespace(id=cid, prerequisites=list(prereqs), terms=list(terms), terms_offered=list(terms))


# --- request -------------------------------------------------------------------------------

def test_query_parsing_and_aliases():
    req = PlanRequest.from_query({"tpy": ["2"], "cn": ["KTPM"], "fasttrack": ["yes"], "pin": ["A:3,B=2;bad"]})
    assert req.terms_per_year == 2 and req.major == "KTPM" and req.fast_track and req.auto_fallback
    assert req.pins == {"A": 3, "B": 2}
    hash(req)  # usable as a cache key


def test_bad_integer_is_a_bad_request():
    with pytest.raises(BadRequest):
        PlanRequest.from_query({"years": ["three"]})


def test_include_with_term_treated_as_pin():
    req = PlanRequest.from_query({"include": ["CSC13003:9", "CSC13102"], "pin": ["CSC10008:5"]})
    assert req.pins == {"CSC10008": 5, "CSC13003": 9}
    assert req.included_courses == ["CSC13102"]


def test_horizon_defaults_and_overrides():
    h = resolve_horizon(PlanRequest(program="dai_tra"))
    assert (h.terms, h.terms_per_year, h.min_credits, h.max_credits) == (8, 2, 14, 25)
    assert resolve_horizon(PlanRequest(years=2, terms_per_year=3)).terms == 6


@pytest.mark.parametrize("kwargs", [{"terms": 0}, {"terms": 999}, {"terms_per_year": 0}, {"min_credits": 30, "max_credits": 10}])
def test_horizon_validation(kwargs):
    with pytest.raises(BadRequest):
        resolve_horizon(PlanRequest(**kwargs))


# --- graph ---------------------------------------------------------------------------------

def test_critical_path_metrics():
    #  A -> B -> C      D (isolated)
    g = CourseGraph([course("A"), course("B", ["A"]), course("C", ["B"]), course("D")], completed=[])
    assert [g.earliest(x) for x in "ABCD"] == [1, 2, 3, 1]
    assert [g.tail(x) for x in "ABCD"] == [3, 2, 1, 1]
    assert g.longest_chain() == 3
    assert g.unlock_count("A") == 1


def test_completed_courses_shorten_chains():
    g = CourseGraph([course("A"), course("B", ["A"]), course("C", ["B"])], completed=["A"])
    assert g.earliest("B") == 1 and g.longest_chain() == 2


def test_cycles_are_reported_not_fatal():
    g = CourseGraph([course("A", ["B"]), course("B", ["A"])], completed=[])
    assert g.cycle_edges
    assert g.longest_chain() >= 1


def test_unknown_prerequisites_are_ignored():
    g = CourseGraph([course("A", ["GHOST"])], completed=[])
    assert g.prerequisites["A"] == () and g.earliest("A") == 1


# --- explain -------------------------------------------------------------------------------

def test_explain_uses_terms_per_year_for_slot():
    courses = [course("A"), course("B", ["A"])]
    g = CourseGraph(courses, completed=[])
    horizon = resolve_horizon(PlanRequest(program="dai_tra"))  # 2 terms per year
    ctx = ExplainContext(g, {}, {"A": 1, "B": 3}, {3: 12}, frozenset("AB"), {}, horizon)
    codes = {r["code"]: r for r in explain_course(courses[1], ctx)}
    assert codes["offered_slot"]["slot"] == 1          # term 3 with 2/yr -> slot 1 (the old "% 3" said 3)
    assert codes["after_prereq"] == {"code": "after_prereq", "course": "A", "term": 1}
    assert codes["delayed"]["terms_later"] == 1


def test_explain_unscheduled_reasons():
    courses = [course("A"), course("B", ["A"])]
    g = CourseGraph(courses, completed=[])
    ctx = ExplainContext(g, {}, {}, {}, frozenset({"B", "C"}), {"B": [2, 5]}, resolve_horizon(PlanRequest()))
    assert explain_course(courses[0], ctx) == [{"code": "no_offering"}]
    assert explain_course(courses[1], ctx) == [
        {"code": "not_selected", "offered_terms": [2, 5]}, {"code": "prereqs_unscheduled", "courses": ["A"]},
    ]
    only_past = course("C")
    assert explain_course(only_past, ctx) == [{"code": "no_remaining_offering"}]


# --- sources -------------------------------------------------------------------------------

def test_offered_terms_and_cohort_year():
    assert expand_offered_terms([2], 6, 3) == [2, 5]
    assert expand_offered_terms([], 6, 3) == []
    assert cohort_year("K22") == 2022 and cohort_year(2019) == 2019 and cohort_year("x") is None


# --- diagnostics ---------------------------------------------------------------------------

SAMPLE_REPORT = (
    "!!!!!!!!!!!!!!!!!!!! [MODULE 4: BÁO CÁO CHẨN ĐOÁN INFEASIBLE] !!!!!!!!!!!!!!!!!!!!\n"
    "* GIAI ĐOẠN CHẨN ĐOÁN : GIAI ĐOẠN 1 - FAST PRE-CHECK\n"
    "* NGUYÊN NHÂN CHÍNH : MÔN SINH VIÊN GHIM KHÔNG HỢP LỆ\n"
    "* DANH SÁCH YẾU TỐ GÂY NGHẼN: [-] Môn [CSC11117] Hệ điều hành Linux: trường KHÔNG mở lớp ở Kỳ 6\n"
    "[-] Môn [CSC10001] Khác: lỗi thứ hai\n"
    "* ĐỀ XUẤT HÀNH ĐỘNG CỤ THỂ: [+] Sửa hoặc bỏ các môn ghim nêu trên\n"
    "----------------------------------------\n"
    "!!!!!!!!!!!!!!!!!!!!"
)


def test_summarize_engine_report():
    from planner.diagnostics import summarize_error
    d = summarize_error(SAMPLE_REPORT)
    assert d is not None
    assert d["headline"] == "MÔN SINH VIÊN GHIM KHÔNG HỢP LỆ"
    assert len(d["items"]) == 2 and d["items"][0].startswith("Môn [CSC11117]")
    assert d["suggestions"] == ["Sửa hoặc bỏ các môn ghim nêu trên"]
    assert "!!!!" not in d["headline"] and d["raw"].startswith("!!!!")


def test_summarize_unknown_format_and_empty():
    from planner.diagnostics import summarize_error
    assert summarize_error(None) is None and summarize_error("") is None
    d = summarize_error("something went wrong " * 40)
    assert d is not None
    assert d["items"] == [] and d["headline"].endswith("…")


def test_parse_completed_courses_and_request():
    from planner.request import PlanRequest, parse_completed_courses

    assert parse_completed_courses(["CSC10004:2,MTH00009=1;BAA00101"]) == (
        ("BAA00101", 1),
        ("CSC10004", 2),
        ("MTH00009", 1),
    )
    req = PlanRequest.from_query({"completed": ["CSC10004:2,MTH00009"]})
    assert req.completed_courses == {"CSC10004": 2, "MTH00009": 1}


def test_solve_plan_with_completed_override():
    from planner.request import PlanRequest
    from planner.service import solve_plan

    req = PlanRequest.from_query({
        "case": "3",
        "major": "cntt",
        "completed": ["CSC00004:1,MTH00009:1"],
    })
    payload = solve_plan(req)
    assert payload["completed_count"] == 2
    assert "Imported (2 passed)" in payload["case_name"]
    passed_ids = {c["id"] for c in payload["courses"] if c["passed"]}
    assert {"CSC00004", "MTH00009"}.issubset(passed_ids)


def test_solve_plan_warnings_are_structured_with_code():
    from planner.request import PlanRequest
    from planner.service import solve_plan

    payload = solve_plan(PlanRequest.from_query({"case": "3", "major": "cntt"}))
    warnings = payload["warnings"]

    assert warnings
    assert all(isinstance(w, dict) and "code" in w for w in warnings)
    codes = {w["code"] for w in warnings}
    assert "group_mandatory_due_to_no_offering" in codes
    assert "prerequisite_cycle" not in codes
    assert all(
        isinstance(w.get("message"), str) and w["message"]
        for w in warnings
        if w["code"] == "group_mandatory_due_to_no_offering"
    )
