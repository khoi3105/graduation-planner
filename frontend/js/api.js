// Plan fetching with three layers of reuse, so the page rarely waits on the solver cold:
//   1. in-memory cache + in-flight dedupe (hover prefetch lands here)
//   2. the last plan persisted in localStorage (shown as a draft while the real solve runs)
//   3. a running average of solve time (drives the progress strip's ETA)
const LAST_KEY = "ctplanner.lastPlan.v1";
const MS_KEY = "ctplanner.solveMs";
const MAX_MEMORY = 24;

const memory = new Map(); // canonical query -> payload
const inflight = new Map(); // canonical query -> promise
let prefetching = 0;

/** Same request, same key: defaults filled in and list-valued params sorted. */
export function canonicalQuery(search = window.location.search) {
    const params = new URLSearchParams(search);
    if (!params.has("case")) params.set("case", "2");
    if (!params.has("program")) params.set("program", "clc");
    for (const key of ["pin", "exclude", "completed", "passed"]) {
        if (!params.has(key)) continue;
        params.set(key, params.get(key).split(",").filter(Boolean).sort().join(","));
    }
    params.sort();
    return params.toString();
}

const storage = {
    get(key) {
        try {
            return localStorage.getItem(key);
        } catch {
            return null;
        }
    },
    set(key, value) {
        try {
            localStorage.setItem(key, value);
        } catch { /* quota or private mode */
        }
    },
};

export const peekPlan = (search) => memory.get(canonicalQuery(search)) ?? null;

/** Last plan this browser saw, for the draft shown before the first response. */
export function peekLastPlan() {
    try {
        const saved = JSON.parse(storage.get(LAST_KEY) || "null");
        return saved?.plan?.courses?.length ? saved.plan : null;
    } catch {
        return null;
    }
}

export function typicalSolveMs() {
    const value = Number(storage.get(MS_KEY));
    return value > 0 ? value : null;
}

function remember(query, plan, ms) {
    memory.set(query, plan);
    while (memory.size > MAX_MEMORY) memory.delete(memory.keys().next().value);
    if (plan.courses?.length) storage.set(LAST_KEY, JSON.stringify({plan}));
    // Ignore near-instant (cache-hit) responses so the ETA reflects real solves.
    if (ms > 400) {
        const prev = typicalSolveMs();
        storage.set(MS_KEY, String(Math.round(prev ? prev * 0.6 + ms * 0.4 : ms)));
    }
}

async function request(query) {
    const started = performance.now();
    const response = await fetch(`/api/run?${query}`);
    let body = null;
    try {
        body = await response.json();
    } catch { /* generic error below */
    }
    if (!response.ok || !body) {
        throw new Error(body?.error || `Request failed (HTTP ${response.status})`);
    }
    remember(query, body, performance.now() - started);
    return body;
}

/** Fetch the plan, forwarding the page's own query string to /api/run. */
export function fetchPlan(search = window.location.search) {
    const query = canonicalQuery(search);
    if (memory.has(query)) return Promise.resolve(memory.get(query));
    if (inflight.has(query)) return inflight.get(query);
    const promise = request(query).finally(() => inflight.delete(query));
    inflight.set(query, promise);
    return promise;
}

/**
 * Warm the cache for a request the user is probably about to make. One prefetch at a time so the
 * server (2 solve slots) always has a slot free for a real click. Never throws.
 */
export function prefetchPlan(search) {
    const query = canonicalQuery(search);
    if (memory.has(query) || inflight.has(query) || prefetching >= 1) return;
    prefetching += 1;
    fetchPlan(search).catch(() => {
    }).finally(() => {
        prefetching -= 1;
    });
}
