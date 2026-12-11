"""MTD-07: oracle vét cạn độc lập (không dùng solver/validator) so với preview CP-SAT. Dữ liệu GIẢ LẬP."""
import itertools
import random
from typing import Any

import pytest

from constraints_engine.replacement_models import (
    CourseRecord, GroupRecord, PlanStatus, ReplacementRequest, baseline_metrics, compute_data_hash,
)
from constraints_engine.replacement_service import preview_replacement
from tests.constraint_engine.test_replacement_contract import make_snapshot, meta

CAP = 6


def oracle_feasible(
    courses: dict[str, dict[str, Any]],
    groups: list[dict[str, Any]],
    horizon: int,
    cap: int,
    t_base: int,
    c_base: int,
    required: list[str],
    excluded: list[str],
    cur: int = 0,
) -> list[dict[str, int]]:
    """Tập mọi gán (dict course->term) thỏa luật; viết lại độc lập từ đặc tả."""
    ids = sorted(courses)
    out = []
    for combo in itertools.product([None] + list(range(cur, min(horizon, t_base))), repeat=len(ids)):
        asg = {c: t for c, t in zip(ids, combo) if t is not None}
        if any(r not in asg for r in required) or any(e in asg for e in excluded):
            continue
        if sum(courses[c]["cr"] for c in asg) > c_base:
            continue
        if any(t not in courses[c]["open"] for c, t in asg.items()):
            continue
        load = {}
        for c, t in asg.items():
            load[t] = load.get(t, 0) + courses[c]["cr"]
        if any(v > cap for v in load.values()):
            continue
        if any(p not in asg or asg[p] >= t for c, t in asg.items() for p in courses[c]["pre"]):
            continue
        if any(sum(courses[c]["cr"] for c in g["courses"] if c in asg) < g["target"] for g in groups):
            continue
        if any(m not in asg for g in groups for m in g["must"]):
            continue
        out.append(asg)
    return out


def build(seed):
    rnd = random.Random(seed)
    horizon = 3
    names = ["A", "B", "C", "M"]
    spec: dict[str, dict[str, Any]] = {
        n: dict(cr=3, open=set(rnd.sample(range(horizon), rnd.randint(1, 3))), pre=[])
        for n in names
    }
    if rnd.random() < 0.5:
        spec["C"]["pre"] = ["M"]
    spec["M"]["open"] = {0, 1, 2}
    base_term_a = min(spec["A"]["open"])
    recs = tuple(CourseRecord(n, 3, tuple(spec[n]["pre"]), (), tuple(sorted(spec[n]["open"]))) for n in names)
    groups = (GroupRecord("G", 3, ("A", "B", "C")), GroupRecord("REQ", 3, ("M",), mandatory=("M",)))
    base = (("M", 0), ("A", base_term_a))
    snap = make_snapshot(courses=recs, groups=groups, horizon=horizon, baseline_assignment=base,
                         metadata={n: meta(n) for n in names})
    return snap, spec


@pytest.mark.parametrize("seed", range(40))
def test_preview_matches_exhaustive_oracle(seed):
    snap, spec = build(seed)
    # baseline có thể vi phạm tiên quyết (không quan trọng cho oracle: chỉ T_base, C_base)
    t_base, c_base = baseline_metrics(snap)
    gl = [dict(courses=g.courses, target=g.credits_target, must=g.mandatory) for g in snap.groups]
    feas = oracle_feasible(spec, gl, snap.horizon, CAP, t_base, c_base, ["B"], ["A"])
    req = ReplacementRequest("A", "B", snap.revision, compute_data_hash(snap), preferred_courses={"C": 4})
    pv = preview_replacement(snap, req)
    if not feas:
        assert pv.status is PlanStatus.INFEASIBLE_UNDER_POLICY, (pv.status, pv.reason_codes)
        return
    assert pv.status is PlanStatus.VERIFIED_NO_DELAY, (pv.status, pv.reason_codes)
    assert pv.schedule is not None
    got = dict(pv.schedule)
    assert got in feas  # witness thuộc tập khả thi của oracle
    best_pref = max(4 * ("C" in f) for f in feas)
    assert pv.preference_score == best_pref and pv.preference_optimal
    # tầng 2: disruption tối thiểu trong số các nghiệm đạt pref tối ưu
    base = dict(snap.baseline_assignment)

    def disruption(f):
        return sum(1 for c in base if base[c] != f.get(c)) + sum(1 for c in f if c not in base)

    top = [f for f in feas if 4 * ("C" in f) == best_pref]
    assert disruption(got) == min(disruption(f) for f in top)
    assert pv.delay_terms == 0
