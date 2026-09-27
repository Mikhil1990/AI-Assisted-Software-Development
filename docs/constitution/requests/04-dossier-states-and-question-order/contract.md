# Contract — request 04

**Status: DRAFT.** The owner ruled (statement #22) that this Mode A output is re-run under the new
request process, with every ADR reviewed again, separately. ADRs 0216–0219 are therefore
**Proposed**, not Accepted. No spec or task file is written until each step's own review closes it.
The owner also ruled (#21) that the work is split so each part is built and verified on its own.

**Date:** 2026-09-26 · **Statements covered:** #1–#23 (outcomes pending read-back)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | Stage is the key; one gate per stage; one stage table every surface reads | #1, #5; evidence: R19 orphan | persona-keyed table + docs | ADR 0216 §1 |
| C2 | Seven stages: Intake, Triage, Analysis, Design, Implementation, Verification, Release readiness; no Deployment/Monitoring | #4, #5; ADR 0057 | nine stages | ADR 0216 §2 |
| C3 | A gate opens only when its handover's must-exist sections exist (Design: spec + tasks; Implementation: a PR; …); empty section → no approve | #6, #23 | complete-by-click | ADR 0216 §3 |
| C4 | Every attached signer signs their own section; gate passes when all sign; admin may sign any | #7, #17 | one owner approves | ADR 0216 §4 |
| C5 | One handover document per stage, typed sections; existing packets reused as sections; new types only where none exist | #6, #7 | a wrapper document around every packet | ADR 0216 §5 |
| C6 | Intake has no human sign-off; Business Stakeholder signs inside Triage | #9, #10 | a separate scope step | ADR 0216 §2 |
| C7 | AI suggests the stage path at intake; PM confirms at Triage | #18 | fixed path per kind | ADR 0217 |
| C8 | Analysis and Design are separate planning runs | #8 | one run, two gates | ADR 0217 §3 |
| C9 | Question for an earlier stage locks the whole live stage; answering never reopens it | #2, #12, #13 | lock one section; reopen | ADR 0218 §2 |
| C10 | Question for a later stage has no row until that stage; all pre-Implementation questions answered before Implementation | #2, #14 | show early, disabled | ADR 0218 §3–4 |
| C11 | All questions block | #15 | non-blocking kind | ADR 0218 §6 |
| C12 | Register follows the answering persona, short and precise; tech/non-tech names what that persona's register is, for questions, options and handover text | #13, #25 | a fixed pair of registers independent of persona | ADR 0218 §7 |
| C13 | Request page: read-only top-to-bottom gate blocks, live expanded, others collapsed, user toggles | #11 | today's section cards | ADR 0219 §1 |
| C14 | Bottom-right corner pop-up holds every question and sign-off as tabs, stakeholder named, inside that request only | #13, #16, #17, #19 | pop-up over every page; Q&A in blocks | ADR 0219 §2–4 |
| C15 | The pop-up holds every pending item on the request (viewer's first, others' read-only unless admin/holder); the page has no controls | #46, #49, #50 | only unassigned items move | ADR 0221 §1 |
| C16 | Hosted planning runs Analysis first; pre-deploy requests stuck at §12 are closed by hand | #47, #51, #52 | keep all-in-one; re-run on Send back; one-off re-run | ADR 0221 §2 |
| C17 | Every refusal on a request's gates/sections/questions is worded in the refused item's persona register | #47, #53 | only §11/§12 | ADR 0221 §3 |

## Steps — each its own review (Mode A) and its own build

Order is dependency order. Each step becomes one spec, reviewed on its own before it is written.
At most one migration per step.

| Step | What it delivers | Depends on | Acceptance — what must be true | Proven by |
|---|---|---|---|---|
| S1 Stage table + sequence engine | One server table (stage → gate → must-exist → signers); `request_sequence` reads it; legacy requests unchanged | — | The SPA and server hold no other step list; a legacy dossier renders exactly as before | grep for `SIGNOFF_STEPS`/`_SECTION_ORDER`/`SECTIONS` returns only the new table's readers; legacy dossier walked on the local app |
| S2 Handover document + section signatures — **decisions closed 2026-09-26: [phase-b/75](../../specs/phase-b/75-stage-handover-and-section-signatures/spec-plan.md)** | One handover per stage with typed sections; per-section sign; gate row created only when must-exist sections exist | S1 | A Design gate never opens without spec + tasks; Approve on an empty section is refused | Local demo: planning with no task file → no Design gate row |
| S3 Stage path at intake — **decisions closed 2026-09-27: [phase-b/76](../../specs/phase-b/76-stage-path-at-intake/spec-plan.md)** | AI-suggested path in the Intake handover; PM confirms at Triage | S1, S2 | A new bug shows a suggested path without Design; PM can change it | Demo on local app |
| S4 Split planning — **decisions closed 2026-09-27: [phase-b/77](../../specs/phase-b/77-split-planning-analysis-then-design/spec-plan.md)** | Analysis run, then Design run reading the signed Analysis handover | S2 | Design run does not start before the Analysis gate passes | Job log order on a new request |
| S5 Build chain as stages — **decisions closed 2026-09-27: [phase-b/78](../../specs/phase-b/78-build-chain-as-stages/spec-plan.md)** | Implementation (PR must exist), Verification (after build), Release readiness | S2 | No Implementation gate without a PR URL; tests signed only after the build | Demo with a real draft PR |
| S6 Question ordering — **decisions closed 2026-09-27: [phase-b/79](../../specs/phase-b/79-question-stage-tags-and-ordering/spec-plan.md)** | Stage tag on every question; left locks, right absent, Implementation line, all blocking, two registers | S1, S2 | The 422e003c pattern cannot recur: a later-stage question has no row | Local demo of each of Walk (b)–(d) |
| S7 Request page sequence — **built 2026-09-27, uncommitted, not deployed: [phase-b/80](../../specs/phase-b/80-request-page-sequence/spec-plan.md)** | Read-only gate blocks, live expanded | S1 | Blocks have no action controls | Browser walkthrough (owed — real Auth0 sign-in needed; substituted a scripted DOM check this session) |
| S8 Corner pop-up — **built 2026-09-27, uncommitted, not deployed: [phase-b/81](../../specs/phase-b/81-request-corner-pop-up/spec-plan.md)** | Questions + sign-offs as tabs, request-scoped | S2, S6 | A persona on two requests sees only the open request's items | Walk (a), (e) — scripted DOM check this session (empty dock renders nothing; a direct-ratify sign-off from the dock calls the API and closes its tab; a sectionless gate's question tab resolves and closes); the two-open-requests Walk itself is owed a real browser session (Auth0 sign-in needed) |
| S10 Flow controller — **Mode A 2026-09-27: [phase-b/83](../../specs/phase-b/83-request-flow-controller/spec-plan.md)** | One controller feeds the pop-up (every item) and the read-only page; stage named on questions; hosted Analysis-first; refusal register | S8, S4 | No action control on the page; an unassigned question is a pop-up tab reading `About: <stage>`; a new hosted request's §12 can be signed | Walk (a)–(f) on the deployed app after S10 |

The last step's proof is the scenario on **Shown on**, covering **Walk**.

**S7 build-order note (spec's own call, 2026-09-27):** S7 removes `SectionCard`'s only action footer;
`RequestDecisions`'s "Waiting on you" box does not cover section-backed gates, so S7 must not deploy
to production ahead of S8 — landing S7's code on `main` is fine, going live before S8's pop-up exists
is not. **S8 has now landed** (`RequestActionDock` restores sign-off/send-back/approve for every
section-backed gate), so the constraint is satisfied once both deploy together — neither is deployed
yet.

## Out of scope

- A stopgap patch to today's persona sequence or the §03 card lookup (#3) — rework once S1 lands.
- Deployment / Monitoring stages (#5, ADR 0057).
- Product-level gates (profile, policy rule, webhook PR review) — they belong to no request.
- Notifications (email / Slack) — parked since ADR 0205.
