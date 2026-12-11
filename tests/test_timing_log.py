"""Tests for planner.timing_log and /api/log-timing HTTP endpoints."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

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

    raw_file = tmp_path / res["raw_file"]
    summary_file = tmp_path / res["summary_file"]
    assert raw_file.exists()
    assert summary_file.exists()
    assert raw_file.name.startswith("param_timing_")
    assert summary_file.name.startswith("param_timing_summary_")

    lines = [json.loads(line) for line in raw_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 4
    assert all(item["unit"] == "ms" for item in lines)

    summary = res["summary"]
    assert summary == timing_log.build_summary(lines)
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


def test_timing_logs_rotate_to_five_sessions(tmp_path):
    for session in range(7):
        raw_file = tmp_path / f"param_timing_20261210_18000{session}_000000.jsonl"
        summary_file = tmp_path / f"param_timing_summary_20261210_18000{session}_000000.log"
        raw_file.write_text("{}\n", encoding="utf-8")
        summary_file.write_text("summary\n", encoding="utf-8")
    (tmp_path / "param_timing_summary_orphan.log").write_text("orphan\n", encoding="utf-8")

    timing_log._rotate_logs(tmp_path)

    raw_files = sorted(tmp_path.glob("param_timing_*.jsonl"))
    summary_files = sorted(tmp_path.glob("param_timing_summary_*.log"))
    assert len(raw_files) == 5
    assert len(summary_files) == 5


def test_record_timing_updates_cached_summary_without_rereading_log(tmp_path, monkeypatch):
    timing_log.clear_logs(log_dir=tmp_path)
    first = {
        "case": "1",
        "major": "cntt",
        "trigger": "preset:first",
        "status": "OPTIMAL",
        "client_elapsed_ms": 100.0,
        "solver_elapsed_ms": 80.0,
    }
    timing_log.record_timing(first, log_dir=tmp_path)

    def unexpected_read(_raw_file):
        raise AssertionError("recording another timing must not reread the JSONL file")

    monkeypatch.setattr(timing_log, "_read_entries_unlocked", unexpected_read)
    result = timing_log.record_timing(
        {**first, "trigger": "preset:second", "client_elapsed_ms": 300.0},
        log_dir=tmp_path,
    )

    assert result["summary"]["total_entries"] == 2
    assert result["summary"]["all_runs"]["client"]["avg_ms"] == 200.0
    assert result["summary"]["all_runs"]["client"]["median_ms"] == 200.0


def test_timing_log_caps_entries_per_rotated_file(tmp_path, monkeypatch):
    monkeypatch.setattr(timing_log, "MAX_LOG_ENTRIES", 2, raising=False)
    timing_log.clear_logs(log_dir=tmp_path)

    for elapsed in range(5):
        timing_log.record_timing(
            {"status": "OPTIMAL", "client_elapsed_ms": float(elapsed)},
            log_dir=tmp_path,
        )

    raw_files = sorted(tmp_path.glob("param_timing_*.jsonl"))
    assert len(raw_files) == 3
    assert sorted(len(path.read_text(encoding="utf-8").splitlines()) for path in raw_files) == [1, 2, 2]


def test_timing_request_rate_limit_uses_a_sliding_window(monkeypatch):
    monkeypatch.setattr(web_app, "TIMING_RATE_LIMIT", 2, raising=False)
    monkeypatch.setattr(web_app, "TIMING_RATE_WINDOW_SECONDS", 60.0, raising=False)
    web_app._timing_requests.clear()

    assert web_app._allow_timing_request("127.0.0.1", now=10.0)
    assert web_app._allow_timing_request("127.0.0.1", now=11.0)
    assert not web_app._allow_timing_request("127.0.0.1", now=12.0)
    assert web_app._allow_timing_request("127.0.0.1", now=70.0)


def _http_request(url: str, *, method: str = "GET", body: bytes | None = None):
    req = urllib.request.Request(url, data=body, method=method)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("Content-Type", ""), err.read()


def test_http_timing_debug_gate_and_rate_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(timing_log, "LOG_DIR", tmp_path)
    monkeypatch.delenv("PLANNER_DEBUG", raising=False)
    monkeypatch.delenv("PLANNER_TIMING_LOG", raising=False)
    monkeypatch.setattr(web_app, "ENABLE_TIMING_LOG", False)
    monkeypatch.setattr(web_app, "TIMING_RATE_LIMIT", 1, raising=False)
    monkeypatch.setattr(web_app, "TIMING_RATE_WINDOW_SECONDS", 60.0, raising=False)
    web_app._timing_requests.clear()
    existing_raw = tmp_path / "param_timing_20261210_000000_000000.jsonl"
    existing_raw.write_text(
        json.dumps({"status": "OPTIMAL", "client_elapsed_ms": 12.0}) + "\n",
        encoding="utf-8",
    )
    payload = json.dumps({"status": "OPTIMAL", "client_elapsed_ms": 10.0}).encode("utf-8")

    server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        disabled_status, _, disabled_body = _http_request(
            f"{base}/api/log-timing", method="POST", body=payload,
        )
        assert disabled_status == 200
        assert json.loads(disabled_body)["disabled"] is True
        summary_status, _, summary_body = _http_request(f"{base}/api/log-timing")
        assert summary_status == 200
        assert json.loads(summary_body) == {"ok": True, "disabled": True}
        assert list(tmp_path.glob("param_timing_*.jsonl")) == [existing_raw]
        assert not list(tmp_path.glob("param_timing_summary_*.log"))

        monkeypatch.setenv("PLANNER_DEBUG", "1")
        accepted_status, _, _ = _http_request(f"{base}/api/log-timing", method="POST", body=payload)
        limited_status, _, _ = _http_request(f"{base}/api/log-timing", method="POST", body=payload)
        assert accepted_status == 200
        assert limited_status == 429
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_http_timing_enabled_via_dedicated_flag(tmp_path, monkeypatch):
    monkeypatch.delenv("PLANNER_DEBUG", raising=False)
    monkeypatch.delenv("PLANNER_TIMING_LOG", raising=False)
    assert web_app.ENABLE_TIMING_LOG is False
    monkeypatch.setattr(web_app, "ENABLE_TIMING_LOG", False)
    assert web_app._timing_logging_enabled() is False

    monkeypatch.setattr(timing_log, "LOG_DIR", tmp_path)
    web_app._timing_requests.clear()
    monkeypatch.setenv("PLANNER_TIMING_LOG", "1")
    assert web_app._timing_logging_enabled() is True

    server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        post_status, _, post_body = _http_request(
            f"{base}/api/log-timing",
            method="POST",
            body=json.dumps({
                "source": "test-http",
                "trigger": "slider:w1",
                "case": "2",
                "major": "cntt",
                "status": "OPTIMAL",
                "client_elapsed_ms": 142.5,
                "solver_elapsed_ms": 120.0,
                "cache_hit": False,
            }).encode("utf-8"),
        )
        assert post_status == 200
        post_data = json.loads(post_body.decode("utf-8"))
        assert post_data["ok"] is True
        assert (tmp_path / post_data["raw_file"]).exists()
        assert (tmp_path / post_data["summary_file"]).exists()

        get_status, _, get_body = _http_request(f"{base}/api/log-timing")
        assert get_status == 200
        get_data = json.loads(get_body.decode("utf-8"))
        assert get_data["summary"]["cold_entries"] == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    monkeypatch.delenv("PLANNER_TIMING_LOG", raising=False)
    monkeypatch.setattr(web_app, "ENABLE_TIMING_LOG", True)
    assert web_app._timing_logging_enabled() is True


def test_http_timing_endpoints_and_cache_hit(tmp_path, monkeypatch):
    monkeypatch.setattr(timing_log, "LOG_DIR", tmp_path)
    monkeypatch.setenv("PLANNER_DEBUG", "1")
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
        assert (tmp_path / post_data["raw_file"]).exists()
        assert (tmp_path / post_data["summary_file"]).exists()

        get_status, _, get_body = _http_request(f"{base}/api/log-timing")
        assert get_status == 200
        get_data = json.loads(get_body.decode("utf-8"))
        assert get_data["summary"]["cold_entries"] == 1
        assert get_data["summary"]["cold_solves"]["client"]["avg_ms"] == 142.5
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_oversized_entry_is_bounded():
    entry = timing_log.normalize_entry({
        "client_elapsed_ms": 1.0,
        "case": "x" * 60000,
        "query": "ư" * 60000,
        "error": "e" * 60000,
        "params": {f"k{i}": "ư" * 5000 for i in range(100)},
    })
    assert len(json.dumps(entry, ensure_ascii=False).encode("utf-8")) <= timing_log.MAX_ENTRY_BYTES


def test_restart_resumes_latest_log(tmp_path):
    timing_log.clear_logs(log_dir=tmp_path)
    first = timing_log.record_timing({"client_elapsed_ms": 1.0}, log_dir=tmp_path)
    timing_log._active_paths.clear()  # simulate a server restart
    timing_log._states.clear()
    second = timing_log.record_timing({"client_elapsed_ms": 3.0}, log_dir=tmp_path)

    assert second["raw_file"] == first["raw_file"]
    assert second["summary"]["total_entries"] == 2
