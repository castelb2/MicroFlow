# The Lean Systems Engineering Framework
NASA systems engineering rigor + Musk's five-step "algorithm" for speed

## Core Idea
NASA's process (NPR 7123.1 / NASA SE Handbook) makes sure you build the right thing and can prove it works. Musk's algorithm keeps you from carefully building something you never needed. This framework uses NASA's structure as the backbone and runs Musk's five steps inside every phase as a mandatory filter, in strict order:

1. Make requirements less dumb
2. Delete the part or process
3. Simplify / optimize
4. Accelerate cycle time
5. Automate

Rule of order: never optimize what should be deleted, never accelerate what isn't simplified, never automate what isn't fast and stable.

---

## Guiding Principles
| # | Principle | Source |
|---|-----------|--------|
| P1 | Every requirement has a named human owner, not a department | Musk |
| P2 | Every requirement is traceable to a mission need and verifiable | NASA |
| P3 | If you aren't adding back at least ~10% of what you deleted, you didn't delete enough | Musk |
| P4 | Decide at gates with evidence; tailor gate depth to project risk | NASA |
| P5 | Test early, test hardware, failure is data (on non-critical paths) | Musk |
| P6 | Margins and risks are tracked, never hidden | NASA |
| P7 | The best part is no part; the best process is no process | Musk |
| P8 | Lessons learned are captured and reused | NASA |

---

## The Lifecycle (6 Phases, 5 Gates)

### Phase 0 — Mission Definition (NASA Pre-Phase A)
Goal: Know why the project exists.
- Write a one-paragraph mission statement and 3–5 measurable success criteria.
- Identify stakeholders and their real needs (ConOps: how will this be used, start to finish?).
- Musk filter (Step 1): For each stakeholder need, ask "who says so, and what happens if we ignore it?" Strike needs nobody owns.

Outputs: Mission statement, ConOps sketch, stakeholder list, success criteria.
Gate 0 — Mission Concept Review (MCR-lite): Is this worth doing? Go / No-go.

### Phase 1 — Requirements & Architecture (NASA Phase A)
Goal: Define the minimum set of requirements and a candidate architecture.
- Write requirements in "shall" form, each with: ID, owner, rationale, parent need, verification method (Test / Analysis / Inspection / Demonstration).
- Generate 2–3 architecture alternatives; trade them with weighted criteria (mass, cost, risk, schedule, performance).
- Musk filter:
  - Step 1 — Requirement interrogation (see checklist below). Every requirement must survive it.
  - Step 2 — Delete: remove requirements, subsystems, and documents that don't trace to a success criterion. Log what was deleted in a "Deletion Log."

Outputs: Requirements matrix, trade study, deletion log, risk register v1.
Gate 1 — System Requirements Review (SRR): Requirements complete, minimal, owned, verifiable.

### Phase 2 — Preliminary Design (NASA Phase B)
Goal: Prove the chosen architecture closes.
- Budgets with margin: mass, power, volume, thermal, data, cost (e.g., 20–30% early margin, burning down by CDR).
- Interface Control Documents (ICDs) or a simple N² diagram.
- Early prototypes / rough analyses on the highest-risk items first.
- Musk filter:
  - Step 2 — Delete again: parts count review. For each component ask "what breaks if it's gone?"
  - Step 3 — Simplify: combine functions, use COTS, reduce interfaces and part variants.

Outputs: Preliminary design, budgets, ICD/N², risk-reduction test results.
Gate 2 — Preliminary Design Review (PDR).

### Phase 3 — Detailed Design & Build (NASA Phases C–D)
Goal: Build it fast with tight feedback loops.
- Design → build → test iterations measured in days, not months.
- Configuration control: version-controlled CAD, code, and docs (Git).
- Musk filter:
  - Step 3 — Simplify manufacturing and assembly (design for fabrication, fewer fasteners, fewer tools).
  - Step 4 — Accelerate: shorten the loop between idea and test data. Track cycle time as a metric.

Outputs: Released design, built hardware/software, test reports.
Gate 3 — Critical Design Review (CDR) before committing major money/time; Test Readiness Review (TRR) before formal tests.

### Phase 4 — Verification & Validation
Goal: Prove it meets requirements (verification) and the mission need (validation).
- Verification Cross-Reference Matrix: every requirement → method → result → pass/fail.
- "Test like you fly, fly like you test."
- Musk filter:
  - Step 5 — Automate now (only now): test scripts, data pipelines, CI for code, automated checklists.

Outputs: Completed verification matrix, V&V report.
Gate 4 — Operational / Flight Readiness Review (ORR/FRR).

### Phase 5 — Operations & Closeout (NASA Phases E–F)
- Operate, collect data, compare against success criteria.
- Lessons learned: what to delete next time, which requirements were dumb, which gates added value.
- Feed lessons into the template for the next project.

---

## The Requirement Interrogation Checklist (Step 1)
Run on every requirement before it enters the baseline.
- [ ] Owner: Which person owns this? (Not "the customer," not "safety.")
- [ ] Origin: Where did it come from? Physics, regulation, stakeholder, or habit?
- [ ] Need: Which success criterion does it trace to?
- [ ] Number: Is the value justified, or just a round number / copied spec?
- [ ] Consequence: What actually happens if we relax it by 2×?
- [ ] Verifiable: How will we prove it? If unprovable, rewrite or delete.
- [ ] Smart people are wrong too: Was it questioned even if an expert wrote it?

Hard constraints (safety, legal, e.g., FAA Part 101 for balloons, range safety) are kept but still checked for whether they're being over-applied.

## The Deletion Review (Step 2)
For every part, process step, document, and meeting:
| Item | Function it serves | What breaks if deleted? | Decision (Keep / Delete / Merge) | Added back? |
|------|--------------------|-------------------------|----------------------------------|-------------|

Target: ≥10% of deleted items get added back. If zero come back, delete more aggressively.

---

## Tailoring by Project Size (NASA tailoring principle)
| Project scale | Gates | Documentation |
|---------------|-------|---------------|
| Small (class project, weekend build) | Gate 1 + Gate 4 only | One-page requirements + test log |
| Medium (thesis, student payload) | All 5 gates, lightweight (1-hour reviews, slides) | Requirements matrix, risk register, verification matrix, ICD |
| Large (funded, flight, safety-critical) | Full reviews with external reviewers | Full NASA-style set (SEMP, ICDs, hazard analysis) |

Rule: rigor scales with consequence of failure, not with team ego. Safety-critical and irreversible decisions get NASA rigor; reversible decisions get Musk speed.

---

## Two-Speed Decision Rule
- Reversible ("two-way door"): decide fast, test hardware, iterate.
- Irreversible or safety-critical ("one-way door"): analysis, peer review, formal gate.

---

## Living Artifacts (keep these 6 and nothing more unless needed)
1. Mission & success criteria (1 page)
2. Requirements matrix (with owners + verification method)
3. Deletion log
4. Budgets & margins tracker (mass, power, cost, schedule)
5. Risk register (likelihood × consequence, 5×5)
6. Verification matrix + lessons learned

## Metrics Dashboard
- Requirements count (should fall after SRR, then stabilize)
- Parts count and part-variant count
- Design→test cycle time (days)
- Margin remaining per budget
- Open top-5 risks
- % requirements verified

---

## Worked Example: HAB Drag-Compensation Capsule (thesis)
- Mission: Demonstrate that a low-cost capsule with PID-controlled cold-gas thrusters can reduce drag-induced deviation during descent/ascent, enabling future biological payloads.
- Step 1: "Capsule shall maintain attitude within ±1°" → Who owns it? What does the bio payload actually need? Likely relaxes to ±5°, which changes thruster sizing.
- Step 2: Delete: separate attitude sensor board if the flight computer's IMU suffices; delete a second aeroshell candidate if CFD trade closes early.
- Step 3: Simplify: one thruster valve type, a single COTS CO₂ cartridge, 3D-printed aeroshell.
- Step 4: Accelerate: CFD parametric sweeps scripted overnight; bench thrust tests weekly; drop tests before the flight.
- Step 5: Automate: CFD meshing/post-processing pipeline, PID tuning in hardware-in-the-loop sim, automated telemetry parsing.
- NASA side: FAA Part 101 compliance, mass budget with margin, verification matrix tying each thesis claim to a test or CFD result, FRR before launch.

---

## One-Page Quick Reference
```
WHY  → Mission + success criteria          (Gate 0)
WHAT → Requirements, interrogated + cut     (Gate 1)  [Musk 1, 2]
HOW  → Architecture, budgets, simplify      (Gate 2)  [Musk 2, 3]
BUILD→ Fast loops, config control           (Gate 3)  [Musk 3, 4]
PROVE→ Verify every requirement, automate   (Gate 4)  [Musk 5]
LEARN→ Lessons → next project template
```
