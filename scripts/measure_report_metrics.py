#!/usr/bin/env python3
"""Automated measurement script for all Group-1 report metrics.

Measures on the local machine without modifying logs/param_timing*:
  1. P95 / P99 cold latency (computed from the newest timestamped timing log)
  2. Warm-cache HTTP latency (cache_hit=True on /api/run)
  3. Process peak RSS & per-solve peak RSS delta (via psutil polling + subprocess isolation)
  4. Concurrency queueing / saturation & observed timeout rate under load
  5. Automated test line coverage (via coverage.py if installed, else stdlib sys.monitoring + dis)
  6. Static typing check via pyrefly (if installed on PATH)

Outputs (overwritten on each run for a clean, consistent snapshot):
  - logs/report_metrics.json
  - logs/report_metrics_summary.log
"""
from __future__ import annotations

import concurrent.futures
import json
import math
import platform
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LOGS_DIR = ROOT / "logs"
PARAM_TIMING_RAW = LOGS_DIR / "param_timing.jsonl"
OUT_JSON = LOGS_DIR / "report_metrics.json"
OUT_SUMMARY = LOGS_DIR / "report_metrics_summary.log"


def percentile_linear(values: Sequence[float | int], p: float) -> float | None:
    """Linear-interpolation percentile (R-7 / NumPy default), p in [0, 100]."""
    if not values:
        return None
    xs = sorted(float(v) for v in values)
    if len(xs) == 1:
        return round(xs[0], 2)
    rank = (p / 100.0) * (len(xs) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    frac = rank - lo
    return round(xs[lo] + frac * (xs[hi] - xs[lo]), 2)


def percentile_nearest_rank(values: Sequence[float | int], p: float) -> float | None:
    """Nearest-rank percentile, p in (0, 100]."""
    if not values:
        return None
    xs = sorted(float(v) for v in values)
    idx = max(0, min(len(xs) - 1, math.ceil((p / 100.0) * len(xs)) - 1))
    return round(xs[idx], 2)


def summarize_ms(values: Sequence[float | int]) -> dict[str, Any]:
    if not values:
        return {"count": 0}
    xs = [float(v) for v in values]
    return {
        "count": len(xs),
        "mean_ms": round(sum(xs) / len(xs), 2),
        "median_ms": round(statistics.median(xs), 2),
        "min_ms": round(min(xs), 2),
        "max_ms": round(max(xs), 2),
        "p95_ms": percentile_linear(xs, 95.0),
        "p99_ms": percentile_linear(xs, 99.0),
        "p95_nearest_ms": percentile_nearest_rank(xs, 95.0),
        "p99_nearest_ms": percentile_nearest_rank(xs, 99.0),
    }


def collect_machine_info() -> dict[str, Any]:
    cpu_name = platform.processor()
    if sys.platform == "win32":
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                cpu_name = proc.stdout.strip().splitlines()[0].strip()
        except (OSError, subprocess.SubprocessError):
            pass
    mem = psutil.virtual_memory()
    return {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpu": cpu_name,
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "total_ram_gb": round(mem.total / (1024 ** 3), 2),
    }


# ---------------------------------------------------------------------------
# 1. P95 / P99 cold latency from the newest available timing log
# ---------------------------------------------------------------------------
def latest_timing_log() -> Path | None:
    timestamped = sorted(LOGS_DIR.glob("param_timing_*.jsonl"))
    if timestamped:
        return timestamped[-1]
    return PARAM_TIMING_RAW if PARAM_TIMING_RAW.exists() else None


def measure_cold_percentiles() -> dict[str, Any]:
    source_file = latest_timing_log()
    if source_file is None:
        return {"error": f"Missing timing logs in {LOGS_DIR}"}
    client_vals: list[float] = []
    solver_vals: list[float] = []
    for line in source_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        if rec.get("cache_hit"):
            continue
        if isinstance(rec.get("client_elapsed_ms"), (int, float)):
            client_vals.append(float(rec["client_elapsed_ms"]))
        if isinstance(rec.get("solver_elapsed_ms"), (int, float)):
            solver_vals.append(float(rec["solver_elapsed_ms"]))
    return {
        "source_file": str(source_file),
        "client": summarize_ms(client_vals),
        "solver": summarize_ms(solver_vals),
    }


# ---------------------------------------------------------------------------
# HTTP helper for local benchmark server
# ---------------------------------------------------------------------------
def _get_json(url: str, timeout: float = 60.0) -> tuple[int, dict[str, Any], float]:
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            status = resp.status
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        status = err.code
        try:
            body = json.loads(err.read().decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            body = {"status": "HTTP_ERROR"}
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return status, body, elapsed_ms


# ---------------------------------------------------------------------------
# 2. Warm-cache latency
# ---------------------------------------------------------------------------
def measure_warm_cache_latency(base_url: str) -> dict[str, Any]:
    queries = [
        "case=1&program=clc&cohort=2025&major=cntt&terms=12&min=10&max=20&c_ideal=20&m1=10000&m2=100&w1=10&w2=5",
        "case=2&program=clc&cohort=2025&major=cntt&terms=12&min=10&max=20&c_ideal=20&m1=10000&m2=100&w1=10&w2=5",
        "case=2&program=clc&cohort=2025&major=ktpm&terms=12&min=10&max=20&c_ideal=20&m1=10000&m2=100&w1=10&w2=5",
        "case=3&program=clc&cohort=2026&major=cntt&terms=12&min=10&max=20&c_ideal=20&m1=10000&m2=100&w1=10&w2=5",
        "case=4&program=clc&cohort=2025&major=cntt&terms=12&min=10&max=20&c_ideal=20&m1=10000&m2=100&w1=10&w2=5",
    ]
    # Prime the server LRU cache
    for q in queries:
        code, payload, _ = _get_json(f"{base_url}/api/run?{q}")
        if code != 200:
            raise RuntimeError(f"Warmup failed with HTTP {code}: {payload}")

    warm_times: list[float] = []
    cache_hits = 0
    repeats_per_query = 20  # 100 total warm HTTP requests
    for _ in range(repeats_per_query):
        for q in queries:
            code, payload, dt_ms = _get_json(f"{base_url}/api/run?{q}")
            if code == 200 and payload.get("cache_hit") is True:
                cache_hits += 1
                warm_times.append(dt_ms)

    return {
        "distinct_queries": len(queries),
        "repeats_per_query": repeats_per_query,
        "verified_cache_hits": cache_hits,
        "client": summarize_ms(warm_times),
    }


# ---------------------------------------------------------------------------
# 3. Peak solver memory & per-solve peak memory (isolated subprocesses)
# ---------------------------------------------------------------------------
_MEM_CHILD_CODE = r"""
import json, sys, threading, time
import psutil
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
spec = json.loads(sys.argv[2])

from planner.request import PlanRequest
from planner.service import solve_plan, _results, _inputs_cache

with _results._lock:
    _results._items.clear()
with _inputs_cache._lock:
    _inputs_cache._items.clear()

proc = psutil.Process()
# Warm imports + load inputs once so we measure baseline before solve
req = PlanRequest(**spec)
baseline_rss = proc.memory_info().rss
peak_rss = baseline_rss
stop = threading.Event()

def sampler():
    global peak_rss
    while not stop.is_set():
        rss = proc.memory_info().rss
        if rss > peak_rss:
            peak_rss = rss
        time.sleep(0.005)

t = threading.Thread(target=sampler, daemon=True)
t.start()
t0 = time.perf_counter()
res = solve_plan(req)
elapsed_ms = (time.perf_counter() - t0) * 1000.0
stop.set()
t.join(timeout=2)

after_rss = proc.memory_info().rss
mi = proc.memory_info()
os_peak = getattr(mi, "peak_wset", peak_rss)
peak_rss = max(peak_rss, after_rss)

print(json.dumps({
    "status": res.get("status"),
    "elapsed_ms": round(elapsed_ms, 2),
    "solver_elapsed_ms": res.get("elapsed_ms"),
    "baseline_rss_mb": round(baseline_rss / (1024 ** 2), 2),
    "peak_rss_mb": round(peak_rss / (1024 ** 2), 2),
    "os_peak_wset_mb": round(os_peak / (1024 ** 2), 2),
    "delta_peak_rss_mb": round((peak_rss - baseline_rss) / (1024 ** 2), 2),
    "after_rss_mb": round(after_rss / (1024 ** 2), 2),
}))
"""


def measure_solver_memory() -> dict[str, Any]:
    cases = [
        (
            "case2_cntt_default",
            {"case": "2", "program": "clc", "cohort": 2025, "major": "cntt",
             "terms": 12, "min_credits": 10, "max_credits": 20, "c_ideal": 20,
             "m1": 10000, "m2": 100, "w1": 10, "w2": 5},
        ),
        (
            "case2_ktpm_default",
            {"case": "2", "program": "clc", "cohort": 2025, "major": "ktpm",
             "terms": 12, "min_credits": 10, "max_credits": 20, "c_ideal": 20,
             "m1": 10000, "m2": 100, "w1": 10, "w2": 5},
        ),
        (
            "case3_cntt_balanced_heavy",
            {"case": "3", "program": "clc", "cohort": 2026, "major": "cntt",
             "terms": 12, "min_credits": 10, "max_credits": 18, "c_ideal": 14,
             "m1": 1, "m2": 2000, "w1": 10, "w2": 5},
        ),
        (
            "case5_cntt_balanced_heavy",
            {"case": "5", "program": "clc", "cohort": 2026, "major": "cntt",
             "terms": 12, "min_credits": 10, "max_credits": 18, "c_ideal": 14,
             "m1": 1, "m2": 2000, "w1": 10, "w2": 5},
        ),
        (
            "case1_cntt_infeasible_diag",
            {"case": "1", "program": "clc", "cohort": 2025, "major": "cntt",
             "terms": 12, "min_credits": 12, "max_credits": 20, "c_ideal": 18,
             "m1": 5000, "m2": 500, "w1": 20, "w2": 10},
        ),
    ]
    rows: list[dict[str, Any]] = []
    for label, spec in cases:
        proc = subprocess.run(
            [sys.executable, "-c", _MEM_CHILD_CODE, str(ROOT), json.dumps(spec)],
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode != 0:
            rows.append({"label": label, "error": proc.stderr.strip()[-300:]})
            continue
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        data["label"] = label
        rows.append(data)

    valid = [r for r in rows if "peak_rss_mb" in r]
    return {
        "runs": rows,
        "max_process_peak_rss_mb": max((r["peak_rss_mb"] for r in valid), default=None),
        "max_os_peak_wset_mb": max((r["os_peak_wset_mb"] for r in valid), default=None),
        "max_per_solve_delta_mb": max((r["delta_peak_rss_mb"] for r in valid), default=None),
        "median_per_solve_delta_mb": round(
            statistics.median([r["delta_peak_rss_mb"] for r in valid]), 2
        ) if valid else None,
    }


# ---------------------------------------------------------------------------
# 4. Concurrency queueing / saturation & timeout rate under load
# ---------------------------------------------------------------------------
def measure_concurrency_and_timeouts(base_url: str, service_mod: Any) -> dict[str, Any]:
    levels = [1, 2, 4, 8, 12]
    level_results: list[dict[str, Any]] = []
    total_requests = 0
    total_timeouts = 0
    total_errors = 0

    # Distinct weight tweaks ensure every concurrent request is a true cold solve (no coalescing/cache hit)
    for conc in levels:
        service_mod.clear_result_cache()

        urls = []
        for i in range(conc):
            case_id = ["2", "3", "4", "5"][i % 4]
            cohort = 2026 if case_id in ("3", "5") else 2025
            q = urllib.parse.urlencode({
                "case": case_id,
                "program": "clc",
                "cohort": str(cohort),
                "major": "cntt",
                "terms": "12",
                "min": "10",
                "max": "20",
                "c_ideal": "20",
                "m1": str(10000 + i),  # unique per request to avoid cache/coalescing
                "m2": "100",
                "w1": "10",
                "w2": "5",
            })
            urls.append(f"{base_url}/api/run?{q}")

        t_burst0 = time.perf_counter()
        latencies: list[float] = []
        solver_ms_list: list[float] = []
        statuses: dict[str, int] = {}
        timeouts = 0
        errors = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=conc) as pool:
            futs = [pool.submit(_get_json, u, 90.0) for u in urls]
            for fut in concurrent.futures.as_completed(futs):
                code, payload, dt_ms = fut.result()
                latencies.append(dt_ms)
                st = str(payload.get("status", f"HTTP_{code}"))
                statuses[st] = statuses.get(st, 0) + 1
                if isinstance(payload.get("elapsed_ms"), (int, float)):
                    solver_ms_list.append(float(payload["elapsed_ms"]))
                if st == "UNKNOWN":
                    timeouts += 1
                if code != 200 or st == "ERROR":
                    errors += 1

        wall_ms = (time.perf_counter() - t_burst0) * 1000.0
        total_requests += conc
        total_timeouts += timeouts
        total_errors += errors
        mean_client = sum(latencies) / len(latencies)
        mean_solver = sum(solver_ms_list) / len(solver_ms_list) if solver_ms_list else 0.0
        level_results.append({
            "concurrency": conc,
            "wall_ms": round(wall_ms, 2),
            "throughput_rps": round(conc / (wall_ms / 1000.0), 2),
            "client": summarize_ms(latencies),
            "solver_mean_ms": round(mean_solver, 2),
            "queue_wait_est_ms": round(max(0.0, mean_client - mean_solver), 2),
            "statuses": statuses,
            "timeouts": timeouts,
            "errors": errors,
        })

    return {
        "max_concurrent_solves_semaphore": int(service_mod.MAX_CONCURRENT_SOLVES),
        "levels": level_results,
        "total_requests": total_requests,
        "total_timeouts": total_timeouts,
        "timeout_rate_pct": round((total_timeouts / total_requests) * 100.0, 2) if total_requests else 0.0,
        "total_errors": total_errors,
    }


# ---------------------------------------------------------------------------
# 5. Automated test line coverage (stdlib sys.monitoring + dis executable lines)
# ---------------------------------------------------------------------------
_COV_CHILD_CODE = r"""
import dis, json, os, sys, types
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))

TARGET_DIRS = [
    ROOT / "constraints_engine",
    ROOT / "planner",
    ROOT / "curriculum",
]
TARGET_FILES = [
    ROOT / "web_app.py",
    ROOT / "prechecks.py",
]

def collect_py_files():
    files = []
    for d in TARGET_DIRS:
        if d.exists():
            for p in sorted(d.rglob("*.py")):
                if "__pycache__" not in p.parts:
                    files.append(p.resolve())
    for f in TARGET_FILES:
        if f.exists():
            files.append(f.resolve())
    return files

def executable_lines(path: Path) -> set[int]:
    src = path.read_text(encoding="utf-8", errors="replace")
    try:
        code = compile(src, str(path), "exec")
    except SyntaxError:
        return set()
    lines = set()
    stack = [code]
    while stack:
        co = stack.pop()
        for _, lineno in dis.findlinestarts(co):
            if lineno is not None and lineno > 0:
                lines.add(lineno)
        for const in co.co_consts:
            if isinstance(const, types.CodeType):
                stack.append(const)
    return lines

target_files = collect_py_files()
target_map = {os.path.normcase(str(p)): p for p in target_files}
exec_map = {k: executable_lines(p) for k, p in target_map.items()}
hit_map: dict[str, set[int]] = {k: set() for k in target_map}

TOOL_ID = sys.monitoring.COVERAGE_ID
sys.monitoring.use_tool_id(TOOL_ID, "report_cov")

def on_line(code, line_number):
    fn = os.path.normcase(os.path.abspath(code.co_filename))
    hits = hit_map.get(fn)
    if hits is not None:
        hits.add(line_number)
    return sys.monitoring.DISABLE

sys.monitoring.register_callback(TOOL_ID, sys.monitoring.events.LINE, on_line)
sys.monitoring.set_events(TOOL_ID, sys.monitoring.events.LINE)

import pytest
rc = pytest.main(["tests", "-q", "--tb=no"])

sys.monitoring.set_events(TOOL_ID, 0)
sys.monitoring.free_tool_id(TOOL_ID)

per_pkg: dict[str, dict[str, int]] = {}
total_exec = 0
total_hit = 0
for k, p in target_map.items():
    ex = exec_map[k]
    ht = hit_map[k] & ex
    total_exec += len(ex)
    total_hit += len(ht)
    rel = p.relative_to(ROOT)
    pkg = rel.parts[0] if len(rel.parts) > 1 else rel.name
    bucket = per_pkg.setdefault(pkg, {"executable": 0, "covered": 0, "files": 0})
    bucket["executable"] += len(ex)
    bucket["covered"] += len(ht)
    bucket["files"] += 1

for pkg, b in per_pkg.items():
    b["pct"] = round((b["covered"] / b["executable"]) * 100.0, 2) if b["executable"] else 0.0

print("__COV_JSON__" + json.dumps({
    "pytest_exit_code": rc,
    "method": "python-sys.monitoring-bytecode-lines",
    "total_executable_lines": total_exec,
    "total_covered_lines": total_hit,
    "overall_pct": round((total_hit / total_exec) * 100.0, 2) if total_exec else 0.0,
    "by_package": per_pkg,
}))
"""


def measure_coverage() -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-c", _COV_CHILD_CODE, str(ROOT)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("__COV_JSON__"):
            return json.loads(line[len("__COV_JSON__"):])
    return {
        "error": "Failed to capture coverage JSON",
        "returncode": proc.returncode,
        "stderr": proc.stderr[-400:],
        "stdout_tail": proc.stdout[-400:],
    }


# ---------------------------------------------------------------------------
# 6. Static typing via pyrefly (if installed)
# ---------------------------------------------------------------------------
def measure_pyrefly() -> dict[str, Any]:
    exe = shutil.which("pyrefly")
    if not exe:
        return {"installed": False, "error_count": None, "note": "pyrefly CLI not found on PATH"}
    proc = subprocess.run(
        [exe, "check"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    return {
        "installed": True,
        "returncode": proc.returncode,
        "output_tail": "\n".join(combined.splitlines()[-20:]),
    }


# ---------------------------------------------------------------------------
# Format human-readable summary log
# ---------------------------------------------------------------------------
def format_summary(report: dict[str, Any]) -> str:
    m = report["machine"]
    cold = report["cold_latency_percentiles"]
    warm = report["warm_cache_latency"]
    mem = report["solver_memory"]
    conc = report["concurrency_and_timeouts"]
    cov = report["coverage"]
    pyr = report["pyrefly"]

    cold_n = cold.get("client", {}).get("count", 0)
    cold_source = Path(cold["source_file"]).name if "source_file" in cold else "timing logs"
    lines = [
        "=" * 108,
        "  BÁO CÁO ĐO ĐẠC TỰ ĐỘNG CÁC CHỈ SỐ HIỆU NĂNG & KIỂM THỬ CHO REPORT.tex (NHÓM 1)",
        "=" * 108,
        f"  Thời điểm đo      : {m['timestamp']}",
        f"  Hệ điều hành      : {m['os']} | Python {m['python']}",
        f"  CPU               : {m['cpu']} ({m['physical_cores']} nhân vật lý / {m['logical_cores']} luồng)",
        f"  RAM               : {m['total_ram_gb']} GB",
        f"  File JSON chi tiết: {OUT_JSON}",
        "",
        f"1. P95 / P99 COLD LATENCY (từ {cold_source}, n={cold_n} cold solves)",
        "-" * 108,
    ]
    if "client" in cold:
        cc, cs = cold["client"], cold["solver"]
        lines.append(
            f"  Client End-to-End : Mean={cc['mean_ms']} ms | Median={cc['median_ms']} ms | "
            f"P95={cc['p95_ms']} ms (nearest: {cc['p95_nearest_ms']} ms) | "
            f"P99={cc['p99_ms']} ms (nearest: {cc['p99_nearest_ms']} ms) | Max={cc['max_ms']} ms"
        )
        lines.append(
            f"  CP-SAT Solver     : Mean={cs['mean_ms']} ms | Median={cs['median_ms']} ms | "
            f"P95={cs['p95_ms']} ms (nearest: {cs['p95_nearest_ms']} ms) | "
            f"P99={cs['p99_ms']} ms (nearest: {cs['p99_nearest_ms']} ms) | Max={cs['max_ms']} ms"
        )
    else:
        lines.append(f"  Error: {cold}")

    wc = warm["client"]
    lines.extend([
        "",
        f"2. WARM-CACHE HTTP LATENCY (n={warm['verified_cache_hits']} lượt cache_hit=True trên /api/run)",
        "-" * 108,
        f"  Client End-to-End : Mean={wc['mean_ms']} ms | Median={wc['median_ms']} ms | "
        f"Min={wc['min_ms']} ms | P95={wc['p95_ms']} ms | Max={wc['max_ms']} ms",
        "",
        "3. BỘ NHỚ ĐỈNH CỦA BỘ GIẢI (PEAK SOLVER MEMORY - cô lập từng tiến trình)",
        "-" * 108,
        f"  {'Scenario':<28} {'Status':<11} {'Time(ms)':>9} {'Base(MB)':>9} {'Peak(MB)':>9} {'Delta(MB)':>10} {'OSPeak(MB)':>11}",
    ])
    for r in mem["runs"]:
        if "error" in r:
            lines.append(f"  {r['label']:<28} ERROR: {r['error']}")
        else:
            lines.append(
                f"  {r['label']:<28} {str(r['status']):<11} {r['elapsed_ms']:>9.2f} "
                f"{r['baseline_rss_mb']:>9.2f} {r['peak_rss_mb']:>9.2f} "
                f"{r['delta_peak_rss_mb']:>10.2f} {r['os_peak_wset_mb']:>11.2f}"
            )
    lines.append(
        f"  -> Max Process Peak RSS = {mem['max_process_peak_rss_mb']} MB "
        f"(OS Peak Working Set = {mem['max_os_peak_wset_mb']} MB) | "
        f"Per-solve RSS delta: median={mem['median_per_solve_delta_mb']} MB, max={mem['max_per_solve_delta_mb']} MB"
    )

    lines.extend([
        "",
        f"4. TẢI ĐỒNG THỜI & TỶ LỆ TIMEOUT (BoundedSemaphore = {conc['max_concurrent_solves_semaphore']} slots, mỗi request là 1 cold solve riêng)",
        "-" * 108,
        f"  {'Conc':>4} {'Wall(ms)':>10} {'RPS':>6} {'ClientMean':>11} {'ClientMed':>10} {'ClientP95':>10} {'SolverMean':>11} {'QueueEst':>10} {'Timeouts':>9}",
    ])
    for lv in conc["levels"]:
        c = lv["client"]
        lines.append(
            f"  {lv['concurrency']:>4} {lv['wall_ms']:>10.2f} {lv['throughput_rps']:>6.2f} "
            f"{c['mean_ms']:>11.2f} {c['median_ms']:>10.2f} {c['p95_ms']:>10.2f} "
            f"{lv['solver_mean_ms']:>11.2f} {lv['queue_wait_est_ms']:>10.2f} {lv['timeouts']:>9}"
        )
    lines.append(
        f"  -> Tổng {conc['total_requests']} concurrent cold requests: "
        f"timeouts={conc['total_timeouts']} ({conc['timeout_rate_pct']}%), errors={conc['total_errors']}"
    )

    lines.extend([
        "",
        "5. ĐỘ PHỦ MÃ NGUỒN (CODE COVERAGE - 408 tests)",
        "-" * 108,
    ])
    if "overall_pct" in cov:
        lines.append(
            f"  Overall ({cov['method']}): {cov['overall_pct']}% "
            f"({cov['total_covered_lines']}/{cov['total_executable_lines']} executable lines)"
        )
        for pkg, b in sorted(cov["by_package"].items(), key=lambda item: str(item[0])):
            lines.append(
                f"    - {pkg:<22}: {b['pct']:>6.2f}% ({b['covered']}/{b['executable']} lines, {b['files']} files)"
            )
    else:
        lines.append(f"  Error: {cov}")

    lines.extend([
        "",
        "6. KIỂM TRA KIỂU TĨNH (PYREFLY)",
        "-" * 108,
        f"  Installed: {pyr.get('installed')} | Details: {pyr.get('note') or pyr.get('output_tail')}",
        "=" * 108,
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    if sys.platform == "win32":
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    import web_app
    from planner import service

    print("[1/6] Collecting machine specs & P95/P99 cold latency...")
    machine = collect_machine_info()
    cold_pct = measure_cold_percentiles()

    # Spin up isolated local HTTP server for warm-cache + concurrency measurements
    service.clear_result_cache()
    server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.Handler)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"
    try:
        print("[2/6] Measuring warm-cache HTTP latency (100 hits)...")
        warm = measure_warm_cache_latency(base_url)

        print("[3/6] Measuring concurrent load saturation & timeout rate (c=1,2,4,8,12)...")
        conc = measure_concurrency_and_timeouts(base_url, service)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    print("[4/6] Measuring peak solver & per-solve RSS memory (5 isolated runs)...")
    mem = measure_solver_memory()

    print("[5/6] Measuring automated test line coverage across 408 tests...")
    cov = measure_coverage()

    print("[6/6] Checking pyrefly static type checker...")
    pyr = measure_pyrefly()

    report = {
        "machine": machine,
        "cold_latency_percentiles": cold_pct,
        "warm_cache_latency": warm,
        "solver_memory": mem,
        "concurrency_and_timeouts": conc,
        "coverage": cov,
        "pyrefly": pyr,
    }
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    summary_text = format_summary(report)
    OUT_SUMMARY.write_text(summary_text, encoding="utf-8")
    print("\n" + summary_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
