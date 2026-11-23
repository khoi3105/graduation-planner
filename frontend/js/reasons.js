// The API returns structured reasons ({ code, ...params }); wording lives here.
const FORMATTERS = {
  already_passed: (r) => `Already passed (term ${r.term}), nothing to schedule.`,
  no_offering: () => "No offering in the course plan, so the solver cannot place it.",
  not_needed: () => "Not selected: graduation credit requirements are already met without it.",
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
};

export const formatReason = (reason) => (FORMATTERS[reason.code] ?? (() => reason.code))(reason);
export const formatReasons = (reasons = []) => reasons.map(formatReason);
