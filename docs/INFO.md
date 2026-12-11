# Project Context Baseline — Personalized Graduation Planner (RCPSP-SMTW / CP-SAT)

## 1. Overview & Tech Stack

### Core Purpose
- **Domain:** Personalized multi-semester university graduation roadmap planner for HCMUS Faculty of Information Technology (9 IT specializations, CLC/English-enhanced & Standard programs).
- **Mathematical Formulation:** **RCPSP-SMTW** (*Resource-Constrained Project Scheduling Problem with Selection and Modulo Time Windows*) solved via **Constraint Programming – Satisfiability (CP-SAT)**.
- **Capabilities:** Jointly optimizes course selection and term assignment under curriculum group credit quotas, prerequisite DAGs, periodic school offering windows, per-term credit floors/ceilings, senior-year load exemptions, SOS1 mutual exclusions, legacy course equivalence transfers, user course pins/exclusions, two-stage conflict diagnosis with sequential fallback relaxation, versioned JSON plan export/import with rule validation (`plan_export.js`), print view (`print_view.js`), 2D/3D Three.js focus-graph mode (`focus-layout.js`), live EN/VI DOM translation (`translate.js`, `simple/i18n.js`), portal import confirmation, and parameter-change timing telemetry (`/api/log-timing`).

### Languages, Frameworks, Libraries & Storage
- **Backend / Solver Language:** Python `>=3.11` (`pyproject.toml`; `Dockerfile` uses `python:3.11-slim`; GitHub Actions CI runs Python `3.13`; `README.md` states `3.10+`, incompatible with `typing.NotRequired` in `prechecks.py`). `web_app.py` reconfigures `sys.stdout` to UTF-8 on Windows.
- **HTTP Server:** Python stdlib `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler` (`web_app.py`; zero external web framework; container port `7860`, CLI default `127.0.0.1:8000`) serving static assets and `/api/run` + `/api/log-timing` (`GET`/`POST`).
- **Core Runtime Dependencies (`requirements.txt` / `pyproject.toml`):**
  - `ortools>=9.10` (`ortools.sat.python.cp_model` — CP-SAT solver).
  - `networkx>=3.4.2` (DAG validation, cycle detection, topological sorting, longest path & descendant counts).
  - `numpy>=2.2.6` (Hypergraph matrices and vectors: `W`, `O`, `M_must`, `E_opt`, `REQ`, `P`, `F`, `d`).
  - `cython` & `setuptools` (listed in `requirements.txt` for Render builds and `pyproject.toml` `dev` group: `cython>=3.3.2`, `setuptools>=84.2.1`; `setup.py` compiles `constraints_engine/**/*.py` and `planner/**/*.py` with `boundscheck=False, wraparound=False`). In a local checkout, in-place `.so` builds take precedence over the `.py` sources, so rerun `python setup.py build_ext --inplace` after editing `planner/` or `constraints_engine/`.
- **Testing, Static Analysis & ETL:**
  - `pytest>=9.2.0`, `hypothesis==6.170.26`, `pyrefly==1.5.0` (`pyproject.toml`).
  - `pandas` (+ `openpyxl`, used by `Data/parsing_excel_to_json.py`, undeclared in `pyproject.toml` / `requirements.txt`).
- **Frontend:**
  - Vanilla **ES2022 Modules**, **HTML5**, **CSS3** (zero bundler/framework), utilizing native `<dialog>`, Popover API (`popovertarget`), Invoker Commands (`command="show-modal"`), CSS Anchor Positioning (`position-anchor`), and CSS `:has()` / `:empty` selectors (`frontend/index.html`, `frontend/settings.css`).
  - **Three.js `0.187.0`** (`frontend/vendor/three/`; `WebGPURenderer` with WebGL 2 and classic `WebGLRenderer` fallbacks + `OrbitControls` for 2D/3D overview & focus prerequisite graphs).
  - **Cytoscape.js** (`frontend/vendor/cytoscape.min.js` — legacy vendored library, unused by active entry points).
- **Databases / Persistence:**
  - **No RDBMS or NoSQL database.**
  - Read-only flat JSON catalogs (`mvp/*.json`, `mvp/cn/*.json`, `tests/cases/*.json`).
  - Process-private temp JSON files via `tempfile.mkdtemp(prefix="planner-")` (`planner/sources.py`).
  - Thread-safe in-memory `_LruCache` stores (`planner/service.py`) and `InMemoryPlanRepository` with Compare-And-Swap (`constraints_engine/replacement_apply.py`).
  - Telemetry logs (debug mode only): rotating `logs/param_timing_<timestamp>.jsonl` + atomically replaced `logs/param_timing_summary_<timestamp>.log`, at most 5 files of 10,000 entries, 8 KB per entry (`planner/timing_log.py`).
  - Browser `localStorage` (`ctplanner.lastPlan.v1`, `ctplanner.solveMs`, `ctplanner.theme`, `ctplanner.v1`, `lang`), `sessionStorage["ctplanner.settingsOpen"]`, URL query string state, versioned JSON plan exports (`hcmus-ct-planner-plan` v1), and CLI export (`lo_trinh_tot_nghiep.json`).

---

## 2. System Architecture & Folder Structure

### Architectural Pattern
- **Layered Monolithic Client-Server + 5-Stage Optimization Pipeline + Bitmask Plugin Registry:**
  - **Presentation Layer (`frontend/`):** Dual-surface responsive static SPA:
    - *Main UI (`/`):* Always-visible sticky top bar (phase toggles `Hide not open` / `Hide not selected` / `Show reasoning`, Menu/view/graph/Settings buttons), default-open preset panel + Advanced sliders (including `terms`), floating desktop solve widget (`.solve-strip`), 2D/3D focus graph, native portal confirmation dialog, versioned plan export/import overlay, print view, and live EN/VI DOM translation (`translate.js`). Swappable `bauhaus` & `regular` CSS themes.
    - *Simple UI (`/simple/index.html`):* Lightweight bilingual table UI now supporting failed-course retakes/skips, portal import confirmation, versioned plan save/open/print, and cycle-only warning filtering.
  - **HTTP Transport (`web_app.py`):** Serves static files from `frontend/` and exposes `GET /api/run`, `GET /api/log-timing`, and `POST /api/log-timing`.
  - **Application Service Layer (`planner/`):** Request parsing/validation, single-flight request deduplication, concurrency throttling (`BoundedSemaphore(2)`), mtime-stamped LRU caching (`_results`, `_inputs_cache`, `_equiv_cache`), `cache_hit` reporting, critical-path (`ES`/`LS`/`slack`) graph enrichment, structured `warnings`, course explanations, diagnostics summarization, and JSONL timing telemetry (`timing_log.py`).
  - **Constraint & Solver Engine (`constraints_engine/`):**
    1. *Preprocessing (`preprocessor.py`):* Converts dataclasses + `equivalent_groups` into hypergraph `bundle` $\mathcal{H} = (V, E_{\text{prereq}}, W, O, K, P, d)$ and records `dropped_due_to_no_offering` warnings.
    2. *Stage-1 Fast Pre-Check (`conflict_analyzer.py`):* $O(N_c N_s + |E|)$ necessary-condition checks prior to CP-SAT.
    3. *CP-SAT Model Construction (`solver.py`, `wrapper.py`, `constraints/`, `objective.py`):* 9-bitmask plug-and-play `ConstraintRegistry` + user pins/exclusions + 3-tier weighted linear objective.
    4. *Stage-2 Fallback Relaxation (`conflict_analyzer.py`, `solver.py`):* Leave-one-out pin diagnosis (Tier P, using `ALL_STRICT_WITH_COHORT`) + 9-tier sequential relaxation (including Tier 2 milestone gate via `bundle.get("milestones")`).
    5. *Validation & Export (`solution_validator.py`, `exporter.py`, `replacement_*.py`):* Independent witness validator, JSON exporter, and preview-only elective replacement service.
  - **Data Ingestion Layer (`mvp/`, `prechecks.py`, `Data/`):** Markdown/Excel ETL scripts, 3-state DFS DAG validator, and canonical Python dataclasses.

### Directory Roles
- **`/` (Root):**
  - `web_app.py`: HTTP server entry point (`/api/run`, `/api/log-timing`) and backwards-compatible wrappers (`solve_academic_plan_for_frontend`, `resolve_academic_horizon`).
  - `run_planner.py`: Main CLI runner (`--showmvp` single-case mode vs. `--showcase` 6-scenario mode).
  - `prechecks.py`: Schema consistency and 3-color DFS prerequisite cycle detector (`validate_input`).
  - `test_all_cn.py`: Subprocess/pytest batch runner testing Cases 2 & 3 across all 9 specializations in `mvp/cn/`.
  - `setup.py`, `pyproject.toml`, `requirements.txt`, `Dockerfile`: Build, dependency, and container definitions.
- **`planner/`:** Web backend service package (`request.py`, `service.py`, `sources.py`, `graph.py`, `explain.py`, `diagnostics.py`, `timing_log.py`, `warmup.py`, `check_offerings.py`).
- **`constraints_engine/`:** Core CP-SAT engine (`flags.py`, `preprocessor.py`, `wrapper.py`, `objective.py`, `solver.py`, `conflict_analyzer.py`, `exporter.py`, `config.yaml`, `solution_validator.py`, `replacement_models.py`, `replacement_service.py`, `replacement_apply.py`) and `constraints/` (9 bit-mapped constraint modules, `constraints_senior_exemption.py`, and 3 feature-gated `MTD` replacement helpers).
- **`mvp/`:** Domain dataclasses (`schema.py`), curriculum compiler (`convert_curriculum.py`), runtime loader (`convert_data.py`), `curriculum_full.md`, `ctdt_test_cn_cntt.json`, `cn/ctdt_cn_*.json` (9 specializations), `ke_hoach_mo_hp.json`, `dependencies.json`, `equivalent_courses.json`.
- **`frontend/`:** Static web client:
  - Main UI (`index.html`, `settings.css`, `themes/{bauhaus,regular}.css`, `js/{main,api,guess,cards,model,params,importer,plan_export,print_view,reasons,settings,status,solving,gestures,dom,config,theme,timing,translate}.js`, `js/graph/{view,three-renderer,layout,focus-layout,gpu,warmup}.js`, `js/graph/graph-actions.css`).
  - Simple UI (`simple/{index.html,app.js,i18n.js,style.css}`), `vendor/` (Three.js, Cytoscape), and orphaned legacy files (`app.js`, `styles.css`, `js/graph/{floating,style}.js`).
- **`scripts/` & `logs/`:** HTTP parameter-timing benchmark runner (`scripts/benchmark_param_timing.py`) and generated JSONL/text timing telemetry (`logs/param_timing_*.jsonl`, `logs/param_timing_summary_*.log`).
- **`Data/` & `demo_poc/`:** Excel-to-JSON ETL (`parsing_excel_to_json.py`, source `.xlsx`, intermediate JSONs) and early 9-course PoC (`demo_poc/`) + legacy archive.
- **`tests/`:** Pytest & unittest suites — `cases/` (`test_case_1..5.json`, `test_cases.py`, `display.py`), `scenarios.py`, `constraint_engine/` (19 modules incl. continuity, cohort pin-diagnosis, dropped-offering warnings, Tier-2 milestone, equivalence, property, replacement, and oracle suites), and 8 top-level test modules (`test_planner.py`, `test_service_equivalence.py`, `test_timing_log.py`, etc.).
- **`docs/` & `.agents/`:** Architectural baseline (`docs/INFO.md`), NP-hardness & algorithm selection proof (`docs/PROVE_NPHARD.md`), List-Scheduling $\rho$-approximation outlines (`docs/PLANAPPROX.md`), equivalence spec (`docs/EQUIVALENT_COURSES_SPEC.md`), audit task cards (`docs/TASK_CARDS_INFO_AUDIT.md`), and multi-agent specs/reviews/reports (`.agents/`).

---

## 3. Data Model (Database / State)

### Core Entities & Relationships
- **`Group` $\leftrightarrow$ `Course` (`mvp/schema.py`, `ctdt_*.json`):**
  - *JSON Level (M:N):* 10 groups totaling **138 credits** (`DC_LLCT_BB` 14, `DC_KHXH_TC` 2, `DC_TOANTIN_BB` 28, `DC_TC_TOAN` 4, `DC_TC_KHTN` 8, `CSN_BB` 38, `CN_BB` 16, `CN_TC` 8, `CN_TD` 10, `TN_TC` 10). `convert_data.py` records `Group.dropped_due_to_no_offering` when `filter_no_offerings=True` removes unoffered courses.
  - *Object & Matrix Level:* `unique_by_id=True` binds `Course.group` to the first group seen; `preprocessor.py` reconstructs M:N elective membership in `E_opt[g, i]` and allocates overlapping specialization courses exclusively via binary `alloc[i][g]` ($\sum_g \text{alloc}_{i,g} \le y_i$) with waterfall penalties (`CN_BB: 0`, `CN_TC: 10`, `CN_TD: 100`).
- **Prerequisite DAG (`mvp/dependencies.json`):** 62 directed edges `(source, target)`, verified acyclic via `prechecks.py` and `nx.is_directed_acyclic_graph`.
- **Course Offerings (`mvp/ke_hoach_mo_hp.json`):** 140 `(term, cohort)` records across 127 unique courses (cohorts `2023–2026`, slots `1..3`), expanded modulo `terms_per_year` into $O \in \{0,1\}^{N_c \times N_s}$.
- **Equivalence Groups (`mvp/equivalent_courses.json` $\to$ `EquivalentGroup`):** 140 SOS1 equivalence sets (`EQ_001..EQ_141`, `EQ_013` merged into `EQ_014`); cached in `planner/service.py` and transferred via `apply_equivalent_credit_transfer`.
- **Request & Inputs (`PlanRequest`, `PlanInputs`, `SolverConfig`):** Immutable hashable `PlanRequest` carries horizon bounds, `major`, `cohort`, `fast_track`, `auto_fallback`, objective weights (`c_ideal, m1, m2, w1, w2`), pins/exclusions, and `completed`/`failed` maps; `PlanInputs` bundles filtered `courses`, unfiltered `all_courses`, `groups`, `completed`, `failed`, and `equivalent_groups`.
- **Plan Export Schema (`frontend/js/plan_export.js`):** Versioned JSON (`format: "hcmus-ct-planner-plan"`, `version: 1`) containing `params`, `summary`, and `lo_trinh_theo_hoc_ky` (`hoc_ky`, `tong_tin_chi`, `so_luong_mon`, `danh_sach_mon[{ ma_mon, ten_mon, tin_chi, nhom, trang_thai }]` where `trang_thai` $\in \{\text{passed}, \text{failed}, \text{retake}, \text{scheduled}\}$).
- **Timing Telemetry Entry (`planner/timing_log.py`):** `{ timestamp, unit: "ms", source, trigger, case, major, cohort, params, status, client_elapsed_ms, solver_elapsed_ms, client_cache_hit, server_cache_hit, cache_hit, query, error }`.
- **CP-SAT Decision Variables & Output (`SolverOutput`):** $x_{i,t}, y_i, \text{alloc}_{i,g}, \text{is\_active}_t, \text{is\_senior}_t \in \{0,1\}$, $\text{dev\_term}_t \in \mathbb{Z}_{\ge 0}$; outputs `SolverOutput(status, schedule: List[TermSchedule], unselected_courses, error_message, diagnostic_report)`.
- **Elective Replacement Snapshot (`constraints_engine/replacement_models.py`):** Immutable `PlanningSnapshot` (`revision`, SHA-256 `compute_data_hash`) stored in `InMemoryPlanRepository` with CAS (`compare_and_swap`).

### State Management Approach
- **Backend (`planner/`):** Stateless HTTP transport backed by three thread-safe `_LruCache` instances (`_results` size 64 keyed by `(PlanRequest, file_stamp)` with `equivalent_courses.json`, `_inputs_cache` size 16, `_equiv_cache` size 4), `_inflight` `threading.Event` coalescing map, and `timing_log._lock`.
- **Frontend Main App (`frontend/js/`):**
  - *URL Query String as SSOT:* Solver parameters, `case`, `cohort`, `major`, pins, exclusions, and imported `completed`/`failed` courses live in `window.location.search` (`history.replaceState`).
  - *Controller & CSS State:* Plain `state` object in `main.js` (`{ data, phase, locked, refreshing, transition, dirty, termsHaveUnselected, importing }`), Popover/`<dialog>` open state + CSS `:has()`/`:empty` visibility rules (`settings.css`), `sessionStorage["ctplanner.settingsOpen"]`, `localStorage` (`ctplanner.lastPlan.v1`, `ctplanner.solveMs`, `ctplanner.theme`, `lang`), 24-entry `Map` + in-flight `Promise` dedup (`api.js`), and `window.__paramTiming` (`timing.js`).
- **Frontend Simple App (`frontend/simple/app.js`):** Plain `state` object (including `state.failed`) persisted to `localStorage["ctplanner.v1"]` and `localStorage["lang"]`, with `ctplanner.theme` + `sessionStorage["ctplanner.settingsOpen"]`.

---

## 4. Core Workflows

### 1) Interactive Plan Solve, Preset/Pin Re-Optimization & Timing Telemetry (`GET /api/run`, `POST /api/log-timing`)
- **Request:** Parameter presets, sliders (including `terms`), or card pin/exclude actions update URL params; `prefetchPlan()` pre-warms on `150ms` hover, `guessPlan()` renders a Kahn topological draft if uncached after `600ms`, and `fetchPlan()` calls `GET /api/run?<canonical_query>`.
- **Process:**
  1. `PlanRequest.from_query()` + `resolve_horizon()` validate bounds (`1 <= terms <= 120`, `min <= max`; `BadRequest` $\to$ `400`).
  2. `service.solve_plan()` checks `_results` LRU (returning `cache_hit: True` on cache/single-flight hit), joins `_inflight`, or acquires `BoundedSemaphore(2)`.
  3. `load_inputs()` builds `cohort_offerings_path`, loads `filter_no_offerings=True` `courses` + unfiltered `all_courses`, and loads cached `equivalent_courses.json` (`_load_equivalent_groups`).
  4. `solve_academic_plan()` runs `ConflictAnalysisLayer.pre_check`, builds 9-bit CP-SAT model (`mask="111111111"`), solves (`15s` cap, `4` workers), and normalizes shared-group labels chronologically (`CN_BB -> CN_TC -> CN_TD`).
  5. `without_rescue_plan()` clears non-solved schedules; `serialize_plan()` enriches `CourseGraph` metrics (`es`, `ls`, `slack`, `critical`), structured `warnings` (`prerequisite_cycle`, `group_mandatory_due_to_no_offering`), and `diagnostics`.
- **Response & Telemetry:** Returns HTTP `200` JSON with `cache_hit: False`. With `PLANNER_DEBUG=1`, `timing.js` `POST`s the client wall-clock duration of user-initiated changes to `/api/log-timing`, which updates the active JSONL log and its summary (`GET` returns aggregated stats). Otherwise both methods return `{"ok": true, "disabled": true}` without touching log files, and the browser stops sending after the first such reply.

### 2) Two-Stage Conflict Analysis & Fallback Relaxation (`ConflictAnalysisLayer`)
- **Stage 1 — Fast Pre-Check (`conflict_analyzer.py:fast_pre_check`):** Bitmask-aware $O(N_c N_s + |E|)$ checks for pin validity/equivalences (`PINNED_COURSE_CONFLICT`), mandatory exclusions (`EXCLUDED_REQUIRED`), remaining credit capacity (`CAPACITY_OVERFLOW`), single-term overload (`OFFERING_CONFLICT`), and critical-path length (`HORIZON_TOO_SHORT`). Skips base solve (`solver_skipped=True`) and triggers `rescue_after_pre_check` when `auto_fallback=True`.
- **Stage 2 — Post-Solve Relaxation (`diagnose` $\to$ `diagnose_and_relax`):**
  - *Tier P (`_diagnose_pinned_courses`):* Solves without pins and runs leave-one-out unpinning using `ConstraintBit.ALL_STRICT_WITH_COHORT` (`511`) so uncompleted courses stay $\ge \text{current\_term}$.
  - *Tiers 0–9 (`diagnose_and_relax`):* Sequentially relaxes bounds/bits requiring `_is_rescue > 0` new credits: Tier 0 (`0A`/`0B`) $\to$ Tier 1 (Bit 7) $\to$ Tier 2 (Bit 6, gated on `bundle.get("milestones")`) $\to$ Tier 3 ($C_{\max}+2..8$ / $C_{\min}\to 0$ / Bit 2) $\to$ Tier 4/4B ($N_s+1..5$) $\to$ Tier 5 (Bit 1) $\to$ Tier 6 (Bit 5) $\to$ Tier 7 (Bit 3) $\to$ Tier 8 (Bit 4) $\to$ Tier 9 ($C_{\max}+4$ + Bit 1), followed by `_explain_for_user` verified `user_options`.

### 3) Portal Transcript Import, Plan Export/Overlay & Print (`importer.js`, `plan_export.js`, `print_view.js`)
- **Import Flow:** Authenticated HCMUS Portal Bookmarklet scrapes `#tbDiemThiGK` into `/#imported=<json>` (or user uploads `.csv`/`.json`). Both Main and Simple UIs open a confirmation modal defaulting cohort via `earliestPortalYear(rows)`, map passed ($P_i=1$) vs. failed ($F_i=1$) courses, isolate `?case=imported` from sample datasets, apply legacy equivalence transfers (`equivalent_courses.json`), and schedule retakes for unpassed prerequisites/cores.
- **Export / Overlay / Print Flow:** `savePlanFile()` downloads versioned JSON (`hcmus-ct-planner-plan` v1). Importing a saved plan runs `applySavedScheduleOverlay()` over a fresh `/api/run` payload and calls `meetsCurrentRules()` to verify pins/rules—flagging `stale` plans with a one-click `"Re-solve with current rules"` action. `print_view.js` builds term tables cleanly on `window.beforeprint`.

### Authentication & Authorization (Auth)
- **No Auth / Public Stateless Access:** Zero user accounts, sessions, tokens, RBAC, or CORS headers. `/api/run` has no per-client rate limit; `POST /api/log-timing` (debug mode only) allows 60 requests per 60 s per IP (`429`).
- **Active Security Boundaries:**
  - Static path-traversal guard: `candidate.resolve().is_relative_to(FRONTEND_DIR)`.
  - `POST /api/log-timing` body size cap (`MAX_LOG_BODY_BYTES = 65536` $\to$ `413`), missing `Content-Length`/JSON checks (`400`), and error redaction (`PLANNER_DEBUG=1` required for raw stack errors).
  - Solver resource caps (`MAX_TERMS = 120`, `time_limit_seconds = 15.0`, `BoundedSemaphore(2)`).
  - DOM XSS avoidance via `el()` + `textContent`; portal credentials remain strictly inside the student's browser tab.

---

## 5. Conventions & Technical Debt

### Naming & Indexing Conventions
- **Python:** `snake_case` functions/modules, `PascalCase` dataclasses/enums (`PlanRequest`, `SolverConfig`, `ConstraintBit`, `DiagnosticReport`), `UPPER_SNAKE_CASE` constants, uppercase matrix symbols inside `constraints_engine/` (`W`, `O`, `M_must`, `E_opt`, `REQ`, `P`, `F`, `d`, `Nc`, `Ns`, `Ng`; CP-SAT vars `x_{i}_{t}`, `y_{i}`, `is_active_{t}`, `is_senior_{t}`, `dev_term_{t}`).
- **JavaScript & CSS:** `camelCase` functions/vars, `PascalCase` classes (`GraphView`, `ThreeGraphRenderer`), `UPPER_SNAKE_CASE` config maps, `kebab-case` CSS classes.
- **API Endpoints:**
  - `GET /api/run`: compact/aliased params (`major`/`cn`, `tpy`/`terms_per_year`, `min`, `max`, `pin`, `exclude`/`term_exclude`, `include`, `completed`/`passed`, `failed`, `fast_track`/`fasttrack`, `fallback`, `c_ideal`, `m1`, `m2`, `w1`, `w2`). *(`.agents/specifications/api_contract.md`'s `POST /api/v1/planner/solve` remains unimplemented.)*
  - `GET /api/log-timing` & `POST /api/log-timing`: JSON telemetry summary & ingestion (`planner/timing_log.py`).
- **Term Indexing:** Strictly **0-based** (`0..Ns-1`) inside `constraints_engine/` vs. **1-based** (`1..Ns`) across CLI, `SolverConfig.pinned_courses`, `TermSchedule.term`, APIs, and Frontend.

### Hardcoded Values, Incomplete Features & Potential Logic Bugs

#### High-Risk Logic, Data & Telemetry Debt
- **`filter_no_offerings=True` Silently Drops Mandatory Courses:** Although `dropped_due_to_no_offering` now emits `group_mandatory_due_to_no_offering` warnings, `load_curriculum_and_offerings(..., filter_no_offerings=True)` still strips unoffered `CN_BB` courses in **KHMT** (`CSC18101..18104`), **CNGT** (`CSC14007`, `CSC15009`, `CSC15109`), and **ATTT** (`CSC15109`), and `build_curriculum_matrices()` still flips groups with `total_group_credits <= REQ[g]` to `M_must = 1`.
- **Over-Broad Past-Debt Forcing on Electives (`detect_past_debt_courses` + Bit 8):** `preprocessor.py:detect_past_debt_courses` marks all uncompleted courses (including optional electives) with `earliest_base_term < current_term` into `debt_schedule`, which `constraints_cohort_schedule.py` forces (`sum(x[c_idx, 0..target_t]) == 1`) unless excluded.
- **8-Bit Preset Masks Strip Bit 8 (`COHORT_SCHEDULE`):** While `_diagnose_pinned_courses` now uses `ALL_STRICT_WITH_COHORT`, `flags.py` presets `ALL_STRICT` (`255`) and `WITHOUT_*` (`253`, `251`, `247`, `239`) remain 8-bit (`diagnose_and_relax` manually ORs in `COHORT_SCHEDULE`).
- **Worst-Case Fallback Latency (~225s) & `UNKNOWN` Misclassification:** Base `15s` + `6s` trials across $1+k$ pin trials + ~10 relaxation tiers + up to ~24 option sweeps can block a solve semaphore slot for ~3.5 minutes; `UNKNOWN` timeouts are treated as `_is_rescue == False`.
- **Remaining Superset Group Check in `tests/test_mvp_basic_roadmap_ktpm.py`:** Line 214 still computes raw set intersection `set(g.courses) & taken` instead of `ScheduledCourse.group_id` exclusive allocation (unlike `tests/constraint_engine/test_mvp_solution.py`, which was fixed).
- **Debug-Only Timing Telemetry Limits:** With `PLANNER_DEBUG=1`, `/api/log-timing` is still unauthenticated, the rate limit is per source IP (shared behind a reverse proxy), and each `record_timing()` rewrites the summary file under a process-global `threading.Lock`. Production must leave `PLANNER_DEBUG` unset. `scripts/benchmark_param_timing.py` clears existing timing logs and directly mutates private `service._results._items`.

#### Data & Generator Footguns
- **`mvp/convert_curriculum.py`:** `--include-graduation` defaults to `False` (stripping `TN_TC` from 138 $\to$ 128 TC); `build_major_curriculum` omits `courses_bb` from `CN_TC` (diverging from `ctdt_test_cn_cntt.json`), `CN_TD` drops cross-major/`7.2.2.9.3`/`7.2.3` courses while injecting unoffered `CSC10102`, and hardcodes `CSC10204` as `12 TC`.
- **`mvp/equivalent_courses.json` Duplicates & Stale Metadata:** `CTT005` is duplicated in `EQ_014`/`EQ_015` (and `CSC15001` in `EQ_052`/`EQ_114`), K2023 credits (`3 TC` for `MTH00005..00008`) lag K2025 (`4 TC`), and 1-to-many equivalences (`BAA00001`, `CSC00004`) are unmodeled.
- **Fragile `mvp/schema.py` Tuple & Type Contracts:** `Course.start_cohort`/`terms` assume `term < cohort` via `min/max` (`_oldest = 0` swaps them when offerings are empty).

#### Frontend, Integration & Documentation Debt
- **String-Matching i18n Gaps (`frontend/js/translate.js`):** Relies on fragile exact phrase/regex matching; `"Hide not open"`, its tooltip, and several `aria-label`s (`"Pinned courses"`, `"Excluded courses"`, `"Course status color guide"`, `"Solver parameters"`) currently lack Vietnamese entries.
- **Frontend Edge Cases & Browser API Requirements:**
  - Relies on modern Chromium/Safari features (`command`/`commandfor` Invoker Commands, CSS Anchor Positioning, CSS `:has()`).
  - `meetsCurrentRules()` (`plan_export.js`) lacks an `AbortController` timeout; `main.js` sets `state.importing` without declaring it on initial `state`.
  - `simple/app.js` passes unguarded `() => state.data` to `initPrintView` (unlike Main's `confirmedPlan`) and passes an obsolete `themes: THEMES` argument to `initSettings()`.
  - Manual cross-file constant coupling: `.course-canvas.pulling` (`140px`, `.04`) in `settings.css` must match `GESTURE` in `config.js`; `FOCUS.fontSize = 38` in `focus-layout.js` must match `NAME_FONT` in `three-renderer.js` (`arrangeRings()` also assumes 600 rings suffice).
- **Broken & Orphaned Legacy Frontend Files:** `layoutCategories()` in `frontend/js/graph/layout.js` (lines 32–78) references undeclared identifiers (`block.radius`, `titleMargin`, `gap`, `groups`, `positions`, `bounds`) and throws `ReferenceError` if called; `frontend/app.js`, `frontend/styles.css`, `frontend/vendor/cytoscape.min.js`, and `frontend/js/graph/{floating,style}.js` remain unused dead code.
- **Dormant / Unwired Backend Features:** `constraints_engine/config.yaml` is never read; `planner/warmup.py` (`warmup.start()`) is never called by `web_app.py`; the `MTD` replacement subsystem (`replacement_*.py`, `solution_validator.py`) has no CLI/HTTP route, rejects `min_credits_per_term > 0` and mask bits `6..9`, and sets `terms_per_year=max(horizon, 1)`; `preprocessor.py` hardcodes `GRADUATION_MIN_CREDITS = 110`, `senior_credit_threshold = 100`, year `2026`, and fallback `c_credits = 3`.
- **Packaging & Documentation Drift:** `run_planner.py` and `planner/service.py` import runtime code from `tests/` (excluded by `setup.py`); `run_scenario_1` overwrites `lo_trinh_tot_nghiep.json`; `CONSTRAINTS_ARCHITECTURE.md` and `.agents/Usage/*.tex` swap Bit 6 and Bit 7 vs. `flags.py` and reference nonexistent presets (`FAST_TRACK`, `LIGHT_LOAD`); `.agents/specifications/constraint_model.md` lists a nonexistent `Bit 9: TIME_CONFLICTS`; `README.md` cites Python `3.10+`.
