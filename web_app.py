#!/usr/bin/env python3
"""HTTP entry point: serves the static frontend and the /api/run endpoint."""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import mimetypes
import os
import sys
from io import TextIOWrapper
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from planner.request import (
    BadRequest,
    PlanRequest,
    parse_pins,
    parse_course_list,
    parse_excluded_courses,
    resolve_horizon,
)
from planner.service import solve_plan
from planner.sources import expand_offered_terms  # noqa: F401 - re-exported for existing imports
from planner.timing_log import record_timing, summarize_log

log = logging.getLogger("planner.web")

FRONTEND_DIR = (Path(__file__).resolve().parent / "frontend").resolve()
API_RUN_PATH = "/api/run"
API_TIMING_LOG_PATH = "/api/log-timing"
MAX_LOG_BODY_BYTES = 65536
# Raw exception text can leak paths and internals, so it is only sent when explicitly enabled.
EXPOSE_ERRORS = os.environ.get("PLANNER_DEBUG") == "1"
# Timing telemetry re-reads the JSONL file and rewrites the summary on every POST, so keep it opt-in.
ENABLE_TIMING_LOG = os.environ.get("PLANNER_TIMING_LOG") == "1"
TIMING_DISABLED_MSG = "Timing log is disabled. Set PLANNER_TIMING_LOG=1 or pass --enable-timing-log to enable."


# --- backwards-compatible names -------------------------------------------------------------
# These used to live in this module and are still imported from here (tests, scripts). New code
# should use the planner package directly.

def resolve_academic_horizon(program="clc", years=None, num_terms=None, terms_per_year=None,
                             min_credits=None, max_credits=None) -> dict:
    """Dict form of planner.request.resolve_horizon; raises ValueError (BadRequest) on bad input."""
    horizon = resolve_horizon(PlanRequest(
        program=program, years=years, terms=num_terms, terms_per_year=terms_per_year,
        min_credits=min_credits, max_credits=max_credits,
    ))
    return dataclasses.asdict(horizon)


def parse_pinned_courses(pin_raw_list) -> dict:
    return dict(parse_pins(pin_raw_list))


def solve_academic_plan_for_frontend(case="2", num_terms=None, min_credits=None, max_credits=None,
                                     terms_per_year=None, program="clc", years=None,
                                     major=None, ctdt=None, cohort_override=None,
                                     fast_track=False, pinned_courses=None,
                                     excluded_courses=None, term_excluded_courses=None,
                                     included_courses=None,
                                     auto_fallback=True) -> dict:
    """Backwards-compatible wrapper calling planner.service.solve_plan."""
    pinned_tuple = tuple(sorted((pinned_courses or {}).items()))
    excluded_tuple = tuple(sorted(excluded_courses or []))
    included_tuple = tuple(sorted(included_courses or []))
    term_ex_list = []
    for cid, terms in (term_excluded_courses or {}).items():
        if isinstance(terms, (list, tuple, set)):
            for t in terms:
                term_ex_list.append((cid, int(t)))
        elif isinstance(terms, (int, str)):
            term_ex_list.append((cid, int(terms)))
    term_ex_tuple = tuple(sorted(term_ex_list))

    request = PlanRequest(
        case=str(case),
        program=program,
        years=years,
        terms=num_terms,
        terms_per_year=terms_per_year,
        min_credits=min_credits,
        max_credits=max_credits,
        major=major,
        ctdt=ctdt,
        cohort=cohort_override,
        fast_track=fast_track,
        auto_fallback=auto_fallback,
        pinned=pinned_tuple,
        excluded=excluded_tuple,
        term_excluded=term_ex_tuple,
        included=included_tuple,
    )
    return solve_plan(request)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path == API_RUN_PATH or url.path.startswith("/api/run"):
            self._handle_run(url.query)
        elif url.path == API_TIMING_LOG_PATH:
            if not ENABLE_TIMING_LOG:
                self.send_json({"status": "ERROR", "error": TIMING_DISABLED_MSG}, 404)
                return
            self.send_json(summarize_log())
        else:
            self._serve_static(url.path)

    def do_POST(self) -> None:
        url = urlparse(self.path)
        if url.path != API_TIMING_LOG_PATH:
            self.send_json({"status": "ERROR", "error": "Not found"}, 404)
            return
        if not ENABLE_TIMING_LOG:
            self.send_json({"status": "ERROR", "error": TIMING_DISABLED_MSG}, 404)
            return
        self._handle_log_timing()

    def _handle_log_timing(self) -> None:
        raw_len = self.headers.get("Content-Length")
        try:
            length = int(raw_len) if raw_len is not None else -1
        except ValueError:
            self.send_json({"status": "ERROR", "error": "Invalid Content-Length header."}, 400)
            return
        if length < 0:
            self.send_json({"status": "ERROR", "error": "Missing or negative Content-Length header."}, 400)
            return
        if length > MAX_LOG_BODY_BYTES:
            self.send_json({"status": "ERROR", "error": "Payload too large."}, 413)
            return

        raw_body = self.rfile.read(length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json({"status": "ERROR", "error": "Invalid UTF-8 JSON body."}, 400)
            return

        try:
            result = record_timing(payload)
        except ValueError as error:
            self.send_json({"status": "ERROR", "error": str(error)}, 400)
        except Exception as error:  # noqa: BLE001
            log.exception("Timing log request failed: %s", self.path)
            message = str(error) if EXPOSE_ERRORS else "Internal error while recording timing log."
            self.send_json({"status": "ERROR", "error": message}, 500)
        else:
            self.send_json(result, 200)

    def _handle_run(self, query_string: str) -> None:
        try:
            payload = solve_plan(PlanRequest.from_query(parse_qs(query_string)))
        except BadRequest as error:
            self.send_json({"status": "ERROR", "error": str(error)}, 400)
        except Exception as error:  # noqa: BLE001 - last line of defence for the API
            log.exception("Plan request failed: %s", self.path)
            message = str(error) if EXPOSE_ERRORS else "Internal error while building the plan."
            self.send_json({"status": "ERROR", "error": message}, 500)
        else:
            self.send_json(payload)

    def _serve_static(self, url_path: str) -> None:
        relative = unquote(url_path).lstrip("/") or "index.html"
        file_path: Path | None = None
        try:
            candidate = (FRONTEND_DIR / relative).resolve()
            if candidate.is_dir():  # "/simple/" -> "/simple/index.html"
                candidate = (candidate / "index.html").resolve()
            if candidate.is_relative_to(FRONTEND_DIR) and candidate.is_file():
                file_path = candidate
        except (OSError, ValueError):
            pass

        if file_path is None:
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return

        mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime += "; charset=utf-8"
        self._send(200, file_path.read_bytes(), mime)

    def send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    global ENABLE_TIMING_LOG
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--enable-timing-log",
        action="store_true",
        default=ENABLE_TIMING_LOG,
        help="Enable /api/log-timing endpoints (or set PLANNER_TIMING_LOG=1).",
    )
    args = parser.parse_args()
    ENABLE_TIMING_LOG = args.enable_timing_log

    if sys.platform == "win32" and isinstance(sys.stdout, TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Frontend: http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
