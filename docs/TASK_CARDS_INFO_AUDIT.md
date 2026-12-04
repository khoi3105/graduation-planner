# Task Cards — INFO.md Confirmed Defects

> Generated from the verified audit of `INFO.md` (6 confirmed items). Each card is self-contained:
> an implementer agent should need nothing beyond this file, the cited source files, and a repo checkout.
> Do not reorder, merge, or skip sections — an incomplete card is not a valid card.

---

## TASK-01 — Bit 7 (`CONTIGUOUS_STUDY`) logs enforcement it never performed

### [Goal & Req ID]
`REQ-INFO-01`. Stop `applied_rules` from reporting `BIT_7: CONTIGUOUS_STUDY` as enforced when the
constraint function silently no-ops because Bit 2 (`CREDIT_LOAD_LIMITS`) never allocated `is_active`.

### [Target Anchors]
- `constraints_engine/constraints/constraints_continuity.py:48` — the short-circuit:
  ```python
  if not is_active or Ns <= 1:
      return
  ```
- `constraints_engine/wrapper.py:195-217` (`apply_constraints_by_bitmask`) — logs
  `applied_rules.append(f"BIT_{rule.bit_index}: {rule.name}")` unconditionally whenever
  `mask_val & rule.bit`, **before** checking whether `rule.func` actually added constraints
  (line 215, right after the unconditional call `rule.func(model, x, y, data)` on line 214).
- `constraints_engine/constraints/constraints_credit_load.py` — the only place `data["is_active"]`
  is populated (Bit 2's module). Confirms Bit 7's dependency on Bit 2 being enabled first.

### [Implementation Spec]
1. Change `add_contiguous_study_constraints` in `constraints_continuity.py` to **return a boolean**
   indicating whether it added any constraint, instead of implicitly returning `None` on both the
   early-exit and success paths. Minimal signature change: keep `*args, **kwargs`, but make every
   `return` statement explicit (`return False` on line 48's early exit, `return True` at the end of
   the function body after constraints are added).
2. In `wrapper.py`'s `apply_constraints_by_bitmask` (around line 206-217), capture the return value of
   `rule.func(model, x, y, data)` into a local variable (e.g. `added = rule.func(...)`), and only
   append to `applied_rules` when `added is not False` (default to logging as before if a rule
   returns `None`, to avoid silently breaking the other 8 constraint functions that don't yet return
   a boolean — this task touches `constraints_continuity.py` only, not the other 8 modules).
3. Do not change the registry (`ConstraintRegistry`), `flags.py`, or any other constraint module's
   signature or return contract in this task.

### [Edge Cases]
- `Ns <= 1` (single-term horizon): must still log as **not applied** (same short-circuit path).
- `is_active` empty dict (Bit 2 disabled): must log as **not applied**.
- `is_active` populated but `Ns > 1` and constraints are added: must log as **applied**, unchanged
  from current behavior.
- A caller invoking `add_contiguous_study_constraints` directly (bypassing the wrapper, e.g. in a
  test) must not break — the new `False`/`True` return value must not raise if the caller ignores it.

### [Constraints]
- `ALLOWED_FILES`: `constraints_engine/constraints/constraints_continuity.py`,
  `constraints_engine/wrapper.py`.
- `DO_NOT_MODIFY`: the other 8 files under `constraints_engine/constraints/`, `flags.py`,
  `preprocessor.py`, `solver.py`, any test file (tests are added, not edited, per Verification below).
- No new dependencies. No renaming of `is_active`, `applied_rules`, or the bit-name string format
  (`"BIT_{n}: {NAME}"`) — other code/log consumers may parse that string.
- Do not refactor `apply_constraints_by_bitmask`'s loop structure beyond capturing the return value.

### [Verification Criteria]
- Run: `pytest tests/constraint_engine/ -k "continuity or applied_rules" -v`
- **New regression test required** (add to `tests/constraint_engine/test_constraints_continuity.py`,
  create the file if absent): build a `data` dict with Bit 7 enabled, Bit 2 disabled (`is_active = {}`,
  `Ns = 4`), call `apply_constraints_by_bitmask` with `mask` including only Bit 7, and assert
  `"BIT_7: CONTIGUOUS_STUDY" not in applied_rules`. Before the fix this assertion **fails**
  (the string is present); after the fix it must pass — this is the falsifiable proof the old bug
  is caught.
- Also assert the existing positive case still logs correctly: Bit 2 **and** Bit 7 both enabled with
  non-empty `is_active` and `Ns = 4` → `"BIT_7: CONTIGUOUS_STUDY" in applied_rules`.
- Full suite must stay green: `pytest tests/ -x`.

---

## TASK-02 — Bit 0 / Bit 8 split the "no past-term scheduling" invariant; `ALL_STRICT` drops Bit 8

### [Goal & Req ID]
`REQ-INFO-02`. Ensure the "course cannot be scheduled before `current_term`" invariant holds even
when callers solve with the 8-bit `ALL_STRICT` mask (which excludes Bit 8), specifically inside
`_diagnose_pinned_courses`.

### [Target Anchors]
- `constraints_engine/constraints/constraints_uniqueness.py:41-54` (Bit 0) — enforces
  `sum(x[i,t] for t in range(Ns)) == y[i]` for `P[i] == 0`, with **no lower bound on which `t`** —
  a course can legally land at any `t`, including `t < current_term`.
- `constraints_engine/constraints/constraints_cohort_schedule.py:32-36` (Bit 8) — the **only** place
  that adds `model.Add(x[i, t] == 0)` for `t < current_term` when `P[i] == 0`.
- `constraints_engine/flags.py:39` — `ALL_STRICT = 0b11111111` (255, 8 bits, **excludes** Bit 8 / 256).
- `constraints_engine/flags.py:41-44` — all four `WITHOUT_*` presets are also 8-bit masks (253, 251,
  247, 239), so none of them carry Bit 8 either.
- `constraints_engine/conflict_analyzer.py` function `_diagnose_pinned_courses`, inner closure
  `_solve` — calls `solve_academic_plan(..., constraint_mask=ConstraintBit.ALL_STRICT, ...)`. This is
  the call site that trials pin-removal diagnoses for mid-program students
  (`current_term > 0`) using a mask that cannot enforce the past-term boundary.
- `constraints_engine/constraints/constraints_credit_load.py` — exempts `t < current_term` from
  `C_max` entirely (separately confirmed, not touched by this task — see **Edge Cases** for why this
  matters to the fix).

### [Implementation Spec]
1. In `_diagnose_pinned_courses`'s `_solve` closure inside `conflict_analyzer.py`, change
   `constraint_mask=ConstraintBit.ALL_STRICT` to
   `constraint_mask=ConstraintBit.ALL_STRICT | ConstraintBit.COHORT_SCHEDULE`
   (i.e. `255 | 256 = 511`, equivalent to `ALL_STRICT_WITH_COHORT`). Prefer using the existing
   `ALL_STRICT_WITH_COHORT` enum member directly for clarity if that doesn't change diagnostic
   semantics elsewhere in the function (check for any other reads of `ALL_STRICT` in the same
   function body first — change only this specific `_solve` closure's call, not every usage of
   `ALL_STRICT` in the file).
2. Do **not** touch `constraints_uniqueness.py` — it is correctly scoped to Bit 0's job (pass/unique
   state), and adding a past-term check there would duplicate Bit 8's responsibility and violate the
   project's declarative "one constraint per bit" convention (see `ConstraintRegistry` design in
   `INFO.md` §2).
3. Do not change `flags.py`'s preset values (`ALL_STRICT`, `WITHOUT_*`) — those are used elsewhere
   (fallback relaxation tiers) and are correctly 8-bit for their own purpose (isolating individual
   diagnosis dimensions). This task is scoped to the one call site that incorrectly relies on
   `ALL_STRICT` while needing the cohort boundary.

### [Edge Cases]
- `current_term == 0` (first-term student): Bit 8's loop body is gated by
  `if current_term > 0:` (`constraints_cohort_schedule.py:31`), so adding Bit 8 to the mask must be a
  no-op for this case — verify no behavior change for first-term students.
- A pin that targets a **past** term (`pinned_courses[cid] < current_term`): confirm this still
  raises the existing `PINNED_COURSE_CONFLICT` path upstream in `fast_pre_check`, rather than being
  newly rejected deeper in `_diagnose_pinned_courses` with a different, confusing error.
- With Bit 8 now active in `_solve`, the `debt_schedule` logic (lines 38-55 of
  `constraints_cohort_schedule.py`) also activates. Confirm this does not introduce **new**
  infeasibility in the leave-one-out pin trials for existing passing test fixtures — if it does,
  that is itself informative (it may mean some fixtures were only passing due to the bug) and must
  be reported back, not silently patched around.

### [Constraints]
- `ALLOWED_FILES`: `constraints_engine/conflict_analyzer.py` (only the `_diagnose_pinned_courses`
  function's `_solve` closure).
- `DO_NOT_MODIFY`: `constraints_engine/flags.py`, `constraints_engine/constraints/constraints_uniqueness.py`,
  `constraints_engine/constraints/constraints_cohort_schedule.py`, any other function in
  `conflict_analyzer.py`.
- No new dependencies, no new constraint bits, no new presets.

### [Verification Criteria]
- Run: `pytest tests/constraint_engine/ -k "pin or cohort or diagnose" -v`
- **New regression test required**: construct a mid-program student fixture
  (`current_term = 3`, at least one unfinished mandatory course, at least one pinned course that
  forces a leave-one-out trial), call `_diagnose_pinned_courses` (or the public entrypoint that
  invokes it), and assert that **no** returned trial schedule has `x[i,t] == 1` for any
  `t < current_term` on an uncompleted course. Before the fix, construct the fixture so the credit
  cap is deliberately exceeded for `t < current_term` (e.g. stuff 30+ credits of unfinished courses
  into the past window) — under the old `ALL_STRICT`-only mask this is scheduled anyway (no cap, no
  boundary); after the fix it must be rejected or relocated to `t >= current_term`.
- Full suite must stay green: `pytest tests/ -x`.

---

## TASK-03 — `filter_no_offerings=True` silently converts mandatory courses into "mandatory group" status via a credit-count side effect

### [Goal & Req ID]
`REQ-INFO-03`. Surface (not silently absorb) the case where stripping unoffered courses shrinks a
curriculum group below its `REQ[g]` target, which currently flips the group's remaining courses into
forced-mandatory (`M_must[g, i] = 1`) with no warning to the caller or the diagnostic report.

### [Target Anchors]
- `run_planner.py:228` — `filter_no_offerings=True` (CLI path).
- `planner/service.py:226` — `filter_no_offerings=True` (web `/api/run` path, via
  `load_curriculum_and_offerings(**paths, filter_no_offerings=True)`).
- `constraints_engine/preprocessor.py:358-365` — the mutation site:
  ```python
  total_group_credits = sum(c_credits.get(cid, 0) for cid in g_cids)
  is_strict_mandatory = (total_group_credits <= REQ[g]) or ("_bb" in gid.lower() and total_group_credits == REQ[g])
  ...
      M_must[g, c_idx] = 1
  ```
  This is a pure function of `total_group_credits` vs `REQ[g]`; it has no awareness of *why*
  `total_group_credits` shrank (legitimate small elective pool vs. courses stripped upstream by
  `filter_no_offerings`).

### [Implementation Spec]
1. **Do not change the `is_strict_mandatory` formula** — it is a correct, intentional rule for
   genuinely small elective groups. The defect is the *lack of visibility* into when this rule fires
   because of upstream filtering rather than genuine curriculum design.
2. In the course-loading path (wherever `filter_no_offerings=True` actually removes courses from
   `Group.courses` — locate this via `grep -n "filter_no_offerings" constraints_engine/*.py mvp/*.py`
   and confirm the exact function before editing; do not guess the call site), record which course
   IDs were dropped per group into a new list, e.g. `dropped_due_to_no_offering: Dict[str, List[str]]`
   keyed by group ID.
3. Thread this dict into the `bundle` returned by `preprocessor.py`'s main build function (same dict
   that already carries `M_must`, `REQ`, etc. — add one new key, do not restructure the bundle).
4. In `build_curriculum_matrices` (the function containing the `is_strict_mandatory` check at line
   358-365), when `is_strict_mandatory` is `True` **and** `dropped_due_to_no_offering.get(gid)` is
   non-empty, append a human-readable warning string to a `warnings: List[str]` list already present
   on the bundle/diagnostics path (reuse the existing `warnings` surface used by
   `planner/service.py`'s response — check `planner/diagnostics.py` or `service.py`'s response
   serialization for the existing warnings list before adding a new one).
5. Example warning text: `f"Group {gid} became fully mandatory because {len(dropped)} course(s) were dropped for having no scheduled offering: {dropped}"`.

### [Edge Cases]
- Group has zero dropped courses but is still naturally `is_strict_mandatory` (small elective pool by
  design): must **not** emit a warning — only warn when `dropped_due_to_no_offering[gid]` is non-empty.
- `filter_no_offerings=False` callers (if any exist or are added later): `dropped_due_to_no_offering`
  must be empty/absent, never populated, so no false warnings appear for callers who disabled the
  filter.
- A group with **all** its courses dropped (zero courses remain): must not crash
  `build_curriculum_matrices` — confirm current behavior with an empty `g_cids` list first (likely
  `total_group_credits = 0 <= REQ[g]` is already true and handled; just confirm, don't assume).

### [Constraints]
- `ALLOWED_FILES`: the course-loading function that applies `filter_no_offerings` (identify exact
  file via grep as instructed above — expected to be in `mvp/` or `constraints_engine/preprocessor.py`),
  `constraints_engine/preprocessor.py` (`build_curriculum_matrices` and the bundle-assembly function),
  `planner/service.py` only if the existing `warnings` response field needs the new key wired through
  (check first; do not add a new top-level API field if one already exists for this purpose).
- `DO_NOT_MODIFY`: `is_strict_mandatory`'s formula, `REQ[g]` computation, `run_planner.py` (CLI output
  format — if CLI warnings need surfacing, that is a separate follow-up task, not in scope here).
- No new dependencies. No change to `/api/run`'s existing query parameters.

### [Verification Criteria]
- Run: `pytest tests/constraint_engine/ -k "curriculum or filter_no_offerings" -v`
- **New regression test required**: build a synthetic curriculum where one elective group's courses
  are entirely absent from the offerings JSON, run the loader with `filter_no_offerings=True`, and
  assert the returned bundle's `dropped_due_to_no_offering[group_id]` is non-empty **and** a matching
  warning string appears in the diagnostics/warnings output. A second assertion: run the same
  curriculum with a group that is naturally small (no dropped courses) and assert **no** warning is
  emitted for that group — this is the negative case proving the fix doesn't over-warn.
- Confirm `test_all_cn.py` (the 9-specialization regression runner) still passes 18/18:
  `python test_all_cn.py` (or `pytest test_all_cn.py` if pytest-wrapped).
- Full suite must stay green: `pytest tests/ -x`.

---

## TASK-04 — Tier 2 (credit-milestone relaxation) in `diagnose_and_relax` is unreachable dead code

### [Goal & Req ID]
`REQ-INFO-04`. Make Tier 2 of the fallback relaxation pipeline actually reachable, so milestone-caused
infeasibility (the 110-TC `TN_TC` graduation gate) is diagnosed instead of silently skipped.

### [Target Anchors]
- `constraints_engine/solver.py:879` — the unreachable gate:
  ```python
  if options.get("milestones"):
  ```
  `options` is the caller-supplied kwargs dict; no caller in the current codebase passes a
  `"milestones"` key into it, so this is always falsy.
- `constraints_engine/preprocessor.py:642-658` (`build_graduation_milestones`) and
  `preprocessor.py:1032,1081` — milestones are **already computed automatically** and stored as
  `bundle["milestones"]` on every solve; this is the data Tier 2 should actually be checking.
- `constraints_engine/solver.py` function `diagnose_and_relax` — the enclosing function; confirm its
  local variable name for the bundle/data dict it has in scope at line 879 before editing (likely
  `data` or `bundle` — read lines 668-879 to confirm the exact name in context, do not assume).

### [Implementation Spec]
1. Change line 879 from `if options.get("milestones"):` to check the actual bundle's milestones list,
   e.g. `if bundle.get("milestones"):` (substitute the correct in-scope variable name confirmed from
   reading the function body — do not introduce a new variable or re-fetch milestones from
   `preprocessor.py`; the data is already available in-scope since it was built during the initial
   `solve_academic_plan` call this function is diagnosing).
2. Do not change `build_graduation_milestones`, `GRADUATION_MIN_CREDITS`, or any other milestone
   computation logic — this task only fixes the dead gate, not the milestone logic itself.
3. Leave the `options.get("milestones")` kwarg mechanism itself alone if any other code path still
   reads it for a different purpose (grep for other usages of `options.get("milestones")` or
   `options["milestones"]` across the repo before deleting the kwarg entirely — if none exist beyond
   this one dead check, it is safe to just replace the condition without removing the kwarg
   infrastructure, to minimize blast radius).

### [Edge Cases]
- Curriculum with **no** `TN_TC` graduation group (if such a fixture exists in `tests/cases/`):
  `bundle["milestones"]` will be an empty list, and `if bundle.get("milestones")` must correctly
  evaluate to `False`, keeping Tier 2 skipped exactly as today — no regression for curricula without
  a milestone.
- Confirm Tier 2 firing does not change results for currently-passing infeasible-diagnosis fixtures
  where the **actual** root cause is a different tier (e.g. prerequisite chain) — Tier 2 should only
  intercept cases where relaxing Bit 6 specifically produces a rescue; if an earlier tier (0/1) already
  rescues the same instance, tier ordering must still return the earlier tier's diagnosis unchanged
  (confirm by reading the tier loop structure above line 876 — do not assume Tier 2 is "first" without
  checking).

### [Constraints]
- `ALLOWED_FILES`: `constraints_engine/solver.py` (single line / single condition change at the
  Tier 2 gate only).
- `DO_NOT_MODIFY`: `preprocessor.py`, any other tier's gate condition in `diagnose_and_relax`,
  `flags.py`.
- This is a 1-line semantic fix. Do not refactor the surrounding tier dispatch into a different
  control structure (e.g. a dict-based dispatch table) as part of this task — that would be an
  unrequested refactor.

### [Verification Criteria]
- Run: `pytest tests/constraint_engine/ -k "relax or milestone or tier" -v`
- **New regression test required**: construct a fixture where the *only* feasibility blocker is the
  110-TC milestone (e.g. `TN_TC`'s capstone course is pinned to an early term where accumulated
  credits are deliberately insufficient, with no other constraint violated), run
  `diagnose_and_relax`, and assert the returned `DiagnosticReport` has
  `root_cause_type == RootCauseType.MILESTONE_RESTRICTION` (confirm this enum member's exact name by
  reading `constraints_engine/solver.py` near line 895 before writing the assertion). Before the fix,
  this test must fail (Tier 2 never runs, so the diagnosis falls through to a later/wrong tier or
  reports unrescuable); after the fix it must pass.
- Full suite must stay green: `pytest tests/ -x`.

---

## TASK-05 — Course equivalence (`equivalent_courses.json`) is implemented but never wired into `/api/run`

### [Goal & Req ID]
`REQ-INFO-05`. Wire the already-implemented, already-tested equivalence/SOS1 substitution logic into
the live `planner/service.py` request path, so legacy-code credit transfer actually applies to
real user requests instead of only to unit tests that call `constraints_engine/` directly.

### [Target Anchors]
- `constraints_engine/preprocessor.py:693` (`load_equivalent_courses`) and
  `constraints_engine/__init__.py:25,68` — the function is implemented and exported.
- `planner/service.py` — confirm via `grep -n "equivalent_courses\|load_equivalent_courses" planner/*.py`
  that **no** call site exists today (expected: zero matches). This is the integration gap.
- `planner/service.py:226` area — where `load_curriculum_and_offerings` is already called; this is the
  natural place to also call `load_equivalent_courses` and thread its result into the same `bundle`
  construction path that feeds `solve_academic_plan`.
- Whichever function builds the `bundle`/`data` dict passed to `solve_academic_plan` (confirm exact
  name — likely in `preprocessor.py`'s main build entrypoint) must accept an `equivalent_groups`
  parameter if it does not already (check its signature first; do not assume it needs a new
  parameter without confirming the existing one — `constraints_engine/__init__.py` exports suggest
  there may already be a parameter for this that is simply never populated by `planner/service.py`).

### [Implementation Spec]
1. First, read `constraints_engine/preprocessor.py`'s main bundle-building function's full signature
   and confirm whether it already accepts an equivalence-groups argument (e.g. `equivalent_groups=None`
   defaulting to a no-op). If it does, the fix is purely in `planner/service.py`: call
   `load_equivalent_courses()` once (reuse existing caching patterns already in `service.py` — e.g.
   the `_LruCache`/`_inputs_cache` pattern — do not add an uncached disk read on every request) and
   pass the result through to the bundle builder.
2. If the bundle builder does **not** yet accept this parameter, add it with a safe default
   (`None` → treated as "no equivalence groups", preserving current behavior for any other caller that
   doesn't pass it) rather than making it required — this avoids breaking `run_planner.py` or test
   fixtures that call the bundle builder without this argument.
3. Confirm Bit 5 (`MUTUALLY_EXCLUSIVE`, SOS1) is already active in the production mask used by
   `planner/service.py` (check the mask passed to `solve_academic_plan` in `service.py`) — if Bit 5 is
   already on but was simply never fed real equivalence groups (empty `E = {}` effectively), wiring
   the data through is sufficient; no new bit or mask change should be needed.

### [Edge Cases]
- `equivalent_courses.json` fails to load (missing file, malformed JSON): must not crash `/api/run` —
  fall back to the current no-equivalence behavior and log a warning, not raise an unhandled
  exception into the HTTP handler.
- A request with no completed/failed legacy courses at all: wiring this in must produce **identical**
  output to before the fix (equivalence logic should be a no-op when no legacy course codes are
  present in the transcript).
- Known data-quality issues already flagged in `INFO.md` (duplicate legacy code `CTT005` in `EQ_014`
  and `EQ_015`, stale K2023 credit metadata) are **out of scope** for this task — wiring the existing
  logic in as-is, not fixing the JSON data. Do not attempt to deduplicate or correct
  `equivalent_courses.json` as part of this task.

### [Constraints]
- `ALLOWED_FILES`: `planner/service.py`, and only if required per Implementation Spec step 2, the
  bundle-building function's signature in `constraints_engine/preprocessor.py` (adding one optional
  parameter — not restructuring the function).
- `DO_NOT_MODIFY`: `mvp/equivalent_courses.json` (data-quality issues are a separate task),
  `constraints_engine/constraints/` (Bit 5's constraint logic itself is already correct and tested),
  `run_planner.py` unless you confirm it needs the same wiring for CLI parity (if so, flag this as a
  follow-up, do not silently expand scope to the CLI in this task).
- No new endpoints, no new query parameters on `/api/run` — this is a backend wiring fix the end user
  should not need any new flag to benefit from, unless the team deliberately wants an opt-out flag,
  which must be confirmed with the user before adding one.

### [Verification Criteria]
- Run: `pytest tests/constraint_engine/ -k "equivalent or sos1" -v`
- **New regression test required** (integration-level, not unit-level — add to
  `tests/` at the `planner/service.py` level, e.g. a new `tests/test_service_equivalence.py` or
  extend the closest existing integration test file): simulate a request through
  `planner/service.py`'s request-handling entrypoint (not calling `constraints_engine/` directly)
  with a transcript containing a known legacy-equivalent course code from `equivalent_courses.json`,
  and assert the resulting schedule honors the SOS1 mutual-exclusion / credit-transfer behavior
  (e.g. the modern replacement course is not redundantly required). Before the fix, this test must
  fail by showing the equivalence had no effect (equivalent group size 1, i.e. unwired); after the fix
  it must pass.
- Full suite must stay green: `pytest tests/ -x`.

---

## TASK-06 — `CN_TD` group credit assertion is a superset no-op in `test_mvp_solution.py`

### [Goal & Req ID]
`REQ-INFO-06`. Make the `CN_TD` group's credit-target assertion actually exercise `CN_TD`-specific
courses, instead of trivially passing because `CN_TD.courses ⊇ CN_BB.courses ∪ CN_TC.courses`.

### [Target Anchors]
- `tests/constraint_engine/test_mvp_solution.py`, function
  `test_mvp_solution_covers_every_group_credit_target` — the weak assertion:
  ```python
  credits_by_group = {
      group.id: sum(
          course_by_id[course_id].credits
          for course_id in set(group.courses) & scheduled_set
      )
      for group in groups
  }
  assert all(
      credits_by_group[group.id] >= group.credits_target
      for group in groups
  )
  ```
  This evaluates every group **independently**, including `CN_TD`, whose `.courses` list is a
  documented superset of `CN_BB` and `CN_TC` (per `INFO.md`'s own convention notes on
  `mvp/convert_curriculum.py`'s group construction). Satisfying `CN_BB` (16 TC) + `CN_TC` (8 TC) = 24 TC
  automatically clears `CN_TD`'s 10 TC target without ever scheduling a course unique to `CN_TD`.

### [Implementation Spec]
1. Do not change `preprocessor.py`'s `alloc`-based exclusive-allocation logic
   (`constraints_curriculum.py`, confirmed correct in the PROVE.md audit) — the **solver** already
   allocates each course's credits to exactly one group via `alloc[i][g]`. The defect is purely in the
   **test's** assertion, which bypasses `alloc` and recomputes group credit membership via raw set
   intersection on `group.courses`, ignoring exclusivity.
2. Change the test to use the same exclusive-allocation semantics the solver actually enforces: either
   (a) read back which group each scheduled course was allocated to, if `SolverOutput`/`ScheduledCourse`
   already exposes an allocated-group field (check `ScheduledCourse`'s fields first — the `group_id`
   field mentioned in `INFO.md` §3 may already carry this), and assert against that instead of raw set
   membership; or (b) if no such field exists yet, add a narrower assertion specifically for `CN_TD`
   that requires at least one scheduled course present in `CN_TD.courses` but **absent** from
   `CN_BB.courses | CN_TC.courses` (i.e. a `CN_TD`-exclusive course), in addition to (not replacing)
   the existing aggregate check.
3. Prefer option (a) if `ScheduledCourse.group_id` is already populated correctly by the solver — this
   is the more faithful fix. Confirm by reading `constraints_engine/exporter.py` or wherever
   `ScheduledCourse` is constructed from the solved `alloc` variables before choosing between (a) and (b).

### [Edge Cases]
- A curriculum/specialization where `CN_TD` has **zero** exclusive courses (fully covered by
  `CN_BB ∪ CN_TC` by design, if any such specialization exists among the 9 in `mvp/cn/`): the new
  assertion must not spuriously fail for that specialization — check all 9 `ctdt_cn_*.json` files for
  whether any has an empty `CN_TD`-exclusive set before finalizing the assertion, and if one exists,
  make the stricter check conditional on `CN_TD`-exclusive courses existing in that curriculum's data
  (skip or soften the check for that one specialization, with a comment explaining why).
- Running this against all 9 specializations via `test_all_cn.py` must not regress; if the stricter
  assertion newly fails for any specialization, that is a **real finding** to report back (it may mean
  that specialization's `CN_TD` requirement was never actually being met), not something to silence.

### [Constraints]
- `ALLOWED_FILES`: `tests/constraint_engine/test_mvp_solution.py` only (plus `tests/scenarios.py` or
  conftest fixtures only if strictly required to expose `group_id`/allocation data already computed
  by the solver — do not add new solver-side computation to support this test).
- `DO_NOT_MODIFY`: `constraints_engine/constraints/constraints_curriculum.py` (the `alloc` logic is
  correct per prior audit), any `mvp/cn/ctdt_cn_*.json` curriculum data file.
- This is a test-only fix. No production code changes unless `ScheduledCourse.group_id` turns out to be
  missing or incorrect, in which case stop and report that as a separate, higher-priority finding
  rather than patching it inline as part of this test task.

### [Verification Criteria]
- Run: `pytest tests/constraint_engine/test_mvp_solution.py -v`
- **Falsifiable proof the old gap is closed**: temporarily (in a scratch/local run, not committed)
  simulate the historical bug by stubbing a solve that schedules `CN_BB` and `CN_TC` courses only,
  zero `CN_TD`-exclusive courses, and confirm the **new** assertion fails on this input (proving it
  now actually discriminates `CN_TD`), whereas the **old** assertion would have passed. Document this
  manual check in the PR/commit description; it does not need to ship as a permanent test, since
  constructing a solver output that violates real constraints is artificial — but the reviewer must
  see evidence this was checked.
- Run `python test_all_cn.py` (or its pytest wrapper) across all 9 specializations and confirm 18/18
  (or report any new failures as genuine findings, per Edge Cases above).
- Full suite must stay green: `pytest tests/ -x`.
