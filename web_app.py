#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
import mimetypes
import re
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from mvp.convert_data import load_curriculum_and_offerings
from mvp.schema import SolverConfig
from constraints_engine import solve_academic_plan
from tests.cases import get_test_case
from tests.cases.display import print_schedule, print_group_credit_summary


ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"


def expand_offered_terms(offered_slots, num_terms, terms_per_year=3):
    """Expand offered semester slots into every equivalent absolute term."""
    slots = set(offered_slots)
    if not slots:
        return []
    return [
        term
        for term in range(1, num_terms + 1)
        if ((term - 1) % terms_per_year) + 1 in slots
    ]


_COHORT_PLAN_CACHE: dict = {}


def cohort_year(cohort):
    match = re.search(r"\d+", str(cohort))
    if not match:
        return None
    year = int(match.group())
    return year + 2000 if year < 100 else year


def cohort_offerings_path(src: Path, cohort) -> Path:
    """Offerings file restricted to what the plan opens for this student's cohort.

    ke_hoach_mo_hp.json lists offerings per (cohort, term). Loading it unfiltered merges every
    cohort's slots into one set per course, so a course gets offered in terms that cohort never
    sees. For each course we use the student's own cohort's slots; only if the plan lists the
    course for no row of that cohort do we fall back to the other cohorts' rows, so the course
    stays schedulable instead of silently disappearing.
    """
    match = re.search(r"\d+", str(cohort))
    if not match:
        return src
    year = int(match.group())
    year += 2000 if year < 100 else 0
    key = (str(src), year)
    if key in _COHORT_PLAN_CACHE:
        return _COHORT_PLAN_CACHE[key]

    rows = json.loads(src.read_text(encoding="utf-8"))
    own = [r for r in rows if r.get("cohort") == year]
    if not own:
        return src
    own_ids = {r["course_id"] for r in own}
    kept = own + [r for r in rows if r.get("cohort") != year and r["course_id"] not in own_ids]

    out = Path(tempfile.gettempdir()) / f"ke_hoach_mo_hp_cohort_{year}.json"
    out.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
    _COHORT_PLAN_CACHE[key] = out
    return out


PROGRAM_DEFAULTS = {
    "clc": {"terms": 12, "terms_per_year": 3, "min_credits": 10, "max_credits": 20},
    "dai_tra": {"terms": 8, "terms_per_year": 2, "min_credits": 14, "max_credits": 25},
    "tieng_anh": {"terms": 12, "terms_per_year": 3, "min_credits": 10, "max_credits": 20},
}

MAJOR_MAP = {
    "cntt": "ctdt_test_cn_cntt.json",
    "ktpm": "cn/ctdt_cn_ktpm.json",
    "khmt": "cn/ctdt_cn_khmt.json",
    "attt": "cn/ctdt_cn_attt.json",
    "httt": "cn/ctdt_cn_httt.json",
    "khdl": "cn/ctdt_cn_khdl.json",
    "cngt": "cn/ctdt_cn_cngt.json",
    "mmt": "cn/ctdt_cn_mmt_vt.json",
    "mmt_vt": "cn/ctdt_cn_mmt_vt.json",
    "tgmt": "cn/ctdt_cn_tgmt.json",
}


def resolve_curriculum_path(major: str | None = None, ctdt: str | None = None) -> tuple[Path, str]:
    """Resolve the curriculum JSON file from a major alias or direct path."""
    mvp = ROOT / "mvp"
    if ctdt:
        p = Path(ctdt)
        if p.is_file():
            return p, p.stem
        if (mvp / ctdt).is_file():
            return (mvp / ctdt), (mvp / ctdt).stem
        if (mvp / "cn" / ctdt).is_file():
            return (mvp / "cn" / ctdt), (mvp / "cn" / ctdt).stem
    if major:
        key = str(major).lower().strip()
        if key in MAJOR_MAP:
            target = mvp / MAJOR_MAP[key]
            if target.is_file():
                return target, key
        cand = mvp / "cn" / f"ctdt_cn_{key}.json"
        if cand.is_file():
            return cand, key
    return (mvp / "ctdt_test_cn_cntt.json"), "cntt"


def parse_pinned_courses(pin_raw_list: list[str]) -> dict[str, int]:
    """Parse pinned course strings from query like 'CSC14003:3,CSC10008:2'."""
    pins = {}
    for item in pin_raw_list:
        parts = re.split(r"[,;]+", str(item).strip())
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                cid, term_str = part.split(":", 1)
            elif "=" in part:
                cid, term_str = part.split("=", 1)
            else:
                continue
            try:
                pins[cid.strip()] = int(term_str.strip())
            except ValueError:
                pass
    return pins


def parse_course_list(raw_input: Any) -> list[str]:
    """
    Phân giải danh sách mã môn từ query URL (ngăn cách bởi dấu phẩy, chấm phẩy hoặc lặp param).
    Ví dụ:
      ?include=CSC15003,CSC14118
      ?include=CSC15003&include=CSC14118
    """
    courses: list[str] = []
    if isinstance(raw_input, str):
        raw_input = [raw_input]
    for item in (raw_input or []):
        for part in str(item).replace(";", ",").split(","):
            c = part.strip()
            if c and c not in courses:
                courses.append(c)
    return courses


def parse_excluded_courses(raw_input: Any) -> tuple[list[str], dict[str, list[int]]]:
    """
    Phân giải danh sách mã môn loại trừ từ query URL (ngăn cách bởi dấu phẩy, chấm phẩy hoặc lặp param).
    Hỗ trợ 2 cú pháp:
      - Mã môn đơn thuần: loại trừ toàn bộ các kỳ (global exclude), ví dụ 'CSC13008'
      - Mã môn kèm kỳ: loại trừ ở một hoặc nhiều kỳ cụ thể (term exclude), ví dụ 'CSC13102:6' hoặc 'CSC13102=6'
    Trả về:
      (global_excluded_list, term_excluded_dict)
    """
    global_excluded: list[str] = []
    term_excluded: dict[str, list[int]] = {}

    if isinstance(raw_input, str):
        raw_input = [raw_input]
    for item in (raw_input or []):
        for part in str(item).replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                cid, term_str = part.split(":", 1)
            elif "=" in part:
                cid, term_str = part.split("=", 1)
            else:
                cid, term_str = part, None

            cid = cid.strip()
            if not cid:
                continue

            if term_str is not None:
                try:
                    t_val = int(term_str.strip())
                    term_excluded.setdefault(cid, [])
                    if t_val not in term_excluded[cid]:
                        term_excluded[cid].append(t_val)
                except ValueError:
                    if cid not in global_excluded:
                        global_excluded.append(cid)
            else:
                if cid not in global_excluded:
                    global_excluded.append(cid)

    return global_excluded, term_excluded


def resolve_academic_horizon(program="clc", years=None, num_terms=None, terms_per_year=None,
                            min_credits=None, max_credits=None):
    """Resolve the academic horizon from program defaults and optional overrides."""
    defaults = PROGRAM_DEFAULTS.get(program.lower(), PROGRAM_DEFAULTS["clc"])
    resolved_terms_per_year = terms_per_year or defaults["terms_per_year"]
    if resolved_terms_per_year < 1:
        raise ValueError("terms_per_year must be at least 1")

    if num_terms is not None:
        resolved_terms = num_terms
    elif years is not None:
        if years < 1:
            raise ValueError("years must be at least 1")
        resolved_terms = years * resolved_terms_per_year
    else:
        resolved_terms = defaults["terms"]

    if resolved_terms < 1:
        raise ValueError("terms must be at least 1")

    return {
        "terms": resolved_terms,
        "terms_per_year": resolved_terms_per_year,
        "min_credits": min_credits if min_credits is not None else defaults["min_credits"],
        "max_credits": max_credits if max_credits is not None else defaults["max_credits"],
    }


def solve_academic_plan_for_frontend(case="2", num_terms=None, min_credits=None, max_credits=None,
                                     terms_per_year=None, program="clc", years=None,
                                     major=None, ctdt=None, cohort_override=None,
                                     fast_track=False, pinned_courses=None,
                                     excluded_courses=None, term_excluded_courses=None,
                                     included_courses=None,
                                     auto_fallback=True):
    horizon = resolve_academic_horizon(
        program=program,
        years=years,
        num_terms=num_terms,
        terms_per_year=terms_per_year,
        min_credits=min_credits,
        max_credits=max_credits,
    )
    num_terms = horizon["terms"]
    terms_per_year = horizon["terms_per_year"]
    min_credits = horizon["min_credits"]
    max_credits = horizon["max_credits"]
    mvp = ROOT / "mvp"
    ctdt_file, major_resolved = resolve_curriculum_path(major=major, ctdt=ctdt)
    completed, case_name, default_cohort = get_test_case(str(case))
    cohort = cohort_override if cohort_override is not None else default_cohort
    mo_hp_path = cohort_offerings_path(mvp / "ke_hoach_mo_hp.json", cohort)
    # Terms that are already over can't host an offering, so grey copies skip them.
    last_done = max(completed.values(), default=0)
    groups, courses = load_curriculum_and_offerings(
        ctdt_path=ctdt_file,
        mo_hp_path=mo_hp_path,
        dependencies_path=mvp / "dependencies.json",
        filter_no_offerings=True,
    )
    _, all_courses = load_curriculum_and_offerings(ctdt_path=ctdt_file,
                                                   mo_hp_path=mo_hp_path,
                                                   dependencies_path=mvp / "dependencies.json")
    config = SolverConfig(
        min_credits_per_term=min_credits,
        max_credits_per_term=max_credits,
        max_terms=num_terms,
        completed_courses=list(completed.keys()),
        pinned_courses=pinned_courses or {},
        excluded_courses=excluded_courses or [],
        term_excluded_courses=term_excluded_courses or {},
        included_courses=included_courses or [],
    )

    started = time.perf_counter()
    output = solve_academic_plan(groups=groups, courses=courses, config=config, cohort=cohort,
                                 completed_courses=completed, constraint_mask="111111111", num_terms=num_terms,
                                 terms_per_year=terms_per_year, allow_fast_track=fast_track,
                                 auto_fallback=auto_fallback)
    elapsed = time.perf_counter() - started

    course_by_id = {course.id: course for course in all_courses}
    scheduled_ids = {
        scheduled.course_id
        for term in output.schedule
        for scheduled in term.courses
    }
    included_ids = set(course_by_id) | set(completed) | scheduled_ids

    placed_term = dict(completed)
    term_credits = {}
    for term in output.schedule:
        term_credits[term.term] = term.total_credits
        for scheduled in term.courses:
            placed_term[scheduled.course_id] = term.term
    filtered_ids = {course.id for course in courses}
    earliest_memo = {}

    def earliest(course_id, seen=()):
        # Earliest term the prerequisite chain allows (completed courses count as term 0).
        if course_id in completed:
            return 0
        if course_id in earliest_memo:
            return earliest_memo[course_id]
        course = course_by_id.get(course_id)
        if course is None or course_id in seen:
            return 0
        value = 1 + max(
            (earliest(p, seen + (course_id,)) for p in course.prerequisites),
            default=0,
        )
        earliest_memo[course_id] = value
        return value

    def explain(course, unlock):
        reasons = []
        cid = course.id
        if cid in completed:
            return [f"Already passed (term {completed[cid]}), nothing to schedule."]
        term = placed_term.get(cid)
        prereqs = [p for p in course.prerequisites if p in course_by_id]
        if term is None:
            if cid not in filtered_ids:
                reasons.append("No offering in the course plan (ke_hoach_mo_hp.json), so the solver cannot place it.")
            else:
                reasons.append("Not selected: graduation credit requirements are already met without it.")
            missing = [p for p in prereqs if p not in placed_term]
            if missing:
                reasons.append("Its prerequisites are not scheduled: " + ", ".join(missing) + ".")
            return reasons
        if prereqs:
            latest = max(prereqs, key=lambda p: placed_term.get(p, 0))
            when = placed_term.get(latest)
            reasons.append(
                f"Prerequisite {latest} is in term {when}, so this must come after it."
                if when else f"Prerequisite {latest} has no scheduled term."
            )
        else:
            reasons.append("No prerequisites, so it can be placed in any term it is offered.")
        floor = earliest(cid)
        if term <= floor:
            reasons.append(f"Term {term} is the earliest its prerequisite chain allows.")
        else:
            reasons.append(
                f"Earliest possible is term {floor}; placed {term - floor} term(s) later to keep each term "
                f"within {min_credits}-{max_credits} credits (term {term} has {term_credits.get(term, 0)})."
            )
        if course.terms_offered:
            reasons.append(f"Offered in semester slot {(term - 1) % 3 + 1} of the year, which matches term {term}.")
        if unlock:
            reasons.append(f"Unlocks {unlock} other course(s), so it is scheduled before them.")
        return reasons

    course_nodes = []
    edges = []
    for course_id in included_ids:
        course = course_by_id.get(course_id)
        if course is None:
            continue
        term = completed.get(course_id)
        if term is None:
            term = next(
                (schedule.term for schedule in output.schedule
                 if any(scheduled.course_id == course_id for scheduled in schedule.courses)),
                None,
            )
        unlock = sum(course_id in other.prerequisites for other in all_courses)
        course_nodes.append({
            "reasons": explain(course, unlock),
            "id": course.id,
            "name": course.name,
            "credits": course.credits,
            "group_id": getattr(course.group, "id", "Other"),
            "term": term,
            "offered_terms": [
                t for t in expand_offered_terms(course.terms, num_terms, terms_per_year)
                if t > last_done
            ],
            "es": term or 1,
            "ls": term or num_terms,
            "slack": 0 if term is not None else num_terms,
            "unlock": unlock,
            "passed": course_id in completed,
        })
        for prerequisite in course.prerequisites:
            if prerequisite in included_ids:
                edges.append({
                    "source": prerequisite,
                    "target": course_id,
                    "note": "",
                })

    course_nodes.sort(key=lambda node: (node["term"] or 0, node["id"]))
    timeline = []
    for term in output.schedule:
        timeline.append({
            "term": term.term,
            "credits": term.total_credits,
            "courses": [
                {
                    "id": scheduled.course_id,
                    "name": scheduled.name,
                    "credits": scheduled.credits,
                    "group_id": scheduled.group_id,
                }
                for scheduled in term.courses
            ],
        })

    summary_text = ""
    if output.schedule:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print_schedule(output.schedule, title=f"LỘ TRÌNH HỌC TẬP - {case_name}")
            print_group_credit_summary(output.schedule, completed, groups)
        summary_text = buf.getvalue()
        # In trực tiếp ra terminal server
        print(summary_text)

    return {
        "status": output.status,
        "elapsed_ms": round(elapsed * 1000, 2),
        "case_name": case_name,
        "cohort": cohort,
        "completed_count": len(completed),
        "courses": course_nodes,
        "edges": edges,
        "timeline": timeline,
        "limits": {
            "min_credits": min_credits,
            "max_credits": max_credits,
            "terms": num_terms,
            "terms_per_year": terms_per_year,
            "fast_track": fast_track,
            "major": major_resolved,
            "pinned_courses": pinned_courses or {},
            "excluded_courses": excluded_courses or [],
            "included_courses": included_courses or [],
        },
        "unselected_courses": output.unselected_courses,
        "error": output.error_message,
        "summary_text": summary_text,
    }


class Handler(BaseHTTPRequestHandler):
    def __init__(
        self,
        request: Any,
        client_address: tuple[str, int],
        server: ThreadingHTTPServer,
    ) -> None:
        super().__init__(request, client_address, server)

    def send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        raw_path: object = self.path
        if isinstance(raw_path, bytes):
            raw_url = raw_path.decode("utf-8", "replace")
        elif isinstance(raw_path, str):
            raw_url = raw_path
        else:
            self.send_json({"error": "Invalid request path"}, 400)
            return

        parsed_url = urlparse(raw_url)
        clean_path = parsed_url.path

        if clean_path.startswith("/api/run"):
            query = parse_qs(parsed_url.query)
            try:
                case = query.get("case", ["2"])[0]
                min_credits = int(query["min"][0]) if "min" in query else None
                max_credits = int(query["max"][0]) if "max" in query else None
                terms_per_year = (
                    int(query["tpy"][0]) if "tpy" in query
                    else (int(query["terms_per_year"][0]) if "terms_per_year" in query else None)
                )
                program = query.get("program", ["clc"])[0]
                years = int(query["years"][0]) if "years" in query else None
                terms_arg = int(query["terms"][0]) if "terms" in query else None

                major = query.get("major", query.get("cn", [None]))[0]
                ctdt = query.get("ctdt", [None])[0]
                cohort = int(query["cohort"][0]) if "cohort" in query else None

                # fast_track mặc định là False (tắt học vượt)
                fast_track_val = query.get("fast_track", query.get("fasttrack", ["0"]))[0]
                fast_track = str(fast_track_val).lower().strip() in ("1", "true", "yes", "on")

                pins = parse_pinned_courses(query.get("pin", []))
                raw_exclude = list(query.get("exclude", query.get("excluded", []))) + list(query.get("exclude_term", query.get("term_exclude", [])))
                excluded, term_excluded = parse_excluded_courses(raw_exclude)
                included = parse_course_list(query.get("include", query.get("included", [])))

                fallback_val = query.get("fallback", ["1"])[0]
                auto_fallback = str(fallback_val).lower().strip() not in ("0", "false", "no", "off")

                horizon = resolve_academic_horizon(
                    program=program,
                    years=years,
                    num_terms=terms_arg,
                    terms_per_year=terms_per_year,
                    min_credits=min_credits,
                    max_credits=max_credits,
                )
                self.send_json(solve_academic_plan_for_frontend(
                    case=case,
                    num_terms=horizon["terms"],
                    min_credits=horizon["min_credits"],
                    max_credits=horizon["max_credits"],
                    terms_per_year=horizon["terms_per_year"],
                    program=program,
                    major=major,
                    ctdt=ctdt,
                    cohort_override=cohort,
                    fast_track=fast_track,
                    pinned_courses=pins,
                    excluded_courses=excluded,
                    term_excluded_courses=term_excluded,
                    included_courses=included,
                    auto_fallback=auto_fallback,
                ))
            except Exception as error:
                self.send_json({"status": "ERROR", "error": str(error)}, 500)
            return

        relative = "index.html" if clean_path in ("/", "") else clean_path.lstrip("/")
        file_path = (FRONTEND_DIR / relative).resolve()
        if FRONTEND_DIR.resolve() not in file_path.parents and file_path != FRONTEND_DIR.resolve():
            self.send_json({"error": "Not found"}, 404)
            return
        if not file_path.is_file():
            self.send_json({"error": "Not found"}, 404)
            return

        content = file_path.read_bytes()
        mime, _ = mimetypes.guess_type(str(file_path))
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        print("%s - %s" % (self.address_string(), format % args))


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("Frontend: http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
