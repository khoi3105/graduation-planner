#!/usr/bin/env python3
"""Benchmark parameter-change -> solver response timings across multiple test cases via HTTP."""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import web_app
from planner import service, timing_log

CASE_CONFIGS = [
    ("1", 2025),
    ("2", 2025),
    ("3", 2026),
    ("4", 2025),
    ("5", 2026),
]

PARAM_SCENARIOS = [
    (
        "preset:default",
        {"terms": 12, "min": 10, "max": 20, "c_ideal": 20, "m1": 10000, "m2": 100, "w1": 10, "w2": 5},
    ),
    (
        "preset:balanced",
        {"terms": 12, "min": 10, "max": 18, "c_ideal": 14, "m1": 1, "m2": 2000, "w1": 10, "w2": 5},
    ),
    (
        "preset:light",
        {"terms": 12, "min": 10, "max": 14, "c_ideal": 10, "m1": 0, "m2": 2000, "w1": 10, "w2": 5},
    ),
    (
        "slider:max",
        {"terms": 12, "min": 10, "max": 22, "c_ideal": 20, "m1": 10000, "m2": 100, "w1": 10, "w2": 5},
    ),
    (
        "slider:terms",
        {"terms": 15, "min": 10, "max": 18, "c_ideal": 16, "m1": 10000, "m2": 100, "w1": 10, "w2": 5},
    ),
    (
        "slider:weights",
        {"terms": 12, "min": 12, "max": 20, "c_ideal": 18, "m1": 5000, "m2": 500, "w1": 20, "w2": 10},
    ),
]

ALL_MAJORS = ["cntt", "ktpm", "khmt", "httt", "attt", "khdl", "cngt", "mmt_vt", "tgmt"]


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post_json(url: str, payload: dict) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--majors", default="all", help="comma-separated majors or 'all' (default)")
    args = parser.parse_args()
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    with service._results._lock:
        service._results._items.clear()
    timing_log.clear_logs()

    majors = ALL_MAJORS if args.majors == "all" else [m.strip() for m in args.majors.split(",") if m.strip()]
    unknown = [m for m in majors if m not in ALL_MAJORS]
    if unknown:
        print(f"Unknown major(s): {unknown}; valid: {ALL_MAJORS}")
        return 2

    # Full matrix: every major x every test case x every parameter trigger.
    runs: list[tuple[str, int, str, str, dict[str, int]]] = []
    for major in majors:
        for case_id, cohort in CASE_CONFIGS:
            for trigger, params in PARAM_SCENARIOS:
                runs.append((case_id, cohort, major, trigger, params))

    total = len(runs)
    last_summary = None
    prev_timing_enabled = web_app.ENABLE_TIMING_LOG
    web_app.ENABLE_TIMING_LOG = True
    server = None
    thread = None
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.Handler)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        for idx, (case_id, cohort, major, trigger, params) in enumerate(runs, start=1):
            query_dict = {
                "case": case_id,
                "program": "clc",
                "cohort": str(cohort),
                "major": major,
                **{k: str(v) for k, v in params.items()},
            }
            query_str = urllib.parse.urlencode(query_dict)
            t0 = time.perf_counter()
            plan_payload = _get_json(f"{base}/api/run?{query_str}")
            client_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            solver_ms = plan_payload.get("elapsed_ms")
            cache_hit = bool(plan_payload.get("cache_hit", False))
            status = str(plan_payload.get("status", "UNKNOWN"))

            last_summary = _post_json(
                f"{base}/api/log-timing",
                {
                    "source": "benchmark-http",
                    "trigger": trigger,
                    "case": case_id,
                    "major": major,
                    "cohort": cohort,
                    "params": params,
                    "status": status,
                    "client_elapsed_ms": client_ms,
                    "solver_elapsed_ms": solver_ms,
                    "client_cache_hit": False,
                    "server_cache_hit": cache_hit,
                    "cache_hit": cache_hit,
                    "query": query_str,
                },
            )
            print(
                f"[{idx:>2}/{total}] case={case_id} major={major:<5} {trigger:<28} -> "
                f"status={status:<10} client={client_ms:>7.2f} ms | solver={solver_ms} ms"
            )
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=5)
        web_app.ENABLE_TIMING_LOG = prev_timing_enabled

    if last_summary:
        cold_c = last_summary["summary"]["cold_solves"]["client"]
        cold_s = last_summary["summary"]["cold_solves"]["solver"]
        print("\n=== TỔNG KẾT BENCHMARK (ĐƠN VỊ: ms & s) ===")
        print(f"Thư mục log     : {last_summary['log_dir']}")
        print(f"File chi tiết   : {last_summary['raw_file']}")
        print(f"File tổng kết   : {last_summary['summary_file']}")
        print(
            f"Client End-to-End (n={cold_c['count']}): "
            f"Avg={cold_c['avg_ms']} ms ({cold_c['avg_s']} s) | "
            f"Min={cold_c['min_ms']} ms ({cold_c['min_s']} s) | "
            f"Max={cold_c['max_ms']} ms ({cold_c['max_s']} s)"
        )
        print(
            f"CP-SAT Solver     (n={cold_s['count']}): "
            f"Avg={cold_s['avg_ms']} ms ({cold_s['avg_s']} s) | "
            f"Min={cold_s['min_ms']} ms ({cold_s['min_s']} s) | "
            f"Max={cold_s['max_ms']} ms ({cold_s['max_s']} s)"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
