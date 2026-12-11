// Measure parameter-change -> solver response duration (ms) and persist to backend logs/.
const TIMING_ENDPOINT = "/api/log-timing";
const TIMING_STORAGE_KEY = "ctplanner.paramTiming";
const MAX_SESSION_ENTRIES = 500;
const entries = [];
// Set once the server says it does not record timings (production): nothing more is collected or sent.
let loggingDisabled = false;

export function isParamTimingEnabled() {
    if (typeof window === "undefined") return false;
    try {
        const param = new URLSearchParams(window.location?.search || "").get("timing");
        if (param === "1") return true;
        if (param === "0") return false;
    } catch { /* ignore invalid location */ }
    try {
        return localStorage.getItem(TIMING_STORAGE_KEY) === "1";
    } catch {
        return false;
    }
}

export function setParamTimingEnabled(enabled) {
    if (typeof window === "undefined") return false;
    const flag = Boolean(enabled);
    if (flag) loggingDisabled = false;
    try {
        if (flag) localStorage.setItem(TIMING_STORAGE_KEY, "1");
        else localStorage.removeItem(TIMING_STORAGE_KEY);
        return flag;
    } catch {
        return false;
    }
}

function statsFor(items) {
    if (!items.length) {
        return {unit: "ms", count: 0, avgMs: null, minMs: null, maxMs: null};
    }
    const values = items.map((item) => item.client_elapsed_ms);
    const sum = values.reduce((acc, v) => acc + v, 0);
    return {
        unit: "ms",
        count: values.length,
        avgMs: Number((sum / values.length).toFixed(2)),
        minMs: Number(Math.min(...values).toFixed(2)),
        maxMs: Number(Math.max(...values).toFixed(2)),
    };
}

export function getSessionTimingStats() {
    const cold = entries.filter((e) => !e.cache_hit && e.status !== "ERROR");
    const all = statsFor(entries);
    const coldStats = statsFor(cold);
    return {
        unit: "ms",
        count: all.count,
        coldCount: coldStats.count,
        avgMs: coldStats.avgMs ?? all.avgMs,
        minMs: coldStats.minMs ?? all.minMs,
        maxMs: coldStats.maxMs ?? all.maxMs,
        all,
        cold: coldStats,
    };
}

if (typeof window !== "undefined") {
    window.__paramTiming = {
        entries,
        getStats: getSessionTimingStats,
        maxEntries: MAX_SESSION_ENTRIES,
        isEnabled: isParamTimingEnabled,
        enable: () => setParamTimingEnabled(true),
        disable: () => setParamTimingEnabled(false),
    };
}

function remember(payload) {
    entries.push(payload);
    if (entries.length > MAX_SESSION_ENTRIES) {
        entries.splice(0, entries.length - MAX_SESSION_ENTRIES);
    }
    const stats = getSessionTimingStats();
    const cacheTag = payload.cache_hit ? "CACHE" : "COLD";
    const solverText = payload.solver_elapsed_ms != null ? `${payload.solver_elapsed_ms} ms` : "n/a";
    console.info(
        `[ParamTiming] ${payload.trigger} | case=${payload.case} major=${payload.major} | ` +
        `client=${payload.client_elapsed_ms} ms | solver=${solverText} | ${cacheTag} | ` +
        `session(cold=${stats.coldCount}/${stats.count}): avg=${stats.avgMs} ms, min=${stats.minMs} ms, max=${stats.maxMs} ms`,
    );
}

export function reportParamTiming(record) {
    if (!isParamTimingEnabled() || loggingDisabled || record?.userInitiated !== true) return null;

    const clientElapsedMs = Number(Number(record?.client_elapsed_ms ?? 0).toFixed(2));
    const solverElapsedMs =
        typeof record?.solver_elapsed_ms === "number" && Number.isFinite(record.solver_elapsed_ms)
            ? Number(record.solver_elapsed_ms.toFixed(2))
            : null;

    const payload = {
        timestamp: new Date().toISOString(),
        unit: "ms",
        source: record?.source || "frontend",
        trigger: record?.trigger || "param:change",
        case: String(record?.case ?? ""),
        major: String(record?.major ?? ""),
        cohort: record?.cohort ?? null,
        params: record?.params && typeof record.params === "object" ? record.params : {},
        status: String(record?.status || "UNKNOWN"),
        client_elapsed_ms: clientElapsedMs,
        solver_elapsed_ms: solverElapsedMs,
        client_cache_hit: Boolean(record?.client_cache_hit),
        server_cache_hit: Boolean(record?.server_cache_hit),
        cache_hit: Boolean(record?.cache_hit || record?.client_cache_hit || record?.server_cache_hit),
        query: String(record?.query ?? ""),
        error: record?.error ?? null,
    };

    if (typeof fetch === "function") {
        fetch(TIMING_ENDPOINT, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
            keepalive: true,
        }).then(async (response) => {
            const reply = response.ok ? await response.json() : null;
            if (reply?.disabled) {
                loggingDisabled = true;
                return;
            }
            remember(payload);
            if (!response.ok) {
                console.warn(`[ParamTiming] not saved on the server (HTTP ${response.status})`);
            }
        }).catch(() => {
        });
    }

    return payload;
}
