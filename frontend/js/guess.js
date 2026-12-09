// A fast, approximate answer to "what will the solver return?", computed in the browser from the
// plan already on screen. It applies the user's change (pin / exclude), then repairs whatever that
// breaks: prerequisites must finish in an earlier term, courses move only to terms they are
// offered in, and terms stay under the credit cap when possible. It is a draft, never a verdict.

export function guessPlan(data, {pins = {}, excludes = []} = {}) {
    if (!data?.courses?.length) return null;
    const courses = data.courses.map((c) => ({...c, guessed: false}));
    const byId = new Map(courses.map((c) => [c.id, c]));
    const maxCredits = data.limits?.max_credits ?? Infinity;
    const lastTerm = data.limits?.terms ?? 99;

    const globalEx = new Set(excludes.filter((t) => !t.includes(":")));
    const termEx = new Set(excludes.filter((t) => t.includes(":")));
    const prereqs = new Map();
    for (const {source, target} of data.edges ?? []) {
        if (!prereqs.has(target)) prereqs.set(target, []);
        prereqs.get(target).push(source);
    }

    const load = new Map();
    const addLoad = (term, credits) => load.set(term, (load.get(term) ?? 0) + credits);
    const unplace = (c) => {
        if (c.term) addLoad(c.term, -c.credits);
        c.term = null;
        c.status = c.offered_terms?.length ? "unselected" : "unavailable";
        c.guessed = true;
    };
    const place = (c, term) => {
        if (c.term !== term) c.guessed = true;
        c.term = term;
        c.status = "scheduled";
        addLoad(term, c.credits);
    };
    for (const c of courses) if (c.term && !c.passed) addLoad(c.term, c.credits);

    // 1. Apply the change itself.
    const fixed = new Set();
    const displaced = new Set();
    for (const c of courses) {
        if (c.passed) continue;
        if (globalEx.has(c.id)) unplace(c);
        else if (c.term && termEx.has(`${c.id}:${c.term}`)) {
            unplace(c);
            displaced.add(c.id);
        }
    }
    for (const [id, term] of Object.entries(pins)) {
        const c = byId.get(id);
        if (!c || c.passed) continue;
        if (c.term) addLoad(c.term, -c.credits);
        c.term = null;
        place(c, term);
        fixed.add(id);
    }

    // 2. Repair in prerequisite order (Kahn), so a course is judged after everything it depends on.
    const indegree = new Map(courses.map((c) => [c.id, 0]));
    const dependents = new Map();
    for (const [target, sources] of prereqs) {
        for (const source of sources) {
            if (!byId.has(source) || !byId.has(target)) continue;
            indegree.set(target, indegree.get(target) + 1);
            if (!dependents.has(source)) dependents.set(source, []);
            dependents.get(source).push(target);
        }
    }
    const queue = courses.filter((c) => indegree.get(c.id) === 0).map((c) => c.id);
    for (let i = 0; i < queue.length; i++) {
        const c = byId.get(queue[i]);
        for (const next of dependents.get(c.id) ?? []) {
            indegree.set(next, indegree.get(next) - 1);
            if (indegree.get(next) === 0) queue.push(next);
        }
        if (c.passed || (!c.term && !displaced.has(c.id))) continue;

        let earliest = 1;
        let missing = false;
        for (const pid of prereqs.get(c.id) ?? []) {
            const p = byId.get(pid);
            if (!p || p.passed || p.failed) continue;
            if (p.term) earliest = Math.max(earliest, p.term + 1);
            else missing = true;
        }
        if (missing && !fixed.has(c.id)) {
            if (c.term) unplace(c);
            continue;
        }
        if (fixed.has(c.id)) {
            if (c.term < earliest) c.guessConflict = true;
            continue;
        }
        if (c.term && c.term >= earliest && !displaced.has(c.id)) continue;

        const options = (c.offered_terms ?? []).filter(
            (t) => t >= earliest && t <= lastTerm && !termEx.has(`${c.id}:${t}`),
        );
        const target = options.find((t) => (load.get(t) ?? 0) + c.credits <= maxCredits) ?? options[0];
        if (c.term) addLoad(c.term, -c.credits);
        c.term = null;
        if (target) place(c, target);
        else unplace(c);
    }

    const moved = courses.filter((c) => c.guessed).length;
    return {
        ...data,
        courses,
        error: null,
        diagnostics: null,
        limits: {...data.limits, pinned_courses: {...pins}},
        guess: true,
        guessMoved: moved,
    };
}

/** Ids whose term differs between the draft and the real plan. */
export function diffTerms(draft, real) {
    const was = new Map(draft.courses.map((c) => [c.id, c.term ?? null]));
    return new Set(real.courses.filter((c) => (was.get(c.id) ?? null) !== (c.term ?? null)).map((c) => c.id));
}
