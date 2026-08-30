# Implementation Plan (Use-Case Aligned)

> ## ⚠️ Superseded as a plan, 2026-08-28 — kept as a historical record
>
> The eight phases below (0, 1, 2, 3, 4, B, C, D) are **retired as a way of scheduling work**, per
> [ADR 0041](../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md).
> They sat on two orthogonal axes at once — 0/1/2/3/4 SKU-shaped, B/C/D layer-shaped — so no phase was
> independently schedulable, and Phase D grew larger than 0, B and C combined without ever acquiring a
> cut line ([open question #20](../../vision/open-questions.md), now closed).
>
> **What to pick up next comes from [unit-catalog.md](../../roadmap/unit-catalog.md)** — a flat, unordered catalog of
> independently startable units. This file and the eight per-phase files it indexes remain the record of
> **what each phase set out to deliver**, which is why they are kept rather than deleted. Read them for
> intent and history; do not read them as a sequence to follow.
>
> [ADR 0014](../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)'s product claim —
> one platform, three surfaces — is unaffected. Only its phase framing is retired.

This roadmap is structured entirely around the **Minimum Viable Cases** (defined in `docs/vision/minimum-viable-cases.md`). Instead of building abstract platform modules, each phase delivers a concrete, production-ready developer or operator SKU.

> **Near-term priority override:** see [status/current-implementation.md § Direction: Claude Code ecosystem wedge](../../status/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority). Incident Learning and Code Correction (Phase 3 below) are pulled forward and built alongside Change Impact Analysis as a four-agent closed loop, distributed as a Claude Code skill/plugin rather than the GitHub Action/Azure webhook SaaS model this document otherwise assumes. **2026-08-16: Feature Planning/Build (Phase 2 below) is also pulled forward into the wedge**, scoped narrow (single-repo, draft PR only, no ticketing webhook) rather than the full Case 4/5 SaaS workflow described below — see [status/current-implementation.md § six-agent closed loop](../../status/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority). **Phase B (Agent Monitoring + Human Platform backend/UI, below) is now also pulled forward** — planned ahead of the wedge having real users, per an explicit 2026-08-10 decision to plan toward the full platform spec rather than wait; **2026-08-16: a Supabase/Postgres storage option and the GCP Cloud Functions adapter (Phase 1 below) are reprioritized near-term** alongside it, driven by the wedge's first external tester deploying on Google Cloud + Supabase — see [status/current-implementation.md § Deployment target: GCP + Supabase](../../status/current-implementation.md#deployment-target-gcp--supabase-2026-08-16). This document remains the reference for the longer-term SaaS phase sequence once the wedge has proven itself.


> **The document layer: one slice built, the rest unscheduled.** (Corrected 2026-08-27 — this note
> previously read "no phase below delivers any of it, and none is being added," which stopped being
> true on 2026-08-24.) [vision/product-vision.md](../../vision/product-vision.md) and
> [vision/spec-ontology.md](../../vision/spec-ontology.md) describe personas negotiating a live arc42
> document set rather than approving agent output.
>
> **What was built:** [phase-d/06 — Onboarding & First-Run](../../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)
> `tasks/02` shipped a **Feature Dossier** (a change set amending baseline sections 01/03/12/11/10) with
> **five blocking persona ratification gates** and an `approvals.persona` column, per
> [ADR 0022](../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md).
> That is the *dossier* and the *review edges*, scoped to that one flow.
>
> **What is still not built and not scheduled by any phase below:** a stored **Product Architecture
> Baseline** (the dossier today amends a baseline that is not itself an object); a **`Section` entity
> and correspondence graph**; **staleness propagation** across it — note that `phase-d/06`'s "staleness
> indicator" is a codebase-map freshness flag, *not* document staleness; a **persisted
> section->artifact realization edge** (Phase C's bridge index is the mechanism, still pointed at this
> repo's own docs, and `phase-d/06` joins evidence per run rather than storing an edge); and any
> coverage of the **after-the-code half** ([product-vision.md §1](../../vision/product-vision.md)) —
> sections 07/11 with SRE / Ops and Security / Compliance gates, neither of which is a built persona.
>
> **Where the rest would attach, unchanged:** the *realization edge* is Phase C extended from this
> repo's own docs to a customer's; the *drafting* of document sections is Phase 2's agents pointed at
> arc42 sections instead of task files; the remaining *review edges* are rows 1-6 of
> [product/hitl-decision-model.md](../../product/hitl-decision-model.md). All three are re-aimings of work
> already in this plan, not new phases — which was the argument for not scheduling one, and `phase-d/06`
> delivered its slice exactly that way. The open calls are #11-#16 and #20; note that
> [open question #8](../../vision/open-questions.md) (no defined "wedge has proven itself" threshold) was
> the stated gate on all of them and never fired before this slice shipped.

---

**This file is an index.** It was ~6,300 words in one page; as of 2026-08-22 each phase is its own
file. The phase headings below are kept so existing deep links (`implementation-plan.md#...`) still
resolve.

| Phase | File | Delivers |
|---|---|---|
| 0 | [phase-0-dev-sandbox.md](phase-0-dev-sandbox.md) | Dev sandbox + Product Understanding (concrete flows: [phase-0-bootstrapping-flows.md](phase-0-bootstrapping-flows.md)) |
| B | [phase-b-monitoring-and-human-platform.md](phase-b-monitoring-and-human-platform.md) | Run history, approval inbox, SPA frontend, job queue |
| C | [phase-c-docs-code-bridge.md](phase-c-docs-code-bridge.md) | Docs↔Code bridge index |
| D | [phase-d-product-surfaces.md](phase-d-product-surfaces.md) | Product surfaces — hosted web app, VS Code, notifications |
| 1 | [phase-1-change-impact.md](phase-1-change-impact.md) | Change Impact Analysis SKUs (Cases 1 & 2) |
| 2 | [phase-2-specs-and-codegen.md](phase-2-specs-and-codegen.md) | Specs & code generation SKUs (Cases 4 & 5) |
| 3 | [phase-3-diagnostics.md](phase-3-diagnostics.md) | Production diagnostics & remediation (Cases 3, 8, 9) |
| 4 | [phase-4-audits.md](phase-4-audits.md) | Operational & compliance audits (Cases 6 & 7) |

---

## Phase 0: Bootstrapping the Dev Sandbox & Product Understanding

→ [phase-0-dev-sandbox.md](phase-0-dev-sandbox.md)

## Phase B: Agent Monitoring + Human Platform (Backend/UI)

→ [phase-b-monitoring-and-human-platform.md](phase-b-monitoring-and-human-platform.md)

### v1 — single-tenant, local-first (builds on what exists) — ✅ built 2026-08-10

→ [phase-b-monitoring-and-human-platform.md § v1](phase-b-monitoring-and-human-platform.md#v1--single-tenant-local-first-builds-on-what-exists--built-2026-08-10)

### v1.5 — React/Vite SPA frontend — ✅ built 2026-08-16

→ [phase-b-monitoring-and-human-platform.md § v1.5](phase-b-monitoring-and-human-platform.md#v15--reactvite-spa-frontend--built-2026-08-16)

### v2+ — multi-tenant, scheduled/background agents (full spec)

→ [phase-b-monitoring-and-human-platform.md § v2+](phase-b-monitoring-and-human-platform.md#v2--multi-tenant-scheduledbackground-agents-full-spec)

## Phase C: Docs↔Code Bridge Index — ✅ built 2026-08-16

→ [phase-c-docs-code-bridge.md](phase-c-docs-code-bridge.md)

## Phase D: Product Surfaces — ❌ not built

→ [phase-d-product-surfaces.md](phase-d-product-surfaces.md) — hosted multi-tenant web app,
VS Code extension, and notification surface as one platform. **Sequenced ahead of Phases 2, 3
and 4**, which each carry a UI requirement that Phase D exists to absorb. Per
[ADR 0014](../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md).

## Phase 1: "Change Impact Analysis" SKUs (Cases 1 & 2)

→ [phase-1-change-impact.md](phase-1-change-impact.md) — includes Case 1 (automated PR report),
Case 2 (on-demand IDE check), and the 2026-08-12 planned enhancements.

## Phase 2: "AI-Powered Specs & Code Generation" SKUs (Cases 4 & 5)

→ [phase-2-specs-and-codegen.md](phase-2-specs-and-codegen.md)

## Phase 3: "Production Diagnostics & Remediation" SKUs (Cases 3, 8 & 9)

→ [phase-3-diagnostics.md](phase-3-diagnostics.md)

## Phase 4: "Operational & Compliance Audits" SKUs (Cases 6 & 7)

→ [phase-4-audits.md](phase-4-audits.md)

---
## Use-Case Ownership Matrix

| Phase | SKU (Use Cases) | Colleague Focus | User Focus |
|-------|-----------------|-----------------|------------|
| **Phase 0** | Bootstrap & Product Brain | Benchmark failure cases, write PU Agent scoped-context queries | Set up Forked Repo, run `graphify` map, script runner wrapper |
| **Phase B** | Monitoring + Human Platform (Backend/UI) | Agent History Engine → SQLite, ContextBus persistence, read API | Approval inbox UI, run history UI, `gh pr merge`/`close` wiring |
| **Phase 1** | Change Impact (Cases 1 & 2) | Blast-radius LLM logic, dependency parsing, PR Agent prompts | Git actions, VS Code extension Webviews & gutters |
| **Phase D** | Product Surfaces (all cases' human surface) | Agent registry, actor-chain attribution, session context digests | Hosted web app + auth, VS Code parity, notification/approval routing |
| **Phase 2** | Spec & Build (Cases 4 & 5) | Feature Planning & Build agent logic | Ticket webhook glue, approval UX flow |
| **Phase 3** | Diagnostic & Fix (Cases 3, 8, 9) | Sentry trace links, incident RCA prompts, narrow patch gen | Alert triggers, SRE inbox, safety guardrail enforcement |
| **Phase 4** | scheduled Audits (Cases 6 & 7) | Compliance prompt rule checkers, IaC scanners | Cron scheduler triggers, Azure Function deployment wrappers |
