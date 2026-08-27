# Stream ledger: stakeholder sync

One of the four session streams ([CLAUDE.md §10](../../CLAUDE.md)). Dated ledger —
append, never rewrite.

**Scope:** keeping the people around this project aligned — the solo operator, the
external tester (GCP + Supabase), any future collaborators. Status summaries written
for a non-implementer audience, demo scripts, decision digests, what to tell whom
before a release. Docs-lane by nature.

**Related:**
- Who approves what → [docs/product/hitl-decision-model.md](../product/hitl-decision-model.md)
- Current direction, in prose → [direction-wedge.md](direction-wedge.md)
- The external tester context → [direction-wedge.md](direction-wedge.md) (2026-08-16 entry)

## Entries

### Stream opened (2026-08-27)
Created alongside the §10 session model. No open items yet — see
[backlog.md](backlog.md).

### Vision review — sync audit and doc reconciliation (2026-08-27)

**Stream:** stakeholder-sync. **Lane:** docs (`/product-change`). No code touched, no
`index_repository`.

**What was asked:** verify the vision docs still tell one story after the 2026-08-27 two-halves
reframe; audit answered and unanswered questions; check whether the phase plan covers the MVP the
vision implies; produce a redundancy/cut list.

**What was found.** The headline: **a slice of the document-graph thesis shipped on 2026-08-24**
(phase-d/06's Feature Dossier + five blocking persona gates, [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
**and nine documents still described it as unbuilt and unscheduled**, including the roadmap's explicit
"none is being added". Full write-up in [direction-wedge.md](direction-wedge.md) (2026-08-27 entry).

Against the MVP the vision implies — a Dossier as a delta on a stored baseline, ≥1 blocking review
edge, ≥1 realization edge, ≥1 staleness propagation event, covering both halves — **two of six
elements exist**: the dossier and the blocking review edges. Missing: the baseline object, staleness
propagation, a persisted realization edge, and the entire after-code half. The realization edge is
partial (Phase C's mechanism exists, pointed at this repo's own docs; phase-d/06 joins evidence per run
rather than storing an edge).

**Edits made this session** (13, all docs): `roadmap/implementation-plan.md` document-layer note
rewritten; `vision/product-vision.md` §6.4 + a §7 risk + §9 carve-out; `vision/spec-ontology.md`
corrected in four places; `product/personas.md` and `product/hitl-decision-model.md` reconciled to
ADR 0022; `architecture/09` ADR index extended to 0029 with refreshed groupings and "decisions still
owed"; `docs/README.md` and `architecture/01` (vision entry point, stream ledgers, superseded
`dashboard-spec.md` links, the wedge's stopping point); `CLAUDE.md` §2.4/§6/§8; `phase-d/06`
spec-plan rows 5 and 7; `vision/phase-0-bootstrapping.md` → `roadmap/phase-0-bootstrapping-flows.md`
(5 inbound links fixed); `vision/item-list.md` marked fully superseded; `not-built.md` table reset with
the old table frozen beneath it.

**Decisions made:** none. Everything above is a factual reconciliation of docs to shipped state. No
ADR was written and no alternative was closed.

**What needs the user — carried forward, not lost:**

1. Is the Feature Dossier the product's **primary work object**, or an onboarding fixture? (→ ADR)
2. Where is **Phase D's cut line**? (#20 — its own revisit condition, "once D1 is built", has passed)
3. **Blocking-edge budget and deadlock rule** (#16, and `approval-model.md` Q4/Q5 — #16 requires the
   same answer to both). Now concrete: the shipped first-run flow chains five blocking gates in series,
   which [journeys.md](../product/journeys.md) already calls the assumption most likely to invalidate
   the design, and it has never been timed.
4. Does the **after-the-code half** get a scheduled home, or an explicit written deferral?
5. Cheap closers: #10 (standalone dashboard vs Phase B), #11 (Architect persona), #14 (dossier as
   delta — answered in practice by the build, not on the record), #15 (Security/Compliance + SRE/Ops).
6. **Reopen #8** (the undefined "wedge has proven itself" threshold) — it was the stated gate on all
   document-layer work and a slice shipped past it without firing.

A second pass on *previously answered* questions was deferred by the user to a later session.
