"""Record frontend parameter-change solve timings and compute summary statistics."""
from __future__ import annotations

import json
import math
import os
import statistics
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
RAW_FILENAME = "param_timing.jsonl"
SUMMARY_FILENAME = "param_timing_summary.log"

_lock = threading.Lock()


def _resolve_dir(log_dir: Path | None = None) -> Path:
    return Path(log_dir) if log_dir is not None else Path(LOG_DIR)


def _raw_path(log_dir: Path | None = None) -> Path:
    return _resolve_dir(log_dir) / RAW_FILENAME


def _summary_path(log_dir: Path | None = None) -> Path:
    return _resolve_dir(log_dir) / SUMMARY_FILENAME


def _is_valid_nonneg_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and float(value) >= 0.0
    )


def compute_stats(values: list[float]) -> dict[str, Any]:
    """Compute count, avg, min, max, median in ms and s."""
    if not values:
        return {
            "count": 0,
            "unit": "ms",
            "avg_ms": None,
            "min_ms": None,
            "max_ms": None,
            "median_ms": None,
            "avg_s": None,
            "min_s": None,
            "max_s": None,
        }
    floats = [float(v) for v in values]
    avg_val = sum(floats) / len(floats)
    min_val = min(floats)
    max_val = max(floats)
    med_val = statistics.median(floats)
    return {
        "count": len(floats),
        "unit": "ms",
        "avg_ms": round(avg_val, 2),
        "min_ms": round(min_val, 2),
        "max_ms": round(max_val, 2),
        "median_ms": round(med_val, 2),
        "avg_s": round(avg_val / 1000.0, 4),
        "min_s": round(min_val / 1000.0, 4),
        "max_s": round(max_val / 1000.0, 4),
    }


def normalize_entry(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a raw timing payload."""
    if not isinstance(raw, dict):
        raise ValueError("Timing payload must be a JSON object.")

    client_raw = raw.get("client_elapsed_ms")
    if not _is_valid_nonneg_number(client_raw):
        raise ValueError("'client_elapsed_ms' must be a finite non-negative number.")

    solver_raw = raw.get("solver_elapsed_ms")
    if solver_raw is not None and not _is_valid_nonneg_number(solver_raw):
        raise ValueError("'solver_elapsed_ms' must be a finite non-negative number or null.")

    client_cache_hit = bool(raw.get("client_cache_hit", False))
    server_cache_hit = bool(raw.get("server_cache_hit", False))
    cache_hit = bool(raw.get("cache_hit", False) or client_cache_hit or server_cache_hit)

    timestamp = raw.get("timestamp")
    ts_str = str(timestamp) if timestamp else datetime.now().astimezone().isoformat(timespec="seconds")

    params = raw.get("params")
    norm_params = dict(params) if isinstance(params, dict) else {}

    error_val = raw.get("error")
    return {
        "timestamp": ts_str,
        "unit": "ms",
        "source": str(raw.get("source") or "frontend"),
        "trigger": str(raw.get("trigger") or "param:change"),
        "case": str(raw.get("case") or ""),
        "major": str(raw.get("major") or ""),
        "cohort": raw.get("cohort"),
        "params": norm_params,
        "status": str(raw.get("status") or "UNKNOWN"),
        "client_elapsed_ms": round(float(client_raw), 2),
        "solver_elapsed_ms": round(float(solver_raw), 2) if solver_raw is not None else None,
        "client_cache_hit": client_cache_hit,
        "server_cache_hit": server_cache_hit,
        "cache_hit": cache_hit,
        "query": str(raw.get("query") or ""),
        "error": str(error_val) if error_val else None,
    }


def _stats_pair(entries: list[dict[str, Any]]) -> dict[str, Any]:
    client_vals = [float(e["client_elapsed_ms"]) for e in entries]
    solver_vals = [float(e["solver_elapsed_ms"]) for e in entries if e.get("solver_elapsed_ms") is not None]
    return {
        "client": compute_stats(client_vals),
        "solver": compute_stats(solver_vals),
    }


def _natural_key(key: str) -> tuple[int, int | str]:
    if key.isdigit():
        return (0, int(key))
    return (1, key)


def build_summary(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall and grouped statistics from normalized timing entries."""
    cold_entries = [e for e in entries if not e.get("cache_hit") and e.get("status") != "ERROR"]

    by_case_groups: dict[str, list[dict[str, Any]]] = {}
    by_major_groups: dict[str, list[dict[str, Any]]] = {}
    by_trigger_groups: dict[str, list[dict[str, Any]]] = {}

    for e in entries:
        case_key = str(e.get("case") or "(none)")
        by_case_groups.setdefault(case_key, []).append(e)

        major_key = str(e.get("major") or "(none)")
        by_major_groups.setdefault(major_key, []).append(e)

        trig_key = str(e.get("trigger") or "(none)")
        by_trigger_groups.setdefault(trig_key, []).append(e)

    by_case: dict[str, Any] = {}
    for k in sorted(by_case_groups, key=_natural_key):
        grp = by_case_groups[k]
        cold_grp = [e for e in grp if not e.get("cache_hit") and e.get("status") != "ERROR"]
        by_case[k] = {
            "cold_client": compute_stats([float(e["client_elapsed_ms"]) for e in cold_grp]),
            "cold_solver": compute_stats([float(e["solver_elapsed_ms"]) for e in cold_grp if e.get("solver_elapsed_ms") is not None]),
            "all_client": compute_stats([float(e["client_elapsed_ms"]) for e in grp]),
        }

    by_major: dict[str, Any] = {}
    for k in sorted(by_major_groups):
        cold_grp = [e for e in by_major_groups[k] if not e.get("cache_hit") and e.get("status") != "ERROR"]
        by_major[k] = {
            "cold_client": compute_stats([float(e["client_elapsed_ms"]) for e in cold_grp]),
            "cold_solver": compute_stats([float(e["solver_elapsed_ms"]) for e in cold_grp if e.get("solver_elapsed_ms") is not None]),
        }

    by_trigger: dict[str, Any] = {}
    for k in sorted(by_trigger_groups):
        cold_grp = [e for e in by_trigger_groups[k] if not e.get("cache_hit") and e.get("status") != "ERROR"]
        by_trigger[k] = {
            "cold_client": compute_stats([float(e["client_elapsed_ms"]) for e in cold_grp]),
            "cold_solver": compute_stats([float(e["solver_elapsed_ms"]) for e in cold_grp if e.get("solver_elapsed_ms") is not None]),
        }

    return {
        "unit": "ms",
        "secondary_unit": "s",
        "total_entries": len(entries),
        "cold_entries": len(cold_entries),
        "cache_hit_entries": sum(1 for e in entries if e.get("cache_hit")),
        "error_entries": sum(1 for e in entries if e.get("status") == "ERROR"),
        "cold_solves": _stats_pair(cold_entries),
        "all_runs": _stats_pair(entries),
        "by_case": by_case,
        "by_major": by_major,
        "by_trigger": by_trigger,
    }


def _fmt_num(val: float | None, decimals: int = 2) -> str:
    if val is None:
        return "-"
    return f"{val:.{decimals}f}"


def _fmt_params(params: dict[str, Any]) -> str:
    if not params:
        return "-"
    terms = params.get("terms", "-")
    cmin = params.get("min", "-")
    cmax = params.get("max", "-")
    ideal = params.get("c_ideal", "-")
    m1 = params.get("m1", "-")
    m2 = params.get("m2", "-")
    return f"T={terms} [{cmin}-{cmax}] id={ideal} M={m1}/{m2}"


def format_summary_text(
    entries: list[dict[str, Any]],
    summary: dict[str, Any],
    *,
    log_dir: Path,
) -> str:
    """Format a human-readable report with Avg/Min/Max and explicit units (ms and s)."""
    now_str = datetime.now().astimezone().isoformat(timespec="seconds")
    raw_file = _raw_path(log_dir)
    lines: list[str] = [
        "=" * 116,
        "  BÁO CÁO ĐO THỜI GIAN THAY ĐỔI PARAMETER -> SOLVER TRẢ KẾT QUẢ",
        "=" * 116,
        f"  Cập nhật lúc      : {now_str}",
        f"  Thư mục log       : {log_dir}",
        f"  File log chi tiết : {raw_file}",
        "  Đơn vị đo chính   : milliseconds (ms) | Quy đổi phụ: seconds (s), với 1 s = 1000 ms",
        "  Giải thích chỉ số :",
        "    - Client End-to-End (ms): Thời gian từ lúc chỉnh parameter ở frontend (performance.now()) tới khi nhận xong kết quả từ /api/run.",
        "    - CP-SAT Solver (ms)    : Thời gian xử lý thuần của bộ giải CP-SAT ở backend (elapsed_ms).",
        "",
        "1. TỔNG HỢP CHUNG (COLD SOLVES - KHÔNG CACHE)",
        "-" * 116,
        f"  {'Metric':<28} {'Count':>7} {'Avg (ms)':>12} {'Min (ms)':>12} {'Max (ms)':>12} {'Median (ms)':>13} {'Avg (s)':>10} {'Min (s)':>10} {'Max (s)':>10}",
        "-" * 116,
    ]

    for label, st in (
        ("Client End-to-End", summary["cold_solves"]["client"]),
        ("CP-SAT Solver", summary["cold_solves"]["solver"]),
    ):
        lines.append(
            f"  {label:<28} {st['count']:>7} {_fmt_num(st['avg_ms']):>12} {_fmt_num(st['min_ms']):>12} "
            f"{_fmt_num(st['max_ms']):>12} {_fmt_num(st['median_ms']):>13} "
            f"{_fmt_num(st['avg_s'], 4):>10} {_fmt_num(st['min_s'], 4):>10} {_fmt_num(st['max_s'], 4):>10}"
        )

    lines.extend([
        "",
        "2. TỔNG HỢP TOÀN BỘ LƯỢT ĐO (BAO GỒM CACHE HIT)",
        "-" * 116,
        f"  {'Metric':<28} {'Count':>7} {'Avg (ms)':>12} {'Min (ms)':>12} {'Max (ms)':>12} {'Median (ms)':>13} {'Avg (s)':>10} {'Min (s)':>10} {'Max (s)':>10}",
        "-" * 116,
    ])
    for label, st in (
        ("Client End-to-End (All)", summary["all_runs"]["client"]),
        ("CP-SAT Solver (All)", summary["all_runs"]["solver"]),
    ):
        lines.append(
            f"  {label:<28} {st['count']:>7} {_fmt_num(st['avg_ms']):>12} {_fmt_num(st['min_ms']):>12} "
            f"{_fmt_num(st['max_ms']):>12} {_fmt_num(st['median_ms']):>13} "
            f"{_fmt_num(st['avg_s'], 4):>10} {_fmt_num(st['min_s'], 4):>10} {_fmt_num(st['max_s'], 4):>10}"
        )

    lines.extend([
        "",
        "3. THỐNG KÊ THEO TỪNG TEST CASE (COLD SOLVES)",
        "-" * 116,
        f"  {'Case':<10} {'Count':>6} {'Client Avg(ms)':>15} {'Client Min(ms)':>15} {'Client Max(ms)':>15} {'Client Avg(s)':>14} {'Solver Avg(ms)':>15} {'Solver Min(ms)':>15} {'Solver Max(ms)':>15}",
        "-" * 116,
    ])
    for case_id, grp in summary["by_case"].items():
        cc = grp["cold_client"]
        cs = grp["cold_solver"]
        lines.append(
            f"  {case_id:<10} {cc['count']:>6} {_fmt_num(cc['avg_ms']):>15} {_fmt_num(cc['min_ms']):>15} "
            f"{_fmt_num(cc['max_ms']):>15} {_fmt_num(cc['avg_s'], 4):>14} "
            f"{_fmt_num(cs['avg_ms']):>15} {_fmt_num(cs['min_ms']):>15} {_fmt_num(cs['max_ms']):>15}"
        )

    lines.extend([
        "",
        "4. THỐNG KÊ THEO CHUYÊN NGÀNH / MAJOR (COLD SOLVES)",
        "-" * 116,
        f"  {'Major':<12} {'Count':>6} {'Client Avg(ms)':>15} {'Client Min(ms)':>15} {'Client Max(ms)':>15} {'Solver Avg(ms)':>15} {'Solver Min(ms)':>15} {'Solver Max(ms)':>15}",
        "-" * 116,
    ])
    for major, grp in summary["by_major"].items():
        cc = grp["cold_client"]
        cs = grp["cold_solver"]
        lines.append(
            f"  {major:<12} {cc['count']:>6} {_fmt_num(cc['avg_ms']):>15} {_fmt_num(cc['min_ms']):>15} "
            f"{_fmt_num(cc['max_ms']):>15} {_fmt_num(cs['avg_ms']):>15} {_fmt_num(cs['min_ms']):>15} {_fmt_num(cs['max_ms']):>15}"
        )

    lines.extend([
        "",
        "5. THỐNG KÊ THEO LOẠI THAY ĐỔI PARAMETER / TRIGGER (COLD SOLVES)",
        "-" * 116,
        f"  {'Trigger':<22} {'Count':>6} {'Client Avg(ms)':>15} {'Client Min(ms)':>15} {'Client Max(ms)':>15} {'Solver Avg(ms)':>15} {'Solver Min(ms)':>15} {'Solver Max(ms)':>15}",
        "-" * 116,
    ])
    for trigger, grp in summary["by_trigger"].items():
        cc = grp["cold_client"]
        cs = grp["cold_solver"]
        lines.append(
            f"  {trigger:<22} {cc['count']:>6} {_fmt_num(cc['avg_ms']):>15} {_fmt_num(cc['min_ms']):>15} "
            f"{_fmt_num(cc['max_ms']):>15} {_fmt_num(cs['avg_ms']):>15} {_fmt_num(cs['min_ms']):>15} {_fmt_num(cs['max_ms']):>15}"
        )

    lines.extend([
        "",
        "6. CHI TIẾT TỪNG LƯỢT ĐO",
        "-" * 136,
        f"  {'#':>3} {'Timestamp':<25} {'Source':<15} {'Case':<5} {'Major':<7} {'Trigger':<18} {'Params':<32} {'Status':<10} {'Cache':<6} {'Client(ms)':>11} {'Solver(ms)':>11}",
        "-" * 136,
    ])
    for idx, e in enumerate(entries, start=1):
        cache_lbl = "HIT" if e.get("cache_hit") else "COLD"
        lines.append(
            f"  {idx:>3} {str(e.get('timestamp', '')):<25} {str(e.get('source', '')):<15} "
            f"{str(e.get('case', '')):<5} {str(e.get('major', '')):<7} {str(e.get('trigger', '')):<18} "
            f"{_fmt_params(e.get('params') or {}):<32} {str(e.get('status', '')):<10} {cache_lbl:<6} "
            f"{_fmt_num(e.get('client_elapsed_ms')):>11} {_fmt_num(e.get('solver_elapsed_ms')):>11}"
        )
    lines.append("=" * 136)
    return "\n".join(lines) + "\n"


def _read_entries_unlocked(raw_file: Path) -> list[dict[str, Any]]:
    if not raw_file.exists():
        return []
    entries: list[dict[str, Any]] = []
    with open(raw_file, "r", encoding="utf-8") as fh:
        for line in fh:
            text = line.strip()
            if not text:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                entries.append(parsed)
    return entries


def _write_summary_unlocked(entries: list[dict[str, Any]], target_dir: Path) -> dict[str, Any]:
    summary = build_summary(entries)
    summary_path = _summary_path(target_dir)
    text = format_summary_text(entries, summary, log_dir=target_dir)
    staging = summary_path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    staging.write_text(text, encoding="utf-8")
    os.replace(staging, summary_path)
    return summary


def record_timing(entry: dict[str, Any], *, log_dir: Path | None = None) -> dict[str, Any]:
    """Append a single timing entry to JSONL and regenerate the summary report."""
    normalized = normalize_entry(entry)
    target_dir = _resolve_dir(log_dir)
    raw_file = _raw_path(target_dir)
    summary_file = _summary_path(target_dir)

    with _lock:
        target_dir.mkdir(parents=True, exist_ok=True)
        with open(raw_file, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(normalized, ensure_ascii=False) + "\n")
        entries = _read_entries_unlocked(raw_file)
        summary = _write_summary_unlocked(entries, target_dir)

    return {
        "ok": True,
        "unit": "ms",
        "log_dir": str(target_dir),
        "raw_file": str(raw_file),
        "summary_file": str(summary_file),
        "entry": normalized,
        "summary": summary,
    }


def summarize_log(*, log_dir: Path | None = None) -> dict[str, Any]:
    """Read existing JSONL timing logs and return computed summary statistics."""
    target_dir = _resolve_dir(log_dir)
    raw_file = _raw_path(target_dir)
    summary_file = _summary_path(target_dir)

    with _lock:
        entries = _read_entries_unlocked(raw_file)
        summary = build_summary(entries)
        if entries and not summary_file.exists():
            target_dir.mkdir(parents=True, exist_ok=True)
            _write_summary_unlocked(entries, target_dir)

    return {
        "ok": True,
        "unit": "ms",
        "log_dir": str(target_dir),
        "raw_file": str(raw_file),
        "summary_file": str(summary_file),
        "summary": summary,
    }


def clear_logs(*, log_dir: Path | None = None) -> None:
    """Remove raw and summary timing log files if present."""
    target_dir = _resolve_dir(log_dir)
    with _lock:
        for path in (_raw_path(target_dir), _summary_path(target_dir)):
            if path.exists():
                path.unlink()
