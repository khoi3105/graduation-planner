"""Why a course sits where it does.

Returns structured reasons (`{"code": ..., **params}`) instead of English sentences, so the
presentation layer owns wording and language. The frontend formats them in `js/reasons.js`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from .graph import CourseGraph
from .request import Horizon

Reason = dict[str, Any]


@dataclass(frozen=True)
class ExplainContext:
    graph: CourseGraph
    completed: Mapping[str, int]
    placed_term: Mapping[str, int]
    term_credits: Mapping[int, int]
    offered_ids: frozenset[str]  # courses that have an offering in the course plan
    future_terms: Mapping[str, list[int]]  # terms (after the last completed one) each course is offered in
    horizon: Horizon
    # False when the request could not be planned at all (the page then shows why, not a plan).
    has_plan: bool = True
    failed: Mapping[str, int] = field(default_factory=dict)


def explain_course(course, ctx: ExplainContext) -> list[Reason]:
    cid = course.id
    if cid in ctx.completed:
        return [{"code": "already_passed", "term": ctx.completed[cid]}]

    prereqs = ctx.graph.prerequisites.get(cid, ())
    term = ctx.placed_term.get(cid)
    if term is None:
        reasons = _explain_unscheduled(cid, prereqs, ctx)
        if cid in ctx.failed:
            reasons.insert(0, {"code": "retake_failed", "term": ctx.failed[cid]})
        return reasons

    reasons = []
    if cid in ctx.failed:
        reasons.append({"code": "retake_failed", "term": ctx.failed[cid]})
    reasons.append(_prerequisite_reason(prereqs, ctx))

    floor = ctx.graph.earliest(cid)
    if term <= floor:
        reasons.append({"code": "earliest_possible", "term": term})
    else:
        reasons.append({
            "code": "delayed",
            "term": term,
            "earliest": floor,
            "terms_later": term - floor,
            "term_credits": ctx.term_credits.get(term, 0),
            "min_credits": ctx.horizon.min_credits,
            "max_credits": ctx.horizon.max_credits,
        })

    if course.terms_offered:
        slot = (term - 1) % ctx.horizon.terms_per_year + 1
        reasons.append({"code": "offered_slot", "term": term, "slot": slot})

    unlocks = ctx.graph.unlock_count(cid)
    if unlocks:
        reasons.append({"code": "unlocks", "count": unlocks})
    return reasons


def _explain_unscheduled(cid: str, prereqs, ctx: ExplainContext) -> list[Reason]:
    future = ctx.future_terms.get(cid, [])
    if cid not in ctx.offered_ids:
        first: Reason = {"code": "no_offering"}
    elif not future:
        first = {"code": "no_remaining_offering"}
    elif not ctx.has_plan:
        # No plan was built, so "the solver left it out" / "its prerequisites are not scheduled"
        # would be false: nothing was scheduled. The banner explains why there is no plan.
        return []
    else:
        first = {"code": "not_selected", "offered_terms": future}
    reasons: list[Reason] = [first]
    if not ctx.has_plan:
        return reasons
    missing = [p for p in prereqs if p not in ctx.placed_term and p not in ctx.failed]
    if missing:
        reasons.append({"code": "prereqs_unscheduled", "courses": missing})
    return reasons


def _prerequisite_reason(prereqs, ctx: ExplainContext) -> Reason:
    if not prereqs:
        return {"code": "no_prereqs"}
    blocking = [p for p in prereqs if p not in ctx.failed]
    if not blocking:
        return {"code": "prereq_unlocked_by_attempt", "courses": list(prereqs)}
    latest = max(blocking, key=lambda p: ctx.placed_term.get(p, 0))
    when = ctx.placed_term.get(latest)
    if when:
        return {"code": "after_prereq", "course": latest, "term": when}
    return {"code": "prereq_unscheduled", "course": latest}
