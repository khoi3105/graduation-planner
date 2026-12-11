"""Tests for planner.timing_log and /api/log-timing HTTP endpoints."""
from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import web_app
from planner import service, timing_log


def test_compute_stats_empty_and_values():
    empty = timing_log.compute_stats([])
    assert empty["count"] == 0
    assert empty["unit"] == "ms"
    assert empty["avg_ms"] is None
    assert empty["min_ms"] is None
    assert empty["max_ms"] is None

    single = timing_log.compute_stats([125.0])
    assert single["count"] == 1
    assert single["avg_ms"] == 125.0
    assert single["min_ms"] == 125.0
    assert single["max_ms"] == 125.0
    assert single["avg_s"] == 0.125

    multi = timing_log.compute_stats([100.0, 250.0, 400.0])
    assert multi["count"] == 3
    assert multi["avg_ms"] == 250.0
    assert multi["min_ms"] == 100.0
    assert multi["max_ms"] == 400.0
    assert multi["median_ms"] == 250.0
    assert multi["avg_s"] == 0.25
    assert multi["min_s"] == 0.1
    assert multi["max_s"] == 0.4


def test_record_timing_and_summary(tmp_path):
    timing_log.record_timing(
        {
            "source": "frontend",
            "trigger": "preset:default",
            "case": "1",
            "major": "cntt",
            "cohort": 2025,
            "params": {"terms": 12, "min": 10, "max": 20, "c_ideal": 20, "m1": 10000, "m2": 100},
            "status": "OPTIMAL",
            "client_elapsed_ms": 120.0,
            "solver_elapsed_ms": 110.0,
            "cache_hit": False,
        },
        log_dir=tmp_path,
    )
    timing_log.record_timing(
        {
            "source": "frontend",
            "trigger": "preset:balanced",
            "case": "2",
            "major": "cntt",
            "cohort": 2025,
            "params": {"terms": 12, "min": 10, "max": 18, "c_ideal": 14, "m1": 1, "m2": 2000},
            "status": "OPTIMAL",
            "client_elapsed_ms": 300.0,
            "solver_elapsed_ms": 280.0,
            "cache_hit": False,
        },
        log_dir=tmp_path,
    )
    timing_log.record_timing(
        {
            "source": "frontend",
            "trigger": "slider:max",
            "case": "3",
            "major": "ktpm",
            "cohort": 2026,
            "params": {"terms": 12, "min": 10, "max": 22, "c_ideal": 20, "m1": 10000, "m2": 100},
            "status": "OPTIMAL",
            "client_elapsed_ms": 180.0,
            "solver_elapsed_ms": 165.0,
            "cache_hit": False,
        },
        log_dir=tmp_path,
    )
    res = timing_log.record_timing(
        {
            "source": "frontend",
            "trigger": "preset:default",
            "case": "1",
            "major": "cntt",
            "status": "OPTIMAL",
            "client_elapsed_ms": 2.0,
            "solver_elapsed_ms": 110.0,
            "client_cache_hit": True,
        },
        log_dir=tmp_path,
    )

    raw_file = tmp_path / timing_log.RAW_FILENAME
    summary_file = tmp_path / timing_log.SUMMARY_FILENAME
    assert raw_file.exists()
    assert summary_file.exists()

    lines = [json.loads(line) for line in raw_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 4
    assert all(item["unit"] == "ms" for item in lines)

    summary = res["summary"]
    assert summary["total_entries"] == 4
    assert summary["cold_entries"] == 3
    assert summary["cache_hit_entries"] == 1
    assert summary["cold_solves"]["client"]["avg_ms"] == 200.0
    assert summary["cold_solves"]["client"]["min_ms"] == 120.0
    assert summary["cold_solves"]["client"]["max_ms"] == 300.0
    assert summary["all_runs"]["client"]["min_ms"] == 2.0
    assert "1" in summary["by_case"] and "2" in summary["by_case"] and "3" in summary["by_case"]

    summary_text = summary_file.read_text(encoding="utf-8")
    assert "milliseconds (ms)" in summary_text
    assert "Avg (ms)" in summary_text
    assert "Min (ms)" in summary_text
    assert "Max (ms)" in summary_text
    assert "preset:balanced" in summary_text


def _http_request(url: str, *, method: str = "GET", body: bytes | None = None):
    req = urllib.request.Request(url, data=body, method=method)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("Content-Type", ""), err.read()


def test_http_timing_endpoints_disabled_by_default(tmp_path, monkeypatch):
    if os.environ.get("PLANNER_TIMING_LOG") != "1":
        assert web_app.ENABLE_TIMING_LOG is False

    monkeypatch.setattr(web_app, "ENABLE_TIMING_LOG", False)
    monkeypatch.setattr(timing_log, "LOG_DIR", tmp_path)

    server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.Handler)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    try:
        post_status, _, post_body = _http_request(
            f"{base}/api/log-timing",
            method="POST",
            body=json.dumps({"client_elapsed_ms": 50}).encode("utf-8"),
        )
        assert post_status == 404
        assert json.loads(post_body.decode("utf-8"))["status"] == "ERROR"

        get_status, _, get_body = _http_request(f"{base}/api/log-timing")
        assert get_status == 404
        assert json.loads(get_body.decode("utf-8"))["status"] == "ERROR"

        assert not (tmp_path / timing_log.RAW_FILENAME).exists()
        assert not (tmp_path / timing_log.SUMMARY_FILENAME).exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_http_timing_endpoints_and_cache_hit(tmp_path, monkeypatch):
    monkeypatch.setattr(web_app, "ENABLE_TIMING_LOG", True)
    monkeypatch.setattr(timing_log, "LOG_DIR", tmp_path)
    with service._results._lock:
        service._results._items.clear()

    server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.Handler)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    try:
        status, ctype, _ = _http_request(f"{base}/js/timing.js")
        assert status == 200
        assert "javascript" in ctype

        # Invalid POST bodies return 400
        bad_status, _, _ = _http_request(f"{base}/api/log-timing", method="POST", body=b"{not-json")
        assert bad_status == 400
        neg_status, _, _ = _http_request(
            f"{base}/api/log-timing",
            method="POST",
            body=json.dumps({"client_elapsed_ms": -5}).encode("utf-8"),
        )
        assert neg_status == 400
        big_status, _, _ = _http_request(
            f"{base}/api/log-timing",
            method="POST",
            body=b" " * (web_app.MAX_LOG_BODY_BYTES + 1),
        )
        assert big_status == 413

        # Run /api/run twice with unique params to verify cache_hit flag
        run_url = f"{base}/api/run?case=2&major=cntt&w1=13&w2=7"
        s1, _, b1 = _http_request(run_url)
        assert s1 == 200
        p1 = json.loads(b1.decode("utf-8"))
        assert p1["cache_hit"] is False

        s2, _, b2 = _http_request(run_url)
        assert s2 == 200
        p2 = json.loads(b2.decode("utf-8"))
        assert p2["cache_hit"] is True

        # Record timing via POST and verify via GET
        post_status, _, post_body = _http_request(
            f"{base}/api/log-timing",
            method="POST",
            body=json.dumps(
                {
                    "source": "test-http",
                    "trigger": "slider:w1",
                    "case": "2",
                    "major": "cntt",
                    "status": p1["status"],
                    "client_elapsed_ms": 142.5,
                    "solver_elapsed_ms": p1["elapsed_ms"],
                    "cache_hit": False,
                }
            ).encode("utf-8"),
        )
        assert post_status == 200
        post_data = json.loads(post_body.decode("utf-8"))
        assert post_data["ok"] is True
        assert (tmp_path / timing_log.RAW_FILENAME).exists()
        assert (tmp_path / timing_log.SUMMARY_FILENAME).exists()

        get_status, _, get_body = _http_request(f"{base}/api/log-timing")
        assert get_status == 200
        get_data = json.loads(get_body.decode("utf-8"))
        assert get_data["summary"]["cold_entries"] == 1
        assert get_data["summary"]["cold_solves"]["client"]["avg_ms"] == 142.5
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
