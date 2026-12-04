# Project Context Baseline — Personalized Graduation Planner (RCPSP-SMTW / CP-SAT)

## 1. Overview & Tech Stack

### Core Purpose
- **Domain:** Personalized multi-semester university graduation roadmap planner for HCMUS Faculty of Information Technology (9 IT specializations, CLC/English-enhanced & Standard programs).
- **Mathematical Formulation:** **RCPSP-SMTW** (*Resource-Constrained Project Scheduling Problem with Selection and Modulo Time Windows*) solved via **Constraint Programming – Satisfiability (CP-SAT)**.
- **Capabilities:** Jointly optimizes course selection and term assignment under curriculum group credit quotas, prerequisite DAGs, periodic school offering windows, per-term credit floors/ceilings, senior-year load exemptions, SOS1 mutual exclusions, legacy course equivalence transfers, user course pins/exclusions, and a two-stage conflict analyzer with sequential fallback relaxation.

### Languages, Frameworks, Libraries & Storage
- **Backend / Solver Language:** Python `>=3.11` (`pyproject.toml`; `Dockerfile` uses `python:3.11-slim`; GitHub Actions CI runs Python `3.13`; `README.md` states `3.10+`, incompatible with `typing.NotRequired` in `prechecks.py`).
- **HTTP Server:** Python stdlib `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler` (`web_app.py`; zero external web framework; container port `7860`, CLI default `127.0.0.1:8000`).
- **Core Optimization & Scientific Libraries (`pyproject.toml` / `requirements.txt`):**
  - `ortools>=9.10` (`ortools.sat.python.cp_model` — CP-SAT solver).
  - `networkx>=3.4.2` (DAG validation, cycle detection, topological sorting, longest path & descendant counts).
  - `numpy>=2.2.6` (Hypergraph matrices and vectors: `W`, `O`, `M_must`, `E_opt`, `REQ`, `P`, `F`, `d`).
- **Testing, Static Analysis & Native Compilation:**
  - `pytest>=9.2.0` (unit, integration, data-hygiene, and brute-force oracle suites).
  - `hypothesis==6.170.26` (property-based tests).
  - `pyrefly==1.5.0` (Python type checker).
  - `cython>=3.3.2` & `setuptools>=84.2.1` (dev group; `setup.py` compiles `constraints_engine/**/*.py` and `planner/**/*.py` with `boundscheck=False, wraparound=False`).
  - `pandas` (+ `openpyxl`, used by `Data/parsing_excel_to_json.py`, undeclared in `pyproject.toml` / `requirements.txt`).
- **Frontend:**
  - Vanilla **ES2022 Modules**, **HTML5**, **CSS3** (no bundler, transpiler, or UI framework).
  - **Three.js `0.187.0`** (vendored in `frontend/vendor/three/`; `WebGPURenderer` with WebGL 2 and classic `WebGLRenderer` fallbacks + `OrbitControls` for 2D/3D prerequisite graphs).
  - **Cytoscape.js** (`frontend/vendor/cytoscape.min.js` — legacy vendored library, unused by active entry points).
- **Databases / Persistence:**
  - **No RDBMS or NoSQL database.**
  - Read-only flat JSON catalogs (`mvp/*.json`, `mvp/cn/*.json`, `tests/cases/*.json`).
  - Process-private temp JSON files via `tempfile.mkdtemp(prefix="planner-")` (`planner/sources.py`).
  - Thread-safe in-memory `_LruCache` (`planner/service.py`) and `InMemoryPlanRepository` with Compare-And-Swap (`constraints_engine/replacement_apply.py`).
  - Browser `localStorage` + URL query string state; CLI file export (`lo_trinh_tot_nghiep.json`).

---

## 2. System Architecture & Folder Structure

### Architectural Pattern
- **Layered Monolithic Client-Server + 5-Stage Optimization Pipeline + Bitmask Plugin Registry:**
  - **Presentation Layer (`frontend/`):** Dual-surface static SPA — Main interactive canvas/3D-graph UI (`/` with live-swappable `bauhaus` and `regular` CSS themes) and lightweight bilingual table UI (`/simple/index.html`).
  - **HTTP Transport (`web_app.py`):** Serves static files from `frontend/` and exposes a single RPC-like endpoint `GET /api/run`.
  - **Application Service Layer (`planner/`):** Request parsing/validation, single-flight request deduplication, concurrency throttling (`BoundedSemaphore(2)`), mtime-stamped LRU caching, critical-path (`ES`/`LS`/`slack`) graph enrichment, structured course placement explanations, and UI diagnostics formatting.
  - **Constraint & Solver Engine (`constraints_engine/`):**
    1. *Preprocessing (`preprocessor.py`):* Converts dataclasses into a mathematical hypergraph `bundle` $\mathcal{H} = (V, E_{\text{prereq}}, W, O, K, P, d)$.
    2. *Stage-1 Fast Pre-Check (`conflict_analyzer.py`):* $O(N_c N_s + |E|)$ necessary-condition checks prior to CP-SAT.
    3. *CP-SAT Model Construction (`solver.py`, `wrapper.py`, `constraints/`, `objective.py`):* 9-bitmask plug-and-play `ConstraintRegistry` + user pins/exclusions + 3-tier weighted linear objective.
    4. *Stage-2 Fallback Relaxation (`conflict_analyzer.py`, `solver.py`):* Leave-one-out pin diagnosis (Tier P) + 9-tier sequential constraint/bound relaxation.
    5. *Validation & Export (`solution_validator.py`, `exporter.py`, `replacement_*.py`):* Independent witness validator, JSON exporter, and preview-only elective course replacement service.
  - **Data Ingestion Layer (`mvp/`, `prechecks.py`, `Data/`):** Markdown/Excel ETL scripts, 3-state DFS DAG validator, and canonical Python dataclasses.

### Directory Roles
- **`/` (Root):**
  - `web_app.py`: HTTP server entry point and backwards-compatible test wrappers (`solve_academic_plan_for_frontend`, `resolve_academic_horizon`).
  - `run_planner.py`: Main CLI runner (`--showmvp` single-case mode vs. `--showcase` 6-scenario mode).
  - `prechecks.py`: Schema consistency and 3-color DFS prerequisite cycle detector (`validate_input`).
  - `test_all_cn.py`: Subprocess/pytest batch runner testing Cases 2 & 3 across all 9 specializations in `mvp/cn/`.
  - `setup.py`, `pyproject.toml`, `requirements.txt`, `Dockerfile`: Build, dependency, and container definitions.
- **`planner/`:** Web backend service package (`request.py`, `service.py`, `sources.py`, `graph.py`, `explain.py`, `diagnostics.py`, `warmup.py`, `check_offerings.py`).
- **`constraints_engine/`:** Core CP-SAT optimization package (`flags.py`, `preprocessor.py`, `wrapper.py`, `objective.py`, `solver.py`, `conflict_analyzer.py`, `exporter.py`, `config.yaml`, `solution_validator.py`, `replacement_models.py`, `replacement_service.py`, `replacement_apply.py`) and `constraints/` (9 bit-mapped constraint modules, `constraints_senior_exemption.py` lazy helper, and 3 feature-gated `MTD` replacement helpers).
- **`mvp/`:** Domain dataclasses (`schema.py`), curriculum Markdown-to-JSON compiler (`convert_curriculum.py`), runtime JSON-to-object loader (`convert_data.py`), `curriculum_full.md`, `ctdt_test_cn_cntt.json`, `cn/ctdt_cn_*.json` (9 specializations), `ke_hoach_mo_hp.json`, `dependencies.json`, and `equivalent_courses.json`.
- **`frontend/`:** Static web client — `index.html`, `js/` (`main.js`, `api.js`, `guess.js`, `cards.js`, `model.js`, `params.js`, `importer.js`, `reasons.js`, `status.js`, `solving.js`, `gestures.js`, `reveal.js`, `dom.js`, `config.js`, `theme.js`), `js/graph/` (`view.js`, `three-renderer.js`, `layout.js`, `gpu.js`, `warmup.js`, `graph-actions.css`), `themes/` (`bauhaus.css`, `regular.css`), `simple/` (`index.html`, `app.js`, `i18n.js`, `style.css`), `vendor/` (Three.js, Cytoscape).
- **`Data/`:** Generalized Excel-to-JSON ETL script (`parsing_excel_to_json.py`), source spreadsheet (`Ke_hoach_mo_hoc_phan_CLC_TCTA.xlsx`), and generated intermediate JSONs (`ke_hoach_mo_hp.json`, `courses.json`, `courses_from_kehoach.json`, `ke_hoach_theo_khoa_hk.json`).
- **`demo_poc/`:** Early 9-course / 4-term white-box PoC (`main.py`, `solver_engine.py`, `test_solver_fallback.py`) and `archive/` (legacy 183-course K2025 TCTA scripts).
- **`tests/`:** Pytest & unittest suites — `cases/` (`test_case_1..5.json`, `test_cases.py`, `display.py`), `scenarios.py`, `constraint_engine/` (14 engine/property/replacement/oracle test modules), and 6 top-level test modules.
- **`docs/` & `.agents/`:** Equivalence specification (`EQUIVALENT_COURSES_SPEC.md`), polynomial List-Scheduling $\rho$-approximation proofs (`PLANAPPROX.md`), multi-agent governance (`Codex`/`Claude`/`Gemini` roles, `R0`–`R2` gates), specs, reviews, and LaTeX reports.

---

## 3. Data Model (Database / State)

### Core Entities & Relationships
- **`Group` $\leftrightarrow$ `Course` (`mvp/schema.py`, `ctdt_*.json`):**
  - *JSON Level (M:N):* Each curriculum JSON contains `nhom_hoc_phan` with **10 groups totaling 138 required credits**: `DC_LLCT_BB` (14), `DC_KHXH_TC` (2), `DC_TOANTIN_BB` (28), `DC_TC_TOAN` (4), `DC_TC_KHTN` (8), `CSN_BB` (38), `CN_BB` (16), `CN_TC` (8), `CN_TD` (10), `TN_TC` (10). Specialization courses overlap across `CN_BB`, `CN_TC`, and `CN_TD`.
  - *Object Level (N:1 + Matrix M:N):* `convert_data.py` (`unique_by_id=True`) deduplicates `Course` instances on `id` (binding `Course.group` to the **first** group encountered), while `Group.courses` retains all member IDs. `preprocessor.py` reconstructs M:N elective membership in `E_opt[g, i]` and allocates shared courses exclusively to a single group via binary CP-SAT variables `alloc[i][g]` ($\sum_g \text{alloc}_{i,g} \le y_i$) with waterfall priority penalties (`CN_BB`: 0 $\to$ `CN_TC`: 10 $\to$ `CN_TD`: 100).
- **Prerequisite DAG (`mvp/dependencies.json` $\to$ `Course.prerequisites`):**
  - 62 directed edges `{"source": u, "target": v}` ($u$ must complete strictly before $v$'s term). Verified acyclic via `prechecks.py` and `nx.is_directed_acyclic_graph`.
- **Course Offerings (`mvp/ke_hoach_mo_hp.json` $\to$ `Course.terms_offered`):**
  - 140 records across 127 unique courses for cohorts `2023–2026` and term slots `1..3`, stored on `Course` as `List[Tuple[term, cohort]]` and expanded modulo `terms_per_year` into binary availability matrix $O \in \{0,1\}^{N_c \times N_s}$.
- **Equivalence Groups (`mvp/equivalent_courses.json` $\to$ `EquivalentGroup`):**
  - 140 official HCMUS equivalence sets (`EQ_001..EQ_141`, `EQ_013` merged into `EQ_014`). Enforces SOS1 ($\sum_{i \in E_k} y_i \le 1$) and maps passed out-of-catalog legacy codes onto in-catalog representatives (`apply_equivalent_credit_transfer`).
- **Request & Solver Configuration (`PlanRequest` / `SolverConfig`):**
  - Holds credit bounds (`min_credits_per_term`, `max_credits_per_term`), horizon (`max_terms`, `terms_per_year`), transcript state (`completed_courses: {cid: term}`, `failed_courses: {cid: term}`), and user constraints (`pinned_courses: {cid: term}`, `excluded_courses: [cid]`, `term_excluded_courses: {cid: [terms]}`, `included_courses: [cid]`, objective weights `c_ideal, m1, m2, w1, w2`).
- **CP-SAT Decision Variables & Output (`SolverOutput`):**
  - Decision vars: $x_{i,t} \in \{0,1\}$ (course $i$ in term $t$), $y_i \in \{0,1\}$ (course $i$ credited), $\text{is\_active}_t \in \{0,1\}$, $\text{is\_senior}_t \in \{0,1\}$ ($\ge 100$ TC earned prior to $t$), $\text{dev\_term}_t \in \mathbb{Z}_{\ge 0}$.
  - Output hierarchy: `SolverOutput(status, schedule: List[TermSchedule], unselected_courses, error_message, diagnostic_report: DiagnosticReport)` where `TermSchedule` contains `List[ScheduledCourse(course_id, name, credits, group_id)]`.
- **Elective Replacement Snapshot (`constraints_engine/replacement_models.py`):**
  - Immutable `PlanningSnapshot` (versioned by `revision: int` and canonical SHA-256 `compute_data_hash`), `CourseRecord`, `CourseMetadata`, `Policy`, `ReplacementRequest`, and `ReplacementPreview`, persisted in-memory via `InMemoryPlanRepository` with thread-locked Compare-And-Swap (`compare_and_swap`).

### State Management Approach
- **Backend (`planner/service.py`):** Stateless HTTP API backed by two thread-safe in-memory `_LruCache` stores (`_results` size 64 keyed by `(PlanRequest, file_stamp)`; `_inputs_cache` size 16) + `_inflight` `threading.Event` map for single-flight coalescing.
- **Frontend Main App (`frontend/js/main.js`, `api.js`):**
  - **URL Query String as Single Source of Truth:** All solver parameters, pins, exclusions, and imported passed/failed courses live in `window.location.search` (mutated via `history.replaceState`).
  - **Module Controller State:** Plain JS `state` object in `main.js` (`{ data, phase, locked, refreshing, transition, dirty, termsHaveUnselected }`) managing view phases (`categories` | `terms` | `graph`).
  - **3-Tier Client Cache (`api.js`):** 24-entry in-memory `Map` (canonicalized query key) + in-flight `Promise` deduplication + `localStorage` (`ctplanner.lastPlan.v1` for instant boot draft, `ctplanner.solveMs` EMA for progress-bar ETA, `ctplanner.theme` for CSS theme).
- **Frontend Simple App (`frontend/simple/app.js`):** Plain module `state` object mirrored to `localStorage["ctplanner.v1"]` and `localStorage["lang"]` (`vi`/`en`), with automatic reset on invalid restored plans.

---

## 4. Core Workflows

### 1) Interactive Plan Solve & Pin/Exclude Re-Optimization (`GET /api/run`)
- **Request (Client):** Hovering a pin/exclude control for `150ms` fires `prefetchPlan()` (capped at 1 background prefetch). Clicking updates URL params via `preferenceUrl()`; if uncached after `600ms`, `guessPlan()` runs browser-side Kahn topological repair to render a draft schedule while `fetchPlan()` sends `GET /api/run?<canonical_query>`.
- **Process (Server):**
  1. `Handler._handle_run()` parses query params into frozen `PlanRequest` (`BadRequest` $\to$ HTTP `400`) and validates `Horizon` (`1 <= terms <= 120`, `min <= max`).
  2. `service.solve_plan()` checks `_results` LRU cache, joins any identical `_inflight` solve, or acquires one of `MAX_CONCURRENT_SOLVES = 2` semaphore slots.
  3. `load_inputs()` builds a cohort-filtered offering temp file (`cohort_offerings_path`), loads `courses` (`filter_no_offerings=True`) for the solver and `all_courses` (unfiltered) for UI display.
  4. `solve_academic_plan()` builds the hypergraph `bundle`, runs `ConflictAnalysisLayer.pre_check`, constructs the 9-bit CP-SAT model (`mask = "111111111"`) with hard pin/exclude/include constraints and hierarchical objective $\min (M_1 Z_{\text{main}} + M_2 Z_{\text{balance}} + Z_{\text{tie}} + Z_{\text{soft}})$, solves (`15s` cap, `4` workers), and normalizes shared-group labels chronologically (`CN_BB -> CN_TC -> CN_TD`).
  5. `without_rescue_plan()` clears `output.schedule` if `status` is not `OPTIMAL`/`FEASIBLE` (preventing silent display of relaxed plans); `serialize_plan()` computes `CourseGraph` `es`/`ls`/`slack`/`critical` flags, attaches structured `explain_course()` reason codes, and formats `diagnostics`.
- **Response:** Returns HTTP `200` JSON (`status`, `elapsed_ms`, `courses`, `edges`, `timeline`, `limits`, `unselected_courses`, `warnings`, `diagnostics`). Client diffs draft vs. solver terms (`diffTerms`), rejects newly added pins if unmet, and updates DOM / Three.js scene.

### 2) Two-Stage Conflict Analysis & Fallback Relaxation (`ConflictAnalysisLayer`)
- **Stage 1 — Fast Pre-Check (`conflict_analyzer.py:fast_pre_check`):**
  - Executes in $O(N_c N_s + |E|)$ respecting active bitmask flags: validates pin existence/range/completion/offering/SOS1 (`PINNED_COURSE_CONFLICT`), mandatory course exclusions (`EXCLUDED_REQUIRED`), remaining credit capacity $\sum_{t \ge \text{cur}} C_{\max}(t) \ge \text{needed\_credits}$ (`CAPACITY_OVERFLOW`), single-term mandatory offering overload (`OFFERING_CONFLICT`), and mandatory DAG critical-path length vs. remaining terms (`HORIZON_TOO_SHORT`).
  - Skips base CP-SAT solve immediately (`solver_skipped=True`) and either returns the pre-check report or (when `auto_fallback=True`) jumps straight to Stage 2 rescue.
- **Stage 2 — Post-Solve Sequential Relaxation (`diagnose` $\to$ `diagnose_and_relax`):**
  - **Tier P (`_diagnose_pinned_courses`):** Solves without pins; if feasible, runs leave-one-out unpinning to pinpoint conflicting pins and produce a rescue plan preserving valid pins.
  - **Tiers 0–9 (`diagnose_and_relax`):** Sequentially trials relaxations from least to most intrusive (requiring `_is_rescue` $>0$ newly scheduled credits): Tier 0 (arithmetic $C_{\max}$ or $N_s$ floor) $\to$ Tier 1 (drop Bit 7 `CONTIGUOUS_STUDY`) $\to$ Tier 2 (drop Bit 6 `CREDIT_MILESTONES`) $\to$ Tier 3 (raise $C_{\max}$ by $+2..+8$, drop $C_{\min}\to 0$, or drop Bit 2) $\to$ Tier 4 (extend $N_s$ by $+1..+5$) $\to$ Tier 4B (combined horizon extension + credit floor/ceiling change) $\to$ Tier 5 (drop Bit 1 `OFFERING_SCHEDULE`) $\to$ Tier 6 (drop Bit 5 `MUTUALLY_EXCLUSIVE`) $\to$ Tier 7 (drop Bit 3 `PREREQUISITE_DAG`) $\to$ Tier 8 (drop Bit 4 `CURRICULUM_REQUIREMENTS`) $\to$ Tier 9 ($C_{\max}+4$ & drop Bit 1).
  - **Option Verification (`_explain_for_user`):** Sweeps candidate `(terms, max_credits, min_credits)` adjustments via CP-SAT to attach up to 3 verified one-click `user_options` to `DiagnosticReport`.

### 3) Student Transcript / HCMUS Portal Import & Failed-Course Retake Flow
- **Request:** User either clicks the **HCMUS Portal Bookmarklet** (`importer.js:buildBookmarkletHref`, which executes an authenticated `POST` on `new-portal3.hcmus.edu.vn/SinhVien.aspx?pid=211` with `--Tất cả--`, scrapes `#tbDiemThiGK`, and opens `/#imported=<json>`) or uploads a `.csv`/`.json` transcript file.
- **Process:** `parseStudiedData()` resolves course IDs/Vietnamese-normalized names against catalog courses, assigns 1-based chronological term indices, separates passing (`>= 5.0` / `"Đạt"` / `"Miễn"`) vs. failing (`< 5.0` / `"rớt"` / `"cấm thi"`) attempts (passing overrides prior failure), writes `completed` and `failed` to URL query params, and calls `/api/run`.
- **Solver Semantics:** Passed courses get $P_i = 1$ (pinned to historical term, counted toward group targets and the 110-TC milestone). Failed courses get $F_i = 1, P_i = 0$: **prior attempt unlocks downstream prerequisites** (`_prereq_satisfied_in_past`), **does not count toward graduation credits or the 110-TC milestone**, and requires scheduling a future retake (`retake_failed`).

### Authentication & Authorization (Auth)
- **No Auth / Public Stateless Access:** Zero authentication, user accounts, sessions, tokens, RBAC, CORS headers, or per-client rate limiting on `web_app.py` or `/api/run`.
- **Active Security Boundaries:**
  - Static path-traversal guard: `candidate.resolve().is_relative_to(FRONTEND_DIR)` in `web_app.py`.
  - Stack-trace redaction: HTTP `500` returns generic `"Internal error while building the plan."` unless `PLANNER_DEBUG=1`.
  - Resource exhaustion caps: `MAX_TERMS = 120`, `time_limit_seconds = 15.0`, `BoundedSemaphore(MAX_CONCURRENT_SOLVES = 2)`.
  - XSS mitigation: DOM built via `document.createElement` + `textContent` (`el()` helper). Portal credentials never touch the planner server (bookmarklet executes inside the student's authenticated portal tab and passes only course/grade rows in URL hash `#imported=`).

---

## 5. Conventions & Technical Debt

### Naming & Indexing Conventions
- **Python:** `snake_case` functions/modules, `PascalCase` dataclasses/enums (`PlanRequest`, `SolverConfig`, `ConstraintBit`, `DiagnosticReport`), `UPPER_SNAKE_CASE` constants. Inside `constraints_engine/`, mathematical uppercase symbols are standard (`W`, `O`, `M_must`, `E_opt`, `REQ`, `P`, `F`, `G`, `d`, `Nc`, `Ns`, `Ng`; CP-SAT vars `x_{i}_{t}`, `y_{i}`, `is_active_{t}`, `is_senior_{t}`, `dev_term_{t}`).
- **JavaScript & CSS:** `camelCase` functions/variables, `PascalCase` classes (`GraphView`, `ThreeGraphRenderer`, `Revealer`), `UPPER_SNAKE_CASE` frozen config maps, `kebab-case` CSS classes.
- **JSON Schema Language Split:** Vietnamese `snake_case` in raw curriculum files (`nhom_hoc_phan`, `ma_hoc_phan`, `so_tin_chi_yeu_cau`) and CLI export (`lo_trinh_theo_hoc_ky`, `danh_sach_mon`), vs. English `snake_case` in `ke_hoach_mo_hp.json`, `dependencies.json`, `equivalent_courses.json`, `test_case_*.json`, and `/api/run`.
- **API Endpoints:** Single GET endpoint `GET /api/run` accepting compact/aliased query params (`major`/`cn`, `tpy`/`terms_per_year`, `min`, `max`, `pin`, `exclude`/`term_exclude`, `include`, `completed`/`passed`, `failed`, `fast_track`/`fasttrack`, `fallback`, `c_ideal`, `m1`, `m2`, `w1`, `w2`). *(Note: `.agents/specifications/api_contract.md` drafts `POST /api/v1/planner/solve`, which is unimplemented.)*
- **0-Based vs. 1-Based Term Boundary:** Strictly **0-based** (`0 .. Ns-1`) inside `constraints_engine/` (`preprocessor.py`, `solver.py`, `replacement_*.py`, `solution_validator.py`) vs. **1-based** (`1 .. Ns`) across CLI, `SolverConfig.pinned_courses`, `TermSchedule.term`, `/api/run`, and Frontend.

### Hardcoded Values, Incomplete Features & Potential Logic Bugs

#### High-Risk Logic & Modeling Bugs
- **`filter_no_offerings=True` Silently Drops Mandatory Specialization Courses:** Both `run_planner.py` and `planner/service.py` strip courses lacking entries in `ke_hoach_mo_hp.json` from `courses` and `Group.courses`. This silently deletes `CN_BB` courses in **KHMT** (`CSC18101..18104`), **CNGT** (`CSC14007`, `CSC15009`, `CSC15109`), and **ATTT** (`CSC15109`), and can shrink elective pools until `total_group_credits <= REQ[g]` in `build_curriculum_matrices()`, flipping elective groups into mandatory (`M_must = 1`).
- **Over-Broad Past-Debt Forcing on Electives (`detect_past_debt_courses` + Bit 8):** `preprocessor.py:detect_past_debt_courses` (lines 540–576) scans **all** courses (including optional electives) and marks any uncompleted course with `earliest_base_term < current_term` into `debt_schedule`, which `constraints_cohort_schedule.py` (line 60) then forces to be taken (`sum(x[c_idx, 0..target_t]) == 1`) unless explicitly excluded.
- **Missing No-Past Invariant When Bit 8 Is Off (`_diagnose_pinned_courses` Bug):** `constraints_uniqueness.py` (Bit 0) does not forbid $P_i=0$ at $t < \text{current\_term}$, while `constraints_credit_load.py` (Bit 2) exempts $t < \text{current\_term}$ from $C_{\max}$. Although `diagnose_and_relax` ORs in `ConstraintBit.COHORT_SCHEDULE`, `conflict_analyzer.py:_diagnose_pinned_courses` (line 933) solves with `ConstraintBit.ALL_STRICT` (`255`, **Bit 8 off**), allowing pin-diagnosis trials for mid-degree students (`current_term > 0`) to pack future courses into past terms with uncapped credits. Similarly, `flags.py` presets `WITHOUT_*` (`253`, `251`, `247`, `239`) are 8-bit and strip Bit 8.
- **Bit 7 (`CONTIGUOUS_STUDY`) Silently Depends on Bit 2 (`CREDIT_LOAD_LIMITS`):** `constraints_continuity.py` returns early if `data["is_active"]` is empty, and `is_active` is only allocated inside `constraints_credit_load.py`. Enabling Bit 7 without Bit 2 adds zero constraints while still reporting `BIT_7: CONTIGUOUS_STUDY` in `applied_rules`.
- **Unreachable Tier-2 Milestone Relaxation in `diagnose_and_relax`:** `solver.py` line 879 gates Tier 2 on `if options.get("milestones"):` instead of checking `bundle["milestones"]` (populated automatically for `TN_TC >= 110` TC by `build_graduation_milestones()`), so Tier 2 never runs under normal calls.
- **Worst-Case Fallback Latency (~225s) & Timeout Misclassification:** Base solve (`15s`) + `ConflictAnalysisLayer` (`6s` per trial across $1+k$ pin trials + ~10 relaxation tiers + up to ~24 `_explain_for_user` option sweeps) can block a solve slot for ~3.5 minutes on hard infeasible inputs; any 6s trial hitting `UNKNOWN` is treated as unrescued (`_is_rescue == False`), risking misclassified root causes.
- **Weak Test Assertions on Overlapping Groups (`CN_TD` Superset):** `test_mvp_solution.py` and `test_mvp_basic_roadmap_ktpm.py` check `sum(credits for cid in set(group.courses) & scheduled_set) >= group.credits_target`, which trivially passes `CN_TD` (10 TC) whenever `CN_BB` (16 TC) + `CN_TC` (8 TC) = 24 TC are scheduled because `CN_TD.courses` is a superset of `CN_BB | CN_TC`.

#### Data & Curriculum Generator Footguns
- **`mvp/convert_curriculum.py` Default Flag Destroys `TN_TC`:** `--include-graduation` defaults to `False` (producing 9 groups / 128 TC), whereas all committed `mvp/cn/ctdt_cn_*.json` files contain 10 groups / 138 TC (`TN_TC` included). Re-running `convert_curriculum.py` without `--include-graduation` silently strips `TN_TC` and breaks tests.
- **`CN_TC` & `CN_TD` Divergences in `convert_curriculum.py`:** Docstrings state `CN_TC` includes excess `CN_BB` courses, but `build_major_curriculum` omits `courses_bb` from `CN_TC` (so `mvp/cn/ctdt_cn_cntt.json` has 28 `CN_TC` courses vs. 45 in `ctdt_test_cn_cntt.json`). `CN_TD` also drops cross-major electives, `7.2.2.9.3` table courses, and `7.2.3` graduation courses, while injecting unoffered `CSC10102` and hardcoding `CSC10204` as `12 TC` (2 TC overcharge in 8/9 specializations).
- **`mvp/equivalent_courses.json` Overlaps, Stale Credits & Missing Web Wiring:** Legacy code `CTT005` is duplicated in `EQ_014` and `EQ_015` (and `CSC15001` in `EQ_052` and `EQ_114`), K2023 credit metadata (`3 TC` for `MTH00005..00008`) lags K2025 (`4 TC`), 1-to-many equivalences (`BAA00001`, `CSC00004`) are unmodeled, and **`planner/service.py:build_config` never loads `equivalent_courses.json`** (equivalence transfer is inactive on `/api/run`).
- **Fragile Tuple-Order Property in `mvp/schema.py`:** `Course.start_cohort` and `Course.terms` compute `max(p[0], p[1])` and `min(p[0], p[1])` assuming `term < cohort`; if offerings are empty on `TN_TC`, `_oldest = 0` produces `(term, 0)` and swaps term with cohort.

#### Hardcoded Constants, Dead Code & Incomplete Integrations
- **Dormant `config.yaml` & Magic Numbers:** `constraints_engine/config.yaml` is never read at runtime. Hardcoded constants include `GRADUATION_GROUP_ID = "TN_TC"`, `GRADUATION_MIN_CREDITS = 110` (`preprocessor.py`), `senior_credit_threshold = 100` (`constraints_senior_exemption.py`), reference year `2026` (`preprocessor.py` lines 215, 380, 408), `c_credits = 3` for unknown completed courses (`preprocessor.py` line 907), `"118 TC"` banner in `tests/scenarios.py` line 80 (actual target is `138 TC`), and `"Môn học ngoài CTĐT (Kỹ năng mềm)"` in `tests/cases/display.py`.
- **Unwired Server Warm-Up (`planner/warmup.py`):** `warmup.start()` is implemented to pre-solve default/neighbor requests on a background daemon thread, **but `web_app.py` never imports or calls it**.
- **Unintegrated Elective Replacement Subsystem (`MTD-01..07`):** `replacement_models.py`, `replacement_service.py`, `replacement_apply.py`, and `solution_validator.py` are marked `PROPOSED / PENDING_REVIEW`, have no CLI or `/api/run` endpoint, rely on synthetic `CourseMetadata`, reject `min_credits_per_term > 0` and mask bits `6..9` (`SUPPORTED_MASK_BITS = 0b111111`), and set `terms_per_year=max(horizon, 1)` in `build_clean_bundle`.
- **Simple Frontend Drops Failed Courses:** `frontend/simple/app.js` (lines 336–344) imports `r.completedMap` from CSV/JSON files and discards `r.failedMap` (retake tracking only works in the main UI).
- **Orphaned & Broken Legacy Frontend Code:** `frontend/app.js`, `frontend/styles.css`, `frontend/vendor/cytoscape.min.js`, `frontend/js/graph/floating.js`, and `frontend/js/graph/style.js` are unused Cytoscape-era files. `layoutCategories()` in `frontend/js/graph/layout.js` (lines 32–78) references undeclared identifiers (`block.radius`, `titleMargin`, `gap`, `groups`, `positions`, `bounds`) and throws `ReferenceError` if invoked (superseded by `layoutCategoriesFlow`).
- **Packaging, CLI & Documentation Drift:**
  - `run_planner.py` and `planner/service.py` import runtime code (`get_test_case`, `print_schedule`, `print_group_credit_summary`) from `tests/`, which `setup.py` excludes from packaged wheels; `run_scenario_1` also overwrites `lo_trinh_tot_nghiep.json` in the working directory as a side effect.
  - `--cohort-strict` in `run_planner.py` uses `action="store_true", default=True` (cannot be disabled directly without `--fast-track`).
  - `SolverConfig.completed_courses` is typed `List[str]` in `mvp/schema.py` despite callers passing `Dict[str, int]`.
  - Documentation drift: `CONSTRAINTS_ARCHITECTURE.md` and `.agents/Usage/*.tex` swap Bit 6 (`CREDIT_MILESTONES`) and Bit 7 (`CONTIGUOUS_STUDY`) relative to `flags.py`, reference nonexistent Python `objective_profile` presets (`FAST_TRACK`, `LIGHT_LOAD`), and `.agents/specifications/constraint_model.md` lists a 10th bit (`Bit 9: TIME_CONFLICTS`) that does not exist in `flags.py` or `constraints_engine/constraints/`.
