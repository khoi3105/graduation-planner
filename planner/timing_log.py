"""Record frontend parameter-change solve timings and compute summary statistics."""
from __future__ import annotations

import json
import math
import os
import statistics
import threading
from bisect import insort
from collections import deque
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
RAW_FILENAME = "param_timing.jsonl"
SUMMARY_FILENAME = "param_timing_summary.log"
RAW_PREFIX = "param_timing_"
SUMMARY_PREFIX = "param_timing_summary_"
MAX_LOG_FILES = 5
MAX_LOG_ENTRIES = 10000
SUMMARY_DETAIL_LIMIT = 100
MAX_ENTRY_BYTES = 8192
MAX_FIELD_CHARS = 64
MAX_ERROR_CHARS = 300
MAX_QUERY_CHARS = 2000
MAX_PARAMS = 32
MAX_PARAM_CHARS = 512

_lock = threading.Lock()
_active_paths: dict[Path, tuple[Path, Path]] = {}
_states: dict[Path, Any] = {}
_STAT_KEYS = ("avg_ms", "min_ms", "max_ms", "median_ms", "avg_s", "min_s", "max_s")


def _summary_path(raw_file: Path) -> Path:
    if raw_file.name == RAW_FILENAME:
        return raw_file.with_name(SUMMARY_FILENAME)
    return raw_file.with_name(raw_file.name.replace(RAW_PREFIX, SUMMARY_PREFIX, 1).replace(".jsonl", ".log"))


def _new_log_paths(directory: Path) -> tuple[Path, Path]:
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    raw_file = directory / f"{RAW_PREFIX}{stamp}.jsonl"
    suffix = 1
    while raw_file.exists():
        raw_file = directory / f"{RAW_PREFIX}{stamp}_{suffix}.jsonl"
        suffix += 1
    return raw_file, _summary_path(raw_file)


def _paths(log_dir: Path | None, *, create: bool = False, fresh: bool = False) -> tuple[Path, Path, Path]:
    """Return the active log paths, or the latest existing pair.

    With ``create``, the latest file is resumed (so restarts keep their statistics) unless ``fresh``.
    """
    directory = (Path(log_dir) if log_dir is not None else Path(LOG_DIR)).resolve()
    active = _active_paths.get(directory)
    if active is not None:
        raw_file, summary_file = active
    elif create:
        existing = [] if fresh else sorted(directory.glob(f"{RAW_PREFIX}*.jsonl"))
        if existing:
            raw_file, summary_file = existing[-1], _summary_path(existing[-1])
        else:
            raw_file, summary_file = _new_log_paths(directory)
        _active_paths[directory] = (raw_file, summary_file)
    else:
        candidates = sorted(directory.glob(f"{RAW_PREFIX}*.jsonl")) if directory.exists() else []
        legacy = directory / RAW_FILENAME
        if candidates:
            raw_file = candidates[-1]
        else:
            raw_file = legacy
        summary_file = _summary_path(raw_file)

    return directory, raw_file, summary_file


def _rotate_logs(directory: Path) -> None:
    """Keep only the five newest timing logs and their paired summary reports."""
    raw_files = list(directory.glob(f"{RAW_PREFIX}*.jsonl"))
    legacy = directory / RAW_FILENAME
    if legacy.exists():
        raw_files.append(legacy)
    raw_files.sort(key=lambda path: (path.stat().st_mtime_ns, path.name))
    retained = raw_files[-MAX_LOG_FILES:]
    retained_summaries = {_summary_path(raw_file) for raw_file in retained}
    for raw_file in raw_files[:-MAX_LOG_FILES]:
        raw_file.unlink(missing_ok=True)
        _summary_path(raw_file).unlink(missing_ok=True)
    for summary_file in directory.glob(f"{SUMMARY_PREFIX}*.log"):
        if summary_file not in retained_summaries:
            summary_file.unlink(missing_ok=True)
    legacy_summary = directory / SUMMARY_FILENAME
    if legacy_summary.exists() and legacy_summary not in retained_summaries:
        legacy_summary.unlink(missing_ok=True)
    retained_files = set(retained)
    for raw_file in [path for path in _states if path.parent == directory and path not in retained_files]:
        _states.pop(raw_file, None)


def _is_valid_nonneg_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and float(value) >= 0.0
    )


def compute_stats(values: Sequence[float | int]) -> dict[str, Any]:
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


def _clip(value: Any, limit: int) -> Any:
    """Return ``value`` unchanged if its text form fits in ``limit`` characters, else the cut text."""
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return value if len(text) <= limit else text[:limit]


def normalize_entry(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a raw timing payload, bounding its stored size."""
    if not isinstance(raw, dict):
        raise ValueError("Timing payload must be a JSON object.")

    client_raw = raw.get("client_elapsed_ms")
    if client_raw is None or not _is_valid_nonneg_number(client_raw):
        raise ValueError("'client_elapsed_ms' must be a finite non-negative number.")

    solver_raw = raw.get("solver_elapsed_ms")
    if solver_raw is not None and not _is_valid_nonneg_number(solver_raw):
        raise ValueError("'solver_elapsed_ms' must be a finite non-negative number or null.")

    client_cache_hit = bool(raw.get("client_cache_hit", False))
    server_cache_hit = bool(raw.get("server_cache_hit", False))
    params = raw.get("params")
    entry = {
        "timestamp": str(raw.get("timestamp") or datetime.now().astimezone().isoformat(timespec="seconds"))[:MAX_FIELD_CHARS],
        "unit": "ms",
        "source": str(raw.get("source") or "frontend")[:MAX_FIELD_CHARS],
        "trigger": str(raw.get("trigger") or "param:change")[:MAX_FIELD_CHARS],
        "case": str(raw.get("case") or "")[:MAX_FIELD_CHARS],
        "major": str(raw.get("major") or "")[:MAX_FIELD_CHARS],
        "cohort": _clip(raw.get("cohort"), MAX_FIELD_CHARS),
        "params": {
            str(key)[:MAX_FIELD_CHARS]: _clip(value, MAX_PARAM_CHARS)
            for key, value in list(params.items())[:MAX_PARAMS]
        } if isinstance(params, dict) else {},
        "status": str(raw.get("status") or "UNKNOWN")[:MAX_FIELD_CHARS],
        "client_elapsed_ms": round(float(client_raw), 2),
        "solver_elapsed_ms": round(float(solver_raw), 2) if solver_raw is not None else None,
        "client_cache_hit": client_cache_hit,
        "server_cache_hit": server_cache_hit,
        "cache_hit": bool(raw.get("cache_hit", False) or client_cache_hit or server_cache_hit),
        "query": str(raw.get("query") or "")[:MAX_QUERY_CHARS],
        "error": str(raw["error"])[:MAX_ERROR_CHARS] if raw.get("error") else None,
    }
    # Hard ceiling per line: drop the two bulky fields if the clipped entry is still too large.
    if len(json.dumps(entry, ensure_ascii=False).encode("utf-8")) > MAX_ENTRY_BYTES:
        entry.update(params={}, query="")
    return entry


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


class _StatsAccumulator:
    def __init__(self) -> None:
        self.values: list[float] = []
        self.total = 0.0

    def add(self, value: float) -> None:
        value = float(value)
        insort(self.values, value)
        self.total += value

    def snapshot(self) -> dict[str, Any]:
        count = len(self.values)
        if not count:
            return compute_stats([])
        low, high = self.values[0], self.values[-1]
        median = (
            self.values[count // 2]
            if count % 2
            else (self.values[count // 2 - 1] + self.values[count // 2]) / 2.0
        )
        average = self.total / count
        return {
            "count": count,
            "unit": "ms",
            "avg_ms": round(average, 2),
            "min_ms": round(low, 2),
            "max_ms": round(high, 2),
            "median_ms": round(median, 2),
            "avg_s": round(average / 1000.0, 4),
            "min_s": round(low / 1000.0, 4),
            "max_s": round(high / 1000.0, 4),
        }


def _new_group(*, with_all: bool = False) -> dict[str, _StatsAccumulator]:
    group = {"cold_client": _StatsAccumulator(), "cold_solver": _StatsAccumulator()}
    if with_all:
        group["all_client"] = _StatsAccumulator()
    return group


class _IncrementalSummary:
    def __init__(self) -> None:
        self.total_entries = 0
        self.cold_entries = 0
        self.cache_hit_entries = 0
        self.error_entries = 0
        self.all_client = _StatsAccumulator()
        self.all_solver = _StatsAccumulator()
        self.cold_client = _StatsAccumulator()
        self.cold_solver = _StatsAccumulator()
        self.by_case: dict[str, dict[str, _StatsAccumulator]] = {}
        self.by_major: dict[str, dict[str, _StatsAccumulator]] = {}
        self.by_trigger: dict[str, dict[str, _StatsAccumulator]] = {}
        self.recent_entries: deque[dict[str, Any]] = deque(maxlen=SUMMARY_DETAIL_LIMIT)
        self.dirty = False

    def add(self, entry: dict[str, Any]) -> None:
        client_ms = float(entry["client_elapsed_ms"])
        solver_ms = entry.get("solver_elapsed_ms")
        cold = _is_cold(entry)
        case = str(entry.get("case") or "(none)")
        self.total_entries += 1
        self.cache_hit_entries += int(bool(entry.get("cache_hit")))
        self.error_entries += int(entry.get("status") == "ERROR")
        self.all_client.add(client_ms)
        if solver_ms is not None:
            self.all_solver.add(float(solver_ms))
        case_group = self.by_case.get(case)
        if case_group is None:
            case_group = self.by_case[case] = _new_group(with_all=True)
        case_group["all_client"].add(client_ms)

        if cold:
            self.cold_entries += 1
            self.cold_client.add(client_ms)
            if solver_ms is not None:
                self.cold_solver.add(float(solver_ms))
            self.by_case[case]["cold_client"].add(client_ms)
            if solver_ms is not None:
                self.by_case[case]["cold_solver"].add(float(solver_ms))
            for groups, field in ((self.by_major, "major"), (self.by_trigger, "trigger")):
                group_key = str(entry.get(field) or "(none)")
                group = groups.setdefault(group_key, _new_group())
                group["cold_client"].add(client_ms)
                if solver_ms is not None:
                    group["cold_solver"].add(float(solver_ms))

        self.recent_entries.append(entry)
        self.dirty = True

    @staticmethod
    def _group_snapshot(
        groups: dict[str, dict[str, _StatsAccumulator]], *, with_all: bool = False, sort_key=None,
    ) -> dict[str, Any]:
        result = {}
        for key in sorted(groups, key=sort_key):
            group = groups[key]
            result[key] = {
                "cold_client": group["cold_client"].snapshot(),
                "cold_solver": group["cold_solver"].snapshot(),
            }
            if with_all:
                result[key]["all_client"] = group["all_client"].snapshot()
        return result

    def snapshot(self) -> dict[str, Any]:
        return {
            "unit": "ms",
            "secondary_unit": "s",
            "total_entries": self.total_entries,
            "cold_entries": self.cold_entries,
            "cache_hit_entries": self.cache_hit_entries,
            "error_entries": self.error_entries,
            "cold_solves": {
                "client": self.cold_client.snapshot(),
                "solver": self.cold_solver.snapshot(),
            },
            "all_runs": {
                "client": self.all_client.snapshot(),
                "solver": self.all_solver.snapshot(),
            },
            "by_case": self._group_snapshot(self.by_case, with_all=True, sort_key=_natural_key),
            "by_major": self._group_snapshot(self.by_major),
            "by_trigger": self._group_snapshot(self.by_trigger),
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
        f"6. CHI TIẾT GẦN ĐÂY (tối đa {SUMMARY_DETAIL_LIMIT} lượt đo)",
        f"  {'#':>3} {'Timestamp':<25} {'Source':<15} {'Case':<5} {'Major':<7} {'Trigger':<18} {'Params':<32} "
        f"{'Status':<10} {'Cache':<6} {'Client(ms)':>11} {'Solver(ms)':>11}",
        [
            f"  {idx:>3} {str(e.get('timestamp', '')):<25} {str(e.get('source', '')):<15} "
            f"{str(e.get('case', '')):<5} {str(e.get('major', '')):<7} {str(e.get('trigger', '')):<18} "
            f"{_fmt_params(e.get('params') or {}):<32} {str(e.get('status', '')):<10} "
            f"{'HIT' if e.get('cache_hit') else 'COLD':<6} "
            f"{_fmt_num(e.get('client_elapsed_ms')):>11} {_fmt_num(e.get('solver_elapsed_ms')):>11}"
            for idx, e in enumerate(list(entries)[-SUMMARY_DETAIL_LIMIT:], start=1)
        ],
        width=136,
    )
    lines.append("=" * 136)
    return "\n".join(lines) + "\n"


# --- log files ----------------------------------------------------------------------------------

def _read_entries_unlocked(raw_file: Path) -> tuple[list[dict[str, Any]], bool]:
    if not raw_file.exists():
        return [], False
    entries: deque[dict[str, Any]] = deque(maxlen=MAX_LOG_ENTRIES)
    truncated = False
    with open(raw_file, "r", encoding="utf-8") as fh:
        for line in fh:
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict) and _is_valid_nonneg_number(parsed.get("client_elapsed_ms")):
                if len(entries) == MAX_LOG_ENTRIES:
                    truncated = True
                entries.append(parsed)
    result = list(entries)
    return result, truncated


def _load_state_unlocked(raw_file: Path) -> _IncrementalSummary:
    state = _states.get(raw_file)
    if state is not None:
        return state

    entries, truncated = _read_entries_unlocked(raw_file)
    state = _IncrementalSummary()
    for entry in entries:
        state.add(entry)
    state.dirty = truncated
    if truncated:
        raw_file.write_text(
            "".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries),
            encoding="utf-8",
        )
    _states[raw_file] = state
    return state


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
    """Append a timing entry and incrementally update its bounded session summary."""
    normalized = normalize_entry(entry)

    with _lock:
        directory, raw_file, _ = _paths(log_dir, create=True)
        directory.mkdir(parents=True, exist_ok=True)
        state = _load_state_unlocked(raw_file)
        if state.total_entries >= MAX_LOG_ENTRIES:
            _active_paths.pop(directory, None)
            directory, raw_file, _ = _paths(log_dir, create=True, fresh=True)
            state = _IncrementalSummary()
            _states[raw_file] = state
        with open(raw_file, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(normalized, ensure_ascii=False) + "\n")
        state.add(normalized)
        _rotate_logs(directory)
        summary = state.snapshot()
        _write_summary_unlocked(list(state.recent_entries), summary, directory)
        state.dirty = False

    return _report(directory, summary, entry=normalized)


def summarize_log(*, log_dir: Path | None = None) -> dict[str, Any]:
    """Return the cached summary, loading the latest bounded log at most once."""
    directory, raw_file, summary_file = _paths(log_dir)

    with _lock:
        state = _load_state_unlocked(raw_file)
        summary = state.snapshot()
        if state.total_entries and (state.dirty or not summary_file.exists()):
            directory.mkdir(parents=True, exist_ok=True)
            _write_summary_unlocked(list(state.recent_entries), summary, directory)
            state.dirty = False

    return _report(directory, summary)


def clear_logs(*, log_dir: Path | None = None) -> None:
    """Remove timestamped and legacy timing log files."""
    directory = (Path(log_dir) if log_dir is not None else Path(LOG_DIR)).resolve()
    with _lock:
        paths = [
            *directory.glob(f"{RAW_PREFIX}*.jsonl"),
            *directory.glob(f"{SUMMARY_PREFIX}*.log"),
            directory / RAW_FILENAME,
            directory / SUMMARY_FILENAME,
        ]
        for path in paths:
            path.unlink(missing_ok=True)
        _active_paths.pop(directory, None)
        for raw_file in [path for path in _states if path.parent == directory]:
            _states.pop(raw_file, None)
