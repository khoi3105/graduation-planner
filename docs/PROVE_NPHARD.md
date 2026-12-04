# NP-Hardness Proof & Algorithm Selection Analysis (`RCPSP-SMTW` / CP-SAT)

> **Scope:** Theoretical complexity analysis for the Personalized Graduation Planner (**RCPSP-SMTW** — *Resource-Constrained Project Scheduling Problem with Selection and Modulo Time Windows*) solved via **Google OR-Tools CP-SAT**.

---

## 1. Executive Framing: What Are We Actually Proving?

Before constructing the reduction, we separate two closely related complexity claims so the mathematical argument is airtight:

1. **The Domain Problem (`RCPSP-SMTW`, modeled in `constraints_engine/`):**  
   We prove that our **Graduation Planning Problem** itself is **Strongly NP-hard** — both its decision version (**RCPSP-SMTW-DEC**) and its optimization version (**RCPSP-SMTW-OPT**).
   - *Main proof:* Polynomial-time Karp reduction from **Bin Packing** onto the minimal 3-bit core **`{Bit 0, Bit 2, Bit 4}`** ($\text{BIN-PACKING} \le_p \text{RCPSP-SMTW-DEC}$), immediately carrying over to `RCPSP-SMTW-OPT`.
   - *Optional defense strengthening (Appendix A):* Even with unit credits ($W_i = 1$), **Bit 3 (`PREREQUISITE_DAG`)** and **Bits 4–5 (Elective Selection + SOS1)** independently keep the problem NP-hard.
2. **The Solver Paradigm (`CP-SAT` — Constraint Programming + Satisfiability):**  
   A CP-SAT model solves conjunctions of Boolean/integer linear constraints and reified implications over finite domains. Its general feasibility and optimization problems are **NP-hard** directly by trivial reduction from **3-SAT**: each clause $(l_1 \lor l_2 \lor l_3)$ maps to $l_1 + l_2 + l_3 \ge 1$ with Boolean variables $v \in \{0, 1\}$ and negated literal $\bar{v} = 1 - v$.

**Why this matters for our architecture:**  
Proving that *our graduation planning problem* is NP-hard establishes that **no polynomial-time exact algorithm can exist unless $\mathbf{P} = \mathbf{NP}$**. Therefore, adopting an exact combinatorial solver (**OR-Tools CP-SAT**) is not over-engineering — it is mathematically necessary to guarantee feasible, optimal roadmaps and sound infeasibility diagnostics (`ConflictAnalysisLayer`).

```mermaid
flowchart LR
    BP["Bin Packing (Strongly NP-Hard)"] -->|"Main Karp Reduction via Bits {0, 2, 4} (Section 3)"| PROB["Graduation Planner: RCPSP-SMTW (Strongly NP-Hard)"]
    ULL["Unit Scheduling with Precedence"] -.->|"Optional Q&A: even if W_i = 1 (Appendix A)"| PROB
    SAT["3-SAT"] -->|"Clause -> Linear Inequality"| CPSAT["CP-SAT General Model (NP-Hard)"]
    PROB -->|"Modeled declaratively in constraints_engine/"| CPSAT
    PROB -.->|"Extra constraints break 1-to-1 Bin Packing fit"| NOALG["Algorithm Selection Dashboard (Section 4)"]
```

---

## 2. Formal Problem Formulation (`RCPSP-SMTW`)

Matching `constraints_engine/preprocessor.py`, `constraints_engine/flags.py`, and `constraints_engine/objective.py`, an instance $\mathcal{I}$ consists of:

- **Courses:** $V = \{1, \dots, N_c\}$ with positive integer credits $W_i \in \mathbb{Z}_{>0}$, historical pass/fail flags $P_i, F_i \in \{0, 1\}$.
- **Semesters (Horizon):** $T = \{0, 1, \dots, N_s - 1\}$ with `terms_per_year` $p \in \{2, 3\}$ and current term index $t_{\text{cur}} \in \{0, \dots, N_s\}$.
- **Curriculum Groups:** $G = \{1, \dots, N_g\}$ with mandatory indicator $M_{\text{must}}[g, i] \in \{0, 1\}$, elective eligibility $E_{\text{opt}}[g, i] \in \{0, 1\}$, and credit targets $\text{REQ}_g \in \mathbb{Z}_{\ge 0}$.
- **Structural Relations:**
  - Periodic offering matrix $O \in \{0, 1\}^{N_c \times N_s}$ and forced offering matrix $O_{\text{must}} \in \{0, 1\}^{N_c \times N_s}$.
  - Acyclic prerequisite DAG $E_{\text{prereq}} \subseteq V \times V$.
  - Mutually exclusive / equivalent sets $\mathcal{E} = \{E_1, \dots, E_r\}$ (SOS1).
  - Credit milestones $\mathcal{M} = \{(v, \tau_v)\}$ (e.g., $\tau_v = 110$ credits prior to graduation capstone `TN_TC`).
  - Term credit bounds $C_{\min}, C_{\max} \in \mathbb{Z}_{\ge 0}$ (with optional senior exemption $\ge 100$ TC lowering $C_{\min}$ to $1$).
- **Decision Variables:**
  - $x_{i,t} \in \{0, 1\}$: course $i$ is scheduled in semester $t$.
  - $y_i \in \{0, 1\}$: course $i$ is selected/credited in the student's roadmap.
  - $\text{alloc}_{i,g} \in \{0, 1\}$: course $i$'s credits are allocated exclusively to group $g$ ($\sum_g \text{alloc}_{i,g} \le y_i$).
  - $\text{is\_active}_t \in \{0, 1\}$: semester $t$ has at least one scheduled course.

### Active Constraint Families (`ConstraintBit` Bits 0–8)

| Bit | Module (`constraints_engine/constraints/`) | Mathematical Form |
|---|---|---|
| **Bit 0 (Core)** | `PASS_AND_UNIQUENESS` | $P_i = 1 \Rightarrow y_i = 1$; $P_i = 0 \Rightarrow \sum_{t=0}^{N_s - 1} x_{i,t} = y_i$ |
| **Bit 1** | `OFFERING_SCHEDULE` | $O_{\text{must}}[i,t] \le x_{i,t} \le O_{i,t}$ (for $P_i = 0$) |
| **Bit 2 (Core)** | `CREDIT_LOAD_LIMITS` | $C_{\min}(t)\,\text{is\_active}_t \le \sum_i W_i x_{i,t} \le C_{\max}\,\text{is\_active}_t$ |
| **Bit 3** | `PREREQUISITE_DAG` | $\forall (u,v) \in E_{\text{prereq}}$ (if $P_u = F_u = 0$): $y_u \ge y_v$ and $x_{v,t} \le \sum_{k < t} x_{u,k}$ |
| **Bit 4 (Core)** | `CURRICULUM_REQUIREMENTS` | $M_{\text{must}}[g,i] = 1 \Rightarrow y_i = 1$; $\sum_i W_i\,\text{alloc}_{i,g} \ge \text{REQ}_g$ |
| **Bit 5** | `MUTUALLY_EXCLUSIVE` | $\forall E_k \in \mathcal{E}: \sum_{i \in E_k} y_i \le 1$ |
| **Bit 6** | `CREDIT_MILESTONES` | $\forall (v, \tau_v) \in \mathcal{M}: x_{v,t} = 1 \Rightarrow \sum_{i}\sum_{k < t} W_i x_{i,k} \ge \tau_v$ |
| **Bit 7** | `CONTIGUOUS_STUDY` | $\text{is\_active}_t \le \text{is\_active}_{t-1}$ (prefix of active terms) |
| **Bit 8** | `COHORT_SCHEDULE` | $x_{i,t} = 0$ for $P_i=0, t < t_{\text{cur}}$; debt deadlines $\sum_{t \le \text{target}_i} x_{i,t} = 1$ |

### Decision vs. Optimization Problem

- **Decision Version ($\text{RCPSP-SMTW-DEC}$):**  
  *Given an instance $\mathcal{I}$ with fixed horizon $N_s$, does there exist a feasible assignment $(x, y, \text{alloc}, \text{is\_active})$ satisfying Bits 0–8?*
- **Optimization Version ($\text{RCPSP-SMTW-OPT}$):**  
  *Find a feasible assignment minimizing the hierarchical objective $Z = M_1 Z_{\text{main}} + M_2 Z_{\text{balance}} + Z_{\text{tie}} + Z_{\text{soft}}$ (equivalently, minimizing graduation makespan $T_{\text{finish}} = \max\{t + 1 : \exists i,\, x_{i,t} = 1\}$ in Tier 1).*

---

## 3. Main Proof: Strong NP-Hardness via Bin Packing (Bits `{0, 2, 4}` Core)

### Theorem 1
**$\text{RCPSP-SMTW-DEC}$ is Strongly NP-complete, and $\text{RCPSP-SMTW-OPT}$ is Strongly NP-hard.**

### Proof

#### Step 1: Known Source Problem — Decision Bin Packing
We reduce from the **Decision Bin Packing** problem ($\text{BIN-PACKING}$), proven **Strongly NP-hard** by Garey & Johnson (1979, Problem `[SR1]`, via reduction from **3-Partition**):

- **Input:** $n$ items with positive integer sizes $s_1, s_2, \dots, s_n \in \mathbb{Z}_{>0}$, bin capacity $B \in \mathbb{Z}_{>0}$ (with $s_i \le B\;\forall i$), and target number of bins $K \in \mathbb{Z}_{>0}$ (without loss of generality $1 \le K \le n$, since $K \ge n$ is trivially YES).
- **Question:** Does there exist a partition of $\{1, \dots, n\}$ into at most $K$ bins $U_0, U_1, \dots, U_{K-1}$ such that $\sum_{i \in U_t} s_i \le B$ for every $t \in \{0, \dots, K-1\}$?

#### Step 2: Polynomial-Time 1-to-1 Mapping onto Bits `{0, 2, 4}` (`mask = 0b000010101`)
Given any $\text{BIN-PACKING}$ instance $(s_1, \dots, s_n; B; K)$, construct an instance $\mathcal{I}$ of $\text{RCPSP-SMTW-DEC}$ in $O(nK) = O(n^2)$ time by restricting to the 3-bit core **`{Bit 0, Bit 2, Bit 4}`**:

| Bin Packing Component | Mapped `RCPSP-SMTW` Parameter | Active Bit & Resulting Equation |
|---|---|---|
| $n$ items, sizes $s_i$ | $N_c = n$ courses, credits $W_i = s_i$ | Weights preserved unchanged (preserves *strong* hardness) |
| $K$ bins | Horizon $N_s = K$ semesters ($t \in \{0, \dots, K-1\}$) | Bin index $t \leftrightarrow$ semester index $t$ |
| Pack **all** $n$ items | Single group $g_0$, $M_{\text{must}}[g_0, i] = 1\;\forall i$, $\text{REQ}_{g_0} = \sum_{i=1}^n s_i$ | **Bit 4:** $y_i = 1\;\forall i \in \{1, \dots, n\}$ |
| Each item in **1** bin | $P_i = 0, F_i = 0\;\forall i$ | **Bit 0:** $\sum_{t=0}^{K-1} x_{i,t} = y_i = 1\;\forall i$ |
| Bin capacity $B$ | $C_{\max} = B$, $C_{\min} = 0$, `enable_senior_exemption = False` | **Bit 2:** $\sum_{i=1}^n s_i x_{i,t} \le B\;\forall t \in \{0, \dots, K-1\}$ |

*(The remaining bits `{1, 3, 5, 6, 7, 8}` receive neutral inputs: $O_{i,t} = 1, O_{\text{must}}[i,t] = 0, E_{\text{prereq}} = \emptyset, \mathcal{E} = \emptyset, \mathcal{M} = \emptyset, t_{\text{cur}} = 0$.)*

#### Step 3: Equivalence, Full-Model Embedding, and `DEC` $\implies$ `OPT`
1. **3-Bit Core ($\text{BIN-PACKING} \iff \mathcal{I}$ on Bits `{0, 2, 4}`):**  
   Under the bijection $x_{i,t} = 1 \iff i \in U_t$, Bits **4**, **0**, and **2** match the definition of Bin Packing **equation-for-equation**: every item is packed ($y_i = 1$), into a single bin ($\sum_t x_{i,t} = 1$), with bin load $\sum_i s_i x_{i,t} \le B$. Thus $\mathcal{I}$ is feasible on `{Bit 0, Bit 2, Bit 4}` iff $(s, B, K)$ has a valid $K$-bin packing $\implies$ `{Bit 0, Bit 2, Bit 4}`-DEC is **Strongly NP-hard**.
2. **Full 9-Bit Model (`mask = 511`):**  
   On the neutral inputs above, Bits `1, 3, 5, 6, 8` are vacuously satisfied for every assignment, and **Bit 7 (`CONTIGUOUS_STUDY`)** is satisfied without loss of generality by left-compacting any non-empty bins into indices $0, \dots, k-1$. Hence the `{Bit 0, Bit 2, Bit 4}` core embeds as a strict special case of full `RCPSP-SMTW-DEC`, so full **`RCPSP-SMTW-DEC` is Strongly NP-hard**.
3. **`DEC` $\implies$ `OPT`:**  
   Any algorithm solving **`RCPSP-SMTW-OPT`** finds the minimum active semesters $T^*_{\text{finish}}$, which immediately decides $\text{BIN-PACKING}(s, B, K)$ via checking $T^*_{\text{finish}} \le K$. Therefore, **`RCPSP-SMTW-OPT` is Strongly NP-hard** (inheriting Bin Packing's $< \frac{3}{2}$ inapproximability unless $\mathbf{P} = \mathbf{NP}$).
4. **Numbers stay polynomial, so the reduction preserves *strong* hardness.** The Karp reduction above is not just polynomial in the *count* of items ($O(nK)$ gates and variables) — every numeric parameter it introduces ($W_i := s_i$, $C_{\max} := B$, $N_s := K$, $\text{REQ}_{g_0} := \sum_i s_i$) is copied directly from the Bin Packing instance, so no value grows beyond what was already written in binary in the input. A reduction loses strong-hardness only if it must blow up magnitudes (e.g., squaring a bound) to make a weakly-hard source problem fit; this construction does neither, so the Strongly-NP-hard status of $\text{BIN-PACKING}$ (which remains hard even when $B$ and all $s_i$ are polynomially bounded in $n$) transfers unchanged to $\text{RCPSP-SMTW-DEC}$.
5. **Membership in NP (closing NP-completeness):**  
   A certificate $(x, y, \text{alloc}, \text{is\_active}, \text{is\_senior})$ has size $O(N_c N_s + N_c N_g)$, and `constraints_engine/solution_validator.py` already implements a deterministic verifier that checks every constraint in Bits 0–8 against it in $O\big((N_c + |E_{\text{prereq}}| + |\mathcal{M}| N_c) N_s + N_g N_c\big)$ time — polynomial in the instance size. Hence $\text{RCPSP-SMTW-DEC} \in \mathbf{NP}$. Combined with Strong NP-hardness (points 1–4), $\text{RCPSP-SMTW-DEC}$ is **Strongly NP-complete**. $\blacksquare$

---

## 4. Algorithm Selection Dashboard: Why Not Classical Algorithms?

Section 3 embeds $\text{Bin Packing} \subseteq \text{RCPSP-SMTW}$ via `{Bit 0, Bit 2, Bit 4}` to establish NP-hardness, **not** the reverse ($\text{RCPSP-SMTW} \not\subseteq \text{Bin Packing}$). The remaining active rules — periodic offerings (`Bit 1`), conditional load floor $C_{\min}$ + senior exemption (`Bit 2`), DAG precedence (`Bit 3`), exclusive overlapping elective allocation (`Bit 4`), SOS1 exclusions (`Bit 5`), 110-TC milestone (`Bit 6`), contiguous terms (`Bit 7`), transcript history/pins (`Bit 8`), plus multi-tier optimization and `INFEASIBLE` diagnostics — break any 1-to-1 reduction back to classical algorithms.

> **Note on what "NP-hard" does and doesn't rule out:** NP-hardness alone does not disqualify a polynomial heuristic — a greedy or DP method can still run fast and return good-enough answers on most real instances despite worst-case exponential blowup elsewhere (CP-SAT itself is proof of this; see Section 5). The **Time Complexity** column below is background, not the verdict. The actual disqualifier for each row is the **Primary Failure / Mismatch** and **Proves `INFEASIBLE`?** columns: a candidate is rejected only when it either cannot represent a required constraint (DAG, SOS1, $O_{i,t}$, milestones, indivisible credits) or cannot soundly prove infeasibility — which `ConflictAnalysisLayer` depends on. Dynamic Programming and State-Space Search are the one exception where complexity *is* the direct failure, because their state space provably blows up ($2^{127}$ subsets) even on this instance's modest size, independent of any feature mismatch.

| Algorithm / Paradigm | Time Complexity | Primary Failure / Mismatch with `RCPSP-SMTW` | Proves `INFEASIBLE`? | Role / Verdict |
|---|---|---|---|---|
| **Bin Packing Heuristics** (FFD / BFD / APTAS) | $O(n \log n)$ | Ignores DAG order, periodic offerings $O_{i,t}$, elective selection/`alloc`/SOS1, $C_{\min}$ floors, and 110-TC milestones. | **No** | **Rejected** (solves only ceiling-only subsets) |
| **Graph Scheduling** (Kahn / PERT-CPM / Hu / Coffman–Graham) | $O(V + E)$ to $O(V^2)$ | PERT ignores $C_{\max}$; Hu & Coffman–Graham assume $W_i = 1$, no $C_{\min}$, no offerings $O_{i,t}$, and no elective choice. | Partial (cycles only) | **Helper only** (`graph.py`, `prechecks.py`, `guess.js`) |
| **Greedy Priority / List Scheduling** | $O(N_c N_s \log N_c)$ | Myopic early picks break $C_{\min}$, miss once-per-year offerings, or miss 110-TC milestones; fixed-$N_s$ feasibility is itself NP-complete (Theorem 1), so no polynomial greedy can carry a worst-case correctness guarantee. | **No** (cannot separate bad greedy pick from impossible instance) | **UI Draft / Relaxed Fallback only** (`guess.js`) |
| **Dynamic Programming** (Bitmask / Knapsack DP) | $O(2^{N_c} \cdot \dots)$ | Must track completed subsets for DAG + SOS1 + milestones $\implies 2^{127} \approx 1.7 \times 10^{38}$ state blowup on *this instance's own size* (not just worst-case asymptotics); Strong NP-hardness (Thm. 1) further rules out any pseudo-polynomial DP keyed on credit magnitudes. | Yes | **Infeasible** (exponential state explosion) |
| **State-Space Search** (Dijkstra / A* / BFS / DFS) | Exponential ($(N_s+1)^{N_c}$) | Massive per-term subset branching ($\binom{N_{\text{avail}}}{k}$) with zero nogood learning; thrashes across symmetric semesters. | Yes | **Too slow** (memory & search blowup) |
| **Naive CSP Backtracking** (AC-3 without CDCL) | Exponential | Chronological backtracking without CDCL or LP bounds re-enumerates millions of mid-degree combinations before undoing bad Term 1 electives. | Yes | **Too slow** (no conflict learning) |
| **LP Relaxation + Rounding** (Simplex / Interior-Point) | Poly + NP-hard rounding | Produces meaningless fractional courses ($0.45$ Data Structures); rounding breaks coupled $C_{\max}/C_{\min}$, SOS1, $O_{i,t}$, and 110-TC constraints. | **No** | **Invalid** (non-integral + NP-hard rounding) |
| **Pure SAT** (DPLL / CDCL on CNF — MiniSat / Kissat) | Exponential | No native integers/objective; encoding weighted credit sums ($\sum W_i x_{i,t} \le C_{\max}$, $\ge 110$ TC) and workload balance into CNF blows up clauses. | Yes | **Poor** (loses LP/linear propagation) |
| **Pure MILP** (Open-source CBC / GLPK) | Exponential | Translating conditional reifications (`is_active`, `is_senior`, milestones, `alloc`, SOS1) requires weak Big-M linearizations with large LP gaps. | Yes | **Sub-optimal** (weak Big-M bounds vs. CP-SAT) |
| **Metaheuristics** (GA / SA / ACO / Tabu Search) | Configurable | Non-deterministic, fragile repair on DAG+offering+milestone feasibility, and **never proves `INFEASIBLE`** — breaking `ConflictAnalysisLayer`. | **No** (**Deal-breaker**) | **Disqualified** (breaks Tier-P & fallback diagnostics) |
| **Network Flow / Bipartite Matching** | $O(VE \log V)$ | Flow splits indivisible course credits ($W_i \in \{2,3,4,10\}$) and cannot express DAG order, $C_{\min}$ floors, SOS1, or cumulative milestones. | Partial | **Invalid** (cannot model discrete/DAG coupling) |
| **OR-Tools CP-SAT (Chosen)** | Exp worst-case; **~0.1s typical** | Native `OnlyEnforceIf` reifications, CDCL nogood learning + CP propagation + LP cutting planes + LNS; handles all 9 constraint bits cleanly. | **Yes (`INFEASIBLE`)** | **Chosen Core Solver** |

---

## 5. Why CP-SAT Succeeds Practically Despite Worst-Case NP-Hardness

1. **Lazy Clause Generation (Hybrid Architecture):**  
   OR-Tools CP-SAT fuses **four** engines inside a parallel portfolio (`num_workers = 4`):
   - **SAT CDCL Engine:** Learns conflict clauses across terms so dead-ends in Term 9 immediately prune doomed elective combinations in Term 1.
   - **CP Domain Propagation:** Propagates `OnlyEnforceIf` (`is_active`, `is_senior`, `milestones`) directly without weak Big-M relaxations.
   - **LP Relaxation & Cutting Planes:** Handles linear credit sums ($\sum W_i x_{i,t} \le C_{\max}$, $\sum W_i \text{alloc}_{i,g} \ge \text{REQ}_g$) and workload balance (`dev_term_t`) tightly.
   - **Large Neighborhood Search (LNS):** Quickly improves incumbent schedules toward `OPTIMAL`.
2. **Real University Instance Scale:**  
   While worst-case complexity is exponential in $N_c \cdot N_s$, HCMUS IT curricula have structured sparsity ($N_c \approx 80\text{–}127$, $N_s \approx 8\text{–}12$, sparse 62-edge DAG, sparse offering matrix $O$). CP-SAT presolve eliminates most impossible $x_{i,t}$ variables before search even begins, solving typical feasible queries to proven `OPTIMAL` in **~0.05–0.3s**.
3. **Engineering Safeguards Against Exponential Worst-Case:**  
   Because NP-hardness means adversarial or near-infeasible instances *can* hit exponential search, the codebase layers three explicit defenses:
   - **Stage-1 $O(N_c N_s + |E|)$ Fast Pre-Check (`conflict_analyzer.py:fast_pre_check`):** Catches obvious structural infeasibility (pin violations, capacity overflow, critical-path overflow) in milliseconds before calling CP-SAT.
   - **Hard Time Limits (`time_limit_seconds = 15.0`, `time_limit_per_trial = 6.0`):** Bounds latency on hard/infeasible requests.
   - **Sequential Fallback Relaxation (`conflict_analyzer.py:diagnose_and_relax`):** When the strict model is infeasible or times out, trials progressively relax constraint tiers (Section 2's Bits 1, 5–8) to recover a feasible, explainable schedule instead of returning a bare failure.
4. **Declarative Maintainability (`ConstraintRegistry`):**  
   Each academic policy (Bits 0–8) is an isolated module under `constraints_engine/constraints/`. Adding a new university regulation (e.g., co-requisites, summer gaps, senior credit exemption) requires adding a single constraint module — whereas a custom Greedy, DP, or Flow algorithm would have to be redesigned from scratch.

---

## Appendix — Optional Defense Q&A Notes

> *Not required for the Bin Packing NP-hardness proof in Section 3; included only as quick answers for oral defense follow-up questions.*

### A. Addressing the "Small Credits" Objection ($W_i \le 4, C_{\max} \le 24$)
If asked *"Bin Packing with constant-bounded capacity $B = O(1)$ is polynomial via DP over item-size frequencies — why doesn't your problem become easy?"*:  
Even when **every course has identical unit credit $W_i = 1$**, two other constraints in our model *independently* keep `RCPSP-SMTW` NP-hard:
1. **Precedence-Constrained Unit Scheduling ($P \mid \text{prec}, p_j = 1 \mid C_{\max}$, Ullman 1975):** With $W_i = 1$, $C_{\max} = m$, and an arbitrary DAG in **Bit 3 (`PREREQUISITE_DAG`)**, deciding whether all courses fit in $K$ terms is identical to deciding makespan-$K$ unit scheduling on $m$ processors (**NP-hard**, even for $K = 3$).
2. **Overlapping Elective Selection + SOS1 (`Bit 4` + `Bit 5`):** Even with unlimited term credits and no prerequisites, choosing a minimum-credit subset across overlapping groups (`CN_BB`, `CN_TC`, `CN_TD`) under $\text{REQ}_g$ and mutual exclusions embeds **Multiple-Choice Set Cover** (**NP-hard**).

Thus, `RCPSP-SMTW` combines three distinct NP-hard cores:
$$\text{RCPSP-SMTW} \;\supseteq\; \underbrace{\text{Bin Packing}}_{\text{Bits } \{0,2,4\}} \;\cup\; \underbrace{P \mid \text{prec}, p_j=1 \mid C_{\max}}_{\text{Bit 3 (DAG) + Bit 2}} \;\cup\; \underbrace{\text{Multiple-Choice Set Cover}}_{\text{Bit 4 }(\text{REQ}_g, \text{alloc}) + \text{Bit 5 (SOS1)}}.$$

### B. NP-Completeness, Not Just NP-Hardness
This is already proved in the main body: Theorem 1 / Step 3, points 4–5 (polynomial-magnitude preservation + the `solution_validator.py` membership check) establish $\text{RCPSP-SMTW-DEC} \in \mathbf{NP}$ on top of Strong NP-hardness, so $\text{RCPSP-SMTW-DEC}$ is **Strongly NP-complete** outright — no separate appendix argument needed.
