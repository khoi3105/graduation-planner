#!/usr/bin/env python3
"""HTTP entry point: serves the static frontend and the /api/run endpoint."""
from __future__ import annotations

import argparse
import json
import logging
import math
import mimetypes
import os
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import TextIOWrapper
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from planner.debug import debug_enabled
from planner.request import BadRequest, PlanRequest
from planner.service import solve_plan
from planner.timing_log import record_timing, summarize_log

log = logging.getLogger("planner.web")

FRONTEND_DIR = (Path(__file__).resolve().parent / "frontend").resolve()
API_RUN_PATH = "/api/run"
API_TIMING_LOG_PATH = "/api/log-timing"
MAX_LOG_BODY_BYTES = 65536
TIMING_RATE_LIMIT = 60
TIMING_RATE_WINDOW_SECONDS = 60.0
_MAX_TIMING_CLIENTS = 1024
_timing_requests: dict[str, deque[float]] = {}
_timing_rate_lock = threading.Lock()
# Raw exception text can leak paths and internals, so it is only sent when explicitly enabled.
EXPOSE_ERRORS = debug_enabled()


def _allow_timing_request(client_ip: str, *, now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    cutoff = now - TIMING_RATE_WINDOW_SECONDS
    with _timing_rate_lock:
        for address, timestamps in list(_timing_requests.items()):
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if not timestamps:
                _timing_requests.pop(address, None)

        timestamps = _timing_requests.get(client_ip)
        if TIMING_RATE_LIMIT <= 0 or (timestamps is not None and len(timestamps) >= TIMING_RATE_LIMIT):
            return False
        if timestamps is None:
            if len(_timing_requests) >= _MAX_TIMING_CLIENTS:
                _timing_requests.pop(next(iter(_timing_requests)))
            timestamps = deque()
            _timing_requests[client_ip] = timestamps
        timestamps.append(now)
        return True


ENABLE_TIMING_LOG = False


def _timing_logging_enabled() -> bool:
    return ENABLE_TIMING_LOG or os.environ.get("PLANNER_TIMING_LOG") == "1" or debug_enabled()


class Handler(BaseHTTPRequestHandler):
    # noinspection PyShadowingBuiltins
    def log_message(self, format: str, *args: Any) -> None:
        if debug_enabled():
            super().log_message(format, *args)

    # noinspection PyPep8Naming
    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path.startswith(API_RUN_PATH):
            self._handle_run(url.query)
        elif url.path == API_TIMING_LOG_PATH:
            if _timing_logging_enabled():
                self.send_json(summarize_log())
            else:
                self.send_json({"ok": True, "disabled": True})
        else:
            self._serve_static(url.path)

    # noinspection PyPep8Naming
    def do_POST(self) -> None:
        url = urlparse(self.path)
        if url.path != API_TIMING_LOG_PATH:
            self.send_json({"status": "ERROR", "error": "Not found"}, 404)
            return
        self._handle_log_timing()

    def _handle_log_timing(self) -> None:
        if not _timing_logging_enabled():
            self.send_json({"ok": True, "disabled": True})
            return
        client_ip = self.client_address[0] if self.client_address else "unknown"
        if not _allow_timing_request(client_ip):
            retry_after = str(max(1, math.ceil(TIMING_RATE_WINDOW_SECONDS)))
            self.send_json(
                {"status": "ERROR", "error": "Timing log rate limit exceeded."},
                429,
                headers={"Retry-After": retry_after},
            )
            return

        raw_len = self.headers.get("Content-Length") or ""
        try:
            length = int(raw_len) if raw_len else -1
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
        # noinspection PyBroadException
        except Exception as error:  # noqa: BLE001
            if debug_enabled():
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
        # noinspection PyBroadException
        except Exception as error:  # noqa: BLE001 - last line of defence for the API
            if debug_enabled():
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

    def send_json(self, payload: Any, status: int = 200, *, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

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
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8000))
    parser.add_argument(
        "--enable-timing-log",
        action="store_true",
        default=ENABLE_TIMING_LOG or os.environ.get("PLANNER_TIMING_LOG") == "1",
        help="Enable /api/log-timing endpoints (or set PLANNER_TIMING_LOG=1 or PLANNER_DEBUG=1).",
    )
    args = parser.parse_args()
    ENABLE_TIMING_LOG = args.enable_timing_log

    if sys.platform == "win32" and isinstance(sys.stdout, TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")

    logging.basicConfig(
        level=logging.DEBUG if debug_enabled() else logging.CRITICAL,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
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
