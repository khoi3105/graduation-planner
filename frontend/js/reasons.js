// The API returns structured reasons ({ code, ...params }); wording lives here.
const FORMATTERS = {
    already_passed: (r) => `Already passed (term ${r.term}), nothing to schedule.`,
    retake_failed: (r) => `Failed earlier (term ${r.term}), must be retaken to earn graduation credits.`,
    restored_from_plan: (r) => `Placed at term ${r.saved_term} from saved plan.`,
    restored_unselected: () => "Not selected in the saved plan.",
    prereq_unlocked_by_attempt: (r) =>
        `Prerequisite(s) ${(r.courses || []).join(", ")} were already attempted, so this course is unlocked.`,
    no_offering: () => "Unavailable: the course plan has no offering for it, so the solver cannot place it.",
    no_remaining_offering: () => "Unavailable: it is only offered in terms that are already over.",
    not_selected: (r) =>
        `Not selected: the solver met the graduation requirements without it. Offered in term(s) ${r.offered_terms.join(", ")}; pin it to a term to force it in.`,
    prereqs_unscheduled: (r) => `Its prerequisites are not scheduled: ${r.courses.join(", ")}.`,
    no_prereqs: () => "No prerequisites, so it can be placed in any term it is offered.",
    after_prereq: (r) => `Prerequisite ${r.course} is in term ${r.term}, so this must come after it.`,
    prereq_unscheduled: (r) => `Prerequisite ${r.course} has no scheduled term.`,
    earliest_possible: (r) => `Term ${r.term} is the earliest its prerequisite chain allows.`,
    delayed: (r) =>
        `Earliest possible is term ${r.earliest}; placed ${r.terms_later} term(s) later to keep each term ` +
        `within ${r.min_credits}-${r.max_credits} credits (term ${r.term} has ${r.term_credits}).`,
    offered_slot: (r) => `Offered in semester slot ${r.slot} of the year, which matches term ${r.term}.`,
    unlocks: (r) => `Unlocks ${r.count} other course(s), so it is scheduled before them.`,
    legacy_course_code: (r) => `Mã CTĐT cũ: ${r.old_id}.`,
};

export const formatReason = (reason) => (FORMATTERS[reason.code] ?? (() => reason.code))(reason);
export const formatReasons = (reasons = []) => reasons.map(formatReason);
