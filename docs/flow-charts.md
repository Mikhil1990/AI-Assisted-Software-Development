# Flow Charts — Scope & Structure

Planning reference for workflow diagrams that serve **LLM context** and **human navigation**. Grounded in [objective.md](objective.md), [README.md](README.md), [minimum-viable-cases.md](minimum-viable-cases.md), and [implementation-plan.md](implementation-plan.md).

**Implemented diagrams (Phase 0–1):** [diagrams/](diagrams/README.md) · [current-implementation.md](current-implementation.md)

> **Near-term priority note:** this file's Tier/phase labels predate the current build direction. Diagram **7 (Observe → learn → fix — Incident Learning + Code Correction)** is now **near-term priority**, not "Phase 3 / Planned" — it's part of the four-agent wedge in [current-implementation.md § Direction](current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority), alongside diagrams 1, 2, 4. Diagram 6 (Spec & build — Feature Planning/Build) remains deferred as originally scoped.

---

## What the product is describing

Three platforms, not one pipeline:

| Platform | Role |
|----------|------|
| **1 — Software Development** | 13 agents (understand, review, plan, build, fix) |
| **2 — Agent Monitoring** | Run agents safely + evaluate + history |
| **3 — Agent Human** | Tenant inbox vs internal platform ops (separate) |

Every customer SKU = **spine** (Monitoring + Human + History) + **1–3 task agents**.

Diagrams should explain **platform shape**, **workflow families**, and **delivery** — not one chart per agent (13+ would be unusable).

---

## Recommended total: 8 diagrams

### Tier A — Platform context (3 diagrams) — build first

Stable anchors for the full vision.

| # | Diagram | Covers |
|---|---------|--------|
| **1** | **Three-platform stack** | Dev agents ↔ Monitoring (orchestration, serverless, eval, history) ↔ Human (tenant vs platform ops) |
| **2** | **Product Understanding hub** | PU feeds CIA, PR Review, Feature Planning, Incident Learning, audits — the “long-term brain” |
| **3** | **Human-in-the-loop pattern** | Agent → report/PR/spec → **tenant** approves merge/spec/fix; **platform** approves prompts/templates — never one inbox |

**Why 3:** README’s main structural idea is agents + spine + two human layers. One mega diagram blurs tenant vs platform boundaries.

---

### Tier B — Workflow families (4 diagrams) — one per delivery pattern

Do not diagram all 9 cases separately. Cases share **four patterns**:

| # | Diagram | Cases / phases | Agents (high level) |
|---|---------|----------------|---------------------|
| **4** | **Pre-merge analysis** | Case 1, 2 · Phase 0–1 | PU → CIA → (PR Review *or* inbox only) |
| **5** | **Repo onboarding** | Phase 0 `deploy` | Fork → graph → constitution → CI hook |
| **6** | **Spec & build** | Case 4, 5 · Phase 2 | Ticket → Feature Planning → approve → Feature Build → draft PR |
| **7** | **Observe → learn → fix** | Case 3, 8, 9 · Phase 3 | Runtime/Incident → RCA → (optional) Code Correction → fix PR |

Case 6/7 (scheduled audits) are a **variant** of #4 (scheduled analysis, no PR) — no separate diagram unless needed later.

---

### Tier C — Delivery & scale (1 diagram)

| # | Diagram | Covers |
|---|---------|--------|
| **8** | **Trigger & tenancy** | Model A (customer CI) vs Model B (vendor webhook); multi-app `AppEnvironment`; per-app vs cloud-agnostic agents |

---

## What to build now (near-term wedge)

| Build now | Defer |
|-----------|--------|
| **1** Three-platform stack (Monitoring/History as future spine) | Full orchestrator detail |
| **2** PU hub (PU → CIA → Incident Learning → Code Correction) | Other agents as future nodes |
| **4** Pre-merge analysis (`review`, `impact`, optional CI) | Case 2 IDE path until Spec 08 |
| **5** Repo onboarding (`deploy`) | — |
| **7** Observe → learn → fix (Incident Learning + Code Correction) | — |
| **8** Trigger topology (Claude Code skill primary; Model A/B legacy) | Multi-tenant until Spec 10 |

**6 diagrams now**, not 8. Add **3, 6** when the human-platform/spec-build phases start; expand **8** when multi-tenant ships.

---

## Detail level per diagram

**Include:**

- 6–10 nodes max
- Exact names: `ProductUnderstandingAgent`, `agent-cli review`, `codebase-map.json`
- One trigger, one output (report / PR comment / inbox)
- “Read-only” vs “writes code” where relevant
- Optional one-liner: `Phase: 0 | Cases: 1, 2`

**Exclude:**

- File paths, CLI flags, repo-specific branches
- Every Platform 1 agent (use “other agents (Phase N)” on diagram 1 only)
- Implementation status / test checklists (see `specs/phase-0/implementation-status.md`)

---

## Why not more or fewer?

| If you drew… | Problem |
|--------------|---------|
| 13 agent diagrams | Duplicates PU→CIA pattern; too verbose for LLM |
| 9 case diagrams | Cases 1/2 and 6 overlap (analysis → human) |
| 1 giant diagram | Loses tenant vs platform ops and Model A vs B |

| If you drew fewer than 5 now… | Problem |
|-------------------------------|---------|
| Only PR review flow | Misses deploy, platforms, and future phases |

---

## Summary

| Scope | Count | Purpose |
|-------|-------|---------|
| **Final product (README vision)** | **8** | 3 platform + 4 workflow families + 1 delivery |
| **Near-term wedge (current focus)** | **6** | 1, 2, 4, 5, 7, 8 (simplified) |
| **Add later** | **+2** | 3, 6 when the human-platform/spec-build phases start |

Aligns with README objective: **PU + CIA + Incident Learning + Code Correction as the near-term moat**, **human always merges**, **three platforms** (long-term), **cases as SKUs on shared spine** — without one diagram per repo or per case.

---

## Diagram index

| # | Title | Status | Location |
|---|-------|--------|----------|
| 1 | Three-platform stack | **Drafted** — Phase 0 scope | [diagrams/01-three-platform-stack.mmd](diagrams/01-three-platform-stack.mmd) |
| 2 | Product Understanding hub | **Drafted** | [diagrams/02-product-understanding-hub.mmd](diagrams/02-product-understanding-hub.mmd) |
| 3 | Human-in-the-loop pattern | Planned — Phase 2+ | — |
| 4 | Pre-merge analysis | **Drafted** — Phase 0–1 | [diagrams/04-pre-merge-analysis.mmd](diagrams/04-pre-merge-analysis.mmd) |
| 5 | Repo onboarding | **Drafted** — Phase 0 | [diagrams/05-repo-onboarding.mmd](diagrams/05-repo-onboarding.mmd) |
| 6 | Spec & build | Planned — deferred | — |
| 7 | Observe → learn → fix | **Near-term priority** — not yet drafted | — |
| 8 | Trigger & tenancy | **Drafted** — needs Claude Code skill update | [diagrams/08-trigger-tenancy.mmd](diagrams/08-trigger-tenancy.mmd) |

Diagrams **1, 2, 4, 5, 8** include implementation status (✅ / ⚠️ / ⬜). Diagram **7** needs to be drafted next (near-term wedge). Add **3, 6** when the human-platform/spec-build phases start.
