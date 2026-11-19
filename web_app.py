#!/usr/bin/env python3
from __future__ import annotations

import json
import mimetypes
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mvp.convert_data import load_curriculum_and_offerings
from mvp.schema import SolverConfig
from constraints_engine import solve_academic_plan
from tests.cases import get_test_case


ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"


def solve_academic_plan_for_frontend(case="2", num_terms=12, min_credits=10, max_credits=20):
    mvp = ROOT / "mvp"
    groups, courses = load_curriculum_and_offerings(
        ctdt_path=mvp / "ctdt_test_cn_cntt.json",
        mo_hp_path=mvp / "ke_hoach_mo_hp.json",
        dependencies_path=mvp / "dependencies.json",
        filter_no_offerings=True,
    )
    _, all_courses = load_curriculum_and_offerings(
        ctdt_path=mvp / "ctdt_test_cn_cntt.json",
        mo_hp_path=mvp / "ke_hoach_mo_hp.json",
        dependencies_path=mvp / "dependencies.json",
        filter_no_offerings=False,
    )
    completed, case_name, cohort = get_test_case(str(case))
    config = SolverConfig(
        min_credits_per_term=min_credits,
        max_credits_per_term=max_credits,
        max_terms=num_terms,
        completed_courses=list(completed.keys()),
    )

    started = time.perf_counter()
    output = solve_academic_plan(
        groups=groups,
        courses=courses,
        config=config,
        cohort=cohort,
        completed_courses=completed,
        constraint_mask="111111111",
        num_terms=num_terms,
        terms_per_year=3,
        allow_fast_track=True,
        time_limit_seconds=15.0,
        num_workers=4,
        auto_fallback=False,
    )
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
        },
        "unselected_courses": output.unselected_courses,
        "error": output.error_message,
    }


class Handler(BaseHTTPRequestHandler):
    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/run"):
            from urllib.parse import parse_qs, urlparse
            query = parse_qs(urlparse(self.path).query)
            try:
                case = query.get("case", ["2"])[0]
                num_terms = int(query.get("terms", ["12"])[0])
                min_credits = int(query.get("min", ["10"])[0])
                max_credits = int(query.get("max", ["20"])[0])
                self.send_json(solve_academic_plan_for_frontend(
                    case=case,
                    num_terms=num_terms,
                    min_credits=min_credits,
                    max_credits=max_credits,
                ))
            except Exception as error:
                self.send_json({"status": "ERROR", "error": str(error)}, 500)
            return

        relative = "index.html" if self.path in ("/", "") else self.path.lstrip("/")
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

    def log_message(self, format, *args):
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
