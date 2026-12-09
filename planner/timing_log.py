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
_STAT_KEYS = ("avg_ms", "min_ms", "max_ms", "median_ms", "avg_s", "min_s", "max_s")


def _paths(log_dir: Path | None) -> tuple[Path, Path, Path]:
    """(directory, raw JSONL file, summary report). LOG_DIR is read per call so tests can patch it."""
    directory = Path(log_dir) if log_dir is not None else Path(LOG_DIR)
    return directory, directory / RAW_FILENAME, directory / SUMMARY_FILENAME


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
        return {"count": 0, "unit": "ms", **dict.fromkeys(_STAT_KEYS)}
    floats = [float(v) for v in values]
    avg, low, high = sum(floats) / len(floats), min(floats), max(floats)
    return {
        "count": len(floats),
        "unit": "ms",
        "avg_ms": round(avg, 2),
        "min_ms": round(low, 2),
        "max_ms": round(high, 2),
        "median_ms": round(statistics.median(floats), 2),
        "avg_s": round(avg / 1000.0, 4),
        "min_s": round(low / 1000.0, 4),
        "max_s": round(high / 1000.0, 4),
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
    params = raw.get("params")
    return {
        "timestamp": str(raw.get("timestamp") or datetime.now().astimezone().isoformat(timespec="seconds")),
        "unit": "ms",
        "source": str(raw.get("source") or "frontend"),
        "trigger": str(raw.get("trigger") or "param:change"),
        "case": str(raw.get("case") or ""),
        "major": str(raw.get("major") or ""),
        "cohort": raw.get("cohort"),
        "params": dict(params) if isinstance(params, dict) else {},
        "status": str(raw.get("status") or "UNKNOWN"),
        "client_elapsed_ms": round(float(client_raw), 2),
        "solver_elapsed_ms": round(float(solver_raw), 2) if solver_raw is not None else None,
        "client_cache_hit": client_cache_hit,
        "server_cache_hit": server_cache_hit,
        "cache_hit": bool(raw.get("cache_hit", False) or client_cache_hit or server_cache_hit),
        "query": str(raw.get("query") or ""),
        "error": str(raw["error"]) if raw.get("error") else None,
    }


# --- statistics ---------------------------------------------------------------------------------

def _is_cold(entry: dict[str, Any]) -> bool:
    return not entry.get("cache_hit") and entry.get("status") != "ERROR"


def _client_stats(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return compute_stats([float(e["client_elapsed_ms"]) for e in entries])


def _solver_stats(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return compute_stats([float(e["solver_elapsed_ms"]) for e in entries if e.get("solver_elapsed_ms") is not None])


def _stats_pair(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {"client": _client_stats(entries), "solver": _solver_stats(entries)}


def _natural_key(key: str) -> tuple[int, int | str]:
    return (0, int(key)) if key.isdigit() else (1, key)


def _cold_stats_by(entries: list[dict[str, Any]], field: str, sort_key=None, *, with_all: bool = False) -> dict[str, Any]:
    """Per-value stats of one entry field: cold client/solver timings (plus all client timings)."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        groups.setdefault(str(entry.get(field) or "(none)"), []).append(entry)

    result: dict[str, Any] = {}
    for key in sorted(groups, key=sort_key):
        cold = [e for e in groups[key] if _is_cold(e)]
        result[key] = {"cold_client": _client_stats(cold), "cold_solver": _solver_stats(cold)}
        if with_all:
            result[key]["all_client"] = _client_stats(groups[key])
    return result


def build_summary(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall and grouped statistics from normalized timing entries."""
    cold_entries = [e for e in entries if _is_cold(e)]
    return {
        "unit": "ms",
        "secondary_unit": "s",
        "total_entries": len(entries),
        "cold_entries": len(cold_entries),
        "cache_hit_entries": sum(1 for e in entries if e.get("cache_hit")),
        "error_entries": sum(1 for e in entries if e.get("status") == "ERROR"),
        "cold_solves": _stats_pair(cold_entries),
        "all_runs": _stats_pair(entries),
        "by_case": _cold_stats_by(entries, "case", _natural_key, with_all=True),
        "by_major": _cold_stats_by(entries, "major"),
        "by_trigger": _cold_stats_by(entries, "trigger"),
    }


# --- human-readable report ----------------------------------------------------------------------

def _fmt_num(val: float | None, decimals: int = 2) -> str:
    return "-" if val is None else f"{val:.{decimals}f}"


def _fmt_params(params: dict[str, Any]) -> str:
    if not params:
        return "-"
    get = lambda key: params.get(key, "-")  # noqa: E731
    return f"T={get('terms')} [{get('min')}-{get('max')}] id={get('c_ideal')} M={get('m1')}/{get('m2')}"


def _section(title: str, header: str, rows: list[str], width: int = 116) -> list[str]:
    return ["", title, "-" * width, header, "-" * width, *rows]


def _overall_section(title: str, rows: list[tuple[str, dict[str, Any]]]) -> list[str]:
    header = (
        f"  {'Metric':<28} {'Count':>7} {'Avg (ms)':>12} {'Min (ms)':>12} {'Max (ms)':>12} "
        f"{'Median (ms)':>13} {'Avg (s)':>10} {'Min (s)':>10} {'Max (s)':>10}"
    )
    return _section(title, header, [
        f"  {label:<28} {st['count']:>7} {_fmt_num(st['avg_ms']):>12} {_fmt_num(st['min_ms']):>12} "
        f"{_fmt_num(st['max_ms']):>12} {_fmt_num(st['median_ms']):>13} "
        f"{_fmt_num(st['avg_s'], 4):>10} {_fmt_num(st['min_s'], 4):>10} {_fmt_num(st['max_s'], 4):>10}"
        for label, st in rows
    ])


def _grouped_section(title: str, column: str, width: int, groups: dict[str, Any], *, client_avg_seconds: bool = False) -> list[str]:
    """One row per group of cold client/solver stats; the by-case table adds a client average in seconds."""
    header = f"  {column:<{width}} {'Count':>6} {'Client Avg(ms)':>15} {'Client Min(ms)':>15} {'Client Max(ms)':>15} "
    if client_avg_seconds:
        header += f"{'Client Avg(s)':>14} "
    header += f"{'Solver Avg(ms)':>15} {'Solver Min(ms)':>15} {'Solver Max(ms)':>15}"

    rows = []
    for name, grp in groups.items():
        cc, cs = grp["cold_client"], grp["cold_solver"]
        row = (
            f"  {name:<{width}} {cc['count']:>6} {_fmt_num(cc['avg_ms']):>15} {_fmt_num(cc['min_ms']):>15} "
            f"{_fmt_num(cc['max_ms']):>15} "
        )
        if client_avg_seconds:
            row += f"{_fmt_num(cc['avg_s'], 4):>14} "
        rows.append(row + f"{_fmt_num(cs['avg_ms']):>15} {_fmt_num(cs['min_ms']):>15} {_fmt_num(cs['max_ms']):>15}")
    return _section(title, header, rows)


def format_summary_text(
    entries: list[dict[str, Any]],
    summary: dict[str, Any],
    *,
    log_dir: Path,
) -> str:
    """Format a human-readable report with Avg/Min/Max and explicit units (ms and s)."""
    lines: list[str] = [
        "=" * 116,
        "  BÁO CÁO ĐO THỜI GIAN THAY ĐỔI PARAMETER -> SOLVER TRẢ KẾT QUẢ",
        "=" * 116,
        f"  Cập nhật lúc      : {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"  Thư mục log       : {log_dir}",
        f"  File log chi tiết : {_paths(log_dir)[1]}",
        "  Đơn vị đo chính   : milliseconds (ms) | Quy đổi phụ: seconds (s), với 1 s = 1000 ms",
        "  Giải thích chỉ số :",
        "    - Client End-to-End (ms): Thời gian từ lúc chỉnh parameter ở frontend (performance.now()) tới khi nhận xong kết quả từ /api/run.",
        "    - CP-SAT Solver (ms)    : Thời gian xử lý thuần của bộ giải CP-SAT ở backend (elapsed_ms).",
    ]
    cold, all_runs = summary["cold_solves"], summary["all_runs"]
    lines += _overall_section("1. TỔNG HỢP CHUNG (COLD SOLVES - KHÔNG CACHE)", [
        ("Client End-to-End", cold["client"]), ("CP-SAT Solver", cold["solver"]),
    ])
    lines += _overall_section("2. TỔNG HỢP TOÀN BỘ LƯỢT ĐO (BAO GỒM CACHE HIT)", [
        ("Client End-to-End (All)", all_runs["client"]), ("CP-SAT Solver (All)", all_runs["solver"]),
    ])
    lines += _grouped_section(
        "3. THỐNG KÊ THEO TỪNG TEST CASE (COLD SOLVES)", "Case", 10, summary["by_case"], client_avg_seconds=True,
    )
    lines += _grouped_section("4. THỐNG KÊ THEO CHUYÊN NGÀNH / MAJOR (COLD SOLVES)", "Major", 12, summary["by_major"])
    lines += _grouped_section(
        "5. THỐNG KÊ THEO LOẠI THAY ĐỔI PARAMETER / TRIGGER (COLD SOLVES)", "Trigger", 22, summary["by_trigger"],
    )
    lines += _section(
        "6. CHI TIẾT TỪNG LƯỢT ĐO",
        f"  {'#':>3} {'Timestamp':<25} {'Source':<15} {'Case':<5} {'Major':<7} {'Trigger':<18} {'Params':<32} "
        f"{'Status':<10} {'Cache':<6} {'Client(ms)':>11} {'Solver(ms)':>11}",
        [
            f"  {idx:>3} {str(e.get('timestamp', '')):<25} {str(e.get('source', '')):<15} "
            f"{str(e.get('case', '')):<5} {str(e.get('major', '')):<7} {str(e.get('trigger', '')):<18} "
            f"{_fmt_params(e.get('params') or {}):<32} {str(e.get('status', '')):<10} "
            f"{'HIT' if e.get('cache_hit') else 'COLD':<6} "
            f"{_fmt_num(e.get('client_elapsed_ms')):>11} {_fmt_num(e.get('solver_elapsed_ms')):>11}"
            for idx, e in enumerate(entries, start=1)
        ],
        width=136,
    )
    lines.append("=" * 136)
    return "\n".join(lines) + "\n"


# --- log files ----------------------------------------------------------------------------------

def _read_entries_unlocked(raw_file: Path) -> list[dict[str, Any]]:
    if not raw_file.exists():
        return []
    entries: list[dict[str, Any]] = []
    with open(raw_file, "r", encoding="utf-8") as fh:
        for line in fh:
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                entries.append(parsed)
    return entries


def _write_summary_unlocked(entries: list[dict[str, Any]], summary: dict[str, Any], directory: Path) -> None:
    summary_path = _paths(directory)[2]
    staging = summary_path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    staging.write_text(format_summary_text(entries, summary, log_dir=directory), encoding="utf-8")
    os.replace(staging, summary_path)


def _report(directory: Path, summary: dict[str, Any], **extra: Any) -> dict[str, Any]:
    _, raw_file, summary_file = _paths(directory)
    return {
        "ok": True,
        "unit": "ms",
        "log_dir": str(directory),
        "raw_file": str(raw_file),
        "summary_file": str(summary_file),
        **extra,
        "summary": summary,
    }


def record_timing(entry: dict[str, Any], *, log_dir: Path | None = None) -> dict[str, Any]:
    """Append a single timing entry to JSONL and regenerate the summary report."""
    normalized = normalize_entry(entry)
    directory, raw_file, _ = _paths(log_dir)

    with _lock:
        directory.mkdir(parents=True, exist_ok=True)
        with open(raw_file, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(normalized, ensure_ascii=False) + "\n")
        entries = _read_entries_unlocked(raw_file)
        summary = build_summary(entries)
        _write_summary_unlocked(entries, summary, directory)

    return _report(directory, summary, entry=normalized)


def summarize_log(*, log_dir: Path | None = None) -> dict[str, Any]:
    """Read existing JSONL timing logs and return computed summary statistics."""
    directory, raw_file, summary_file = _paths(log_dir)

    with _lock:
        entries = _read_entries_unlocked(raw_file)
        summary = build_summary(entries)
        if entries and not summary_file.exists():
            directory.mkdir(parents=True, exist_ok=True)
            _write_summary_unlocked(entries, summary, directory)

    return _report(directory, summary)


def clear_logs(*, log_dir: Path | None = None) -> None:
    """Remove raw and summary timing log files if present."""
    _, raw_file, summary_file = _paths(log_dir)
    with _lock:
        for path in (raw_file, summary_file):
            path.unlink(missing_ok=True)
