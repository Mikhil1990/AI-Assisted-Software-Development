# Spec Plan: Decision verbs and advisory feature scoring — kill, hold, recycle, conditions, and RICE

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D12 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-d/19](../19-typed-handoff-packets/spec-plan.md) / D10 (`packets` and `supersedes` — recycle writes a superseding packet, so `tasks/02` cannot land before D10's `tasks/01`) · [phase-b/27](../../phase-b/27-queue-aging-and-urgency/spec-plan.md) / S5 (aging bands and urgency — **this spec reuses them and adds no expiry**) · [phase-d/11](../11-correspondence-edges/spec-plan.md) + [phase-d/12](../12-staleness-propagation/spec-plan.md) / D2+D3 (downstream staleness is surfaced by these; recycle does **not** cascade)
**Independent of:** [phase-d/20](../20-mandatory-packet-inputs/spec-plan.md) / D11 — the two may be scheduled in either order after D10.
**Governing ADR:** [0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md). **Read it in full before writing anything.**
**Status:** `built` · 2026-09-06 · unit D12 · stream `agent-context` · pytest **653 passed, 12 skipped** (unchanged; no new tests, K7). All four task files across two sessions (B1: `01`+`02` — 2026-09-06; B2: `03`+`04` — 2026-09-06). [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md); VD1-VD11 in the spec (VD10/VD11 added 2026-09-06 mid-session B1: `repo_handoff` and `feature_intent` are not recyclable — see Verified Decisions). **`tasks/01`+`02` (session B1) are built and verified:** kill / hold / recycle / approve-with-conditions as a **separate `decision` column** (never new `status` values, `tasks/01`); **recycle re-runs the producing agent with the reason** (`feature_spec`/`test_plan`/`deployment_view` only) and writes a superseding packet, closing [approval-model.md](../../../../product/approval-model.md)'s ⬜ *no regeneration from reason* for those three types (`tasks/02`) — `repo_handoff`/`feature_intent` refuse recycle outright (VD10/VD11); no cascade (Review Note 4). **`tasks/03`+`04` (session B2) are now built and verified:** a versioned, insert-only `feature_scores` row (migration `0046`) with Effort/Confidence/Impact deterministically derived (no LLM) and independently human-editable, Reach human-only with no default anywhere, `rice` `NULL` until Reach is entered, kept a strictly separate object from `BlastRadiusScore`; rendered at the `feature_scope` gate (never `level_1_decision`, VD7) with per-input source labels, no threshold/badge/colour/sort; the SPA's `DecisionActions` component brings all six verbs to every approval card, with `recycle` behind its own confirmation naming the producing agent. **Unit D12 is complete — nothing left in this spec.** Depends on [phase-d/19](../19-typed-handoff-packets/spec-plan.md) `tasks/01` only; independent of [phase-d/20](../20-mandatory-packet-inputs/spec-plan.md). See [status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) 2026-09-06 entries (four: B1 `tasks/01`, B1 `tasks/02`, then B2 `tasks/03`+`04` combined).

---

## Start here

- **What this delivers, in one sentence:** a reviewer stops having only *approve* and *reject* — they
  gain kill, hold, recycle and approve-with-conditions, a recycle actually re-runs the producing agent
  with the reason so the reason is finally consumed by something, and the Business Stakeholder's
  worth-it gate gets an advisory RICE score that never blocks and is kept deliberately separate from the
  risk score.
- **The two gaps this closes, both long recorded:**
  [approval-model.md](../../../../product/approval-model.md)'s state machine marks *no regeneration from
  reason* and *no consumer of the reason* as ⬜ today, and lists `supersedes` under "what the schema does
  not have"; and Change Impact's `BlastRadiusScore` is the only score in the system — nothing anywhere
  says whether a feature is worth building.
- **Read before writing anything:** [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  in full; this spec's **Review Notes**; the task file for the step you are on; and the last two entries
  of [status/agent-context.md](../../../../status/agent-context.md).
- **Four task files, grouped into two sessions:**

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | one (`decision` column) | The verb, and what the verb *does*. `recycle` recorded in a column but regenerating nothing is the half-feature the spec exists to avoid shipping |
  | **B2** | `03` + `04` | one (the score table) | `04` renders exactly what `03` computes; either alone is half a feature |

  **At most one migration per session** — one each, which is what makes this grouping legal.
  **Each task file's Evaluation Criteria are verified in full before the next task in the group
  starts**, not batched to the end.

  **B1 is the heavier of the two** — a migration, the resolve path, *and* the regeneration job. **If it
  plainly exceeds one sitting, split it at the `01`/`02` boundary and say so at the start** — never
  mid-task. `01` is independently shippable (`recycle` records the verb and stops), so that split
  leaves nothing half-built.

  **Nothing is dropped by grouping.** Every Step and **every** Evaluation Criterion is executed exactly
  as written, and a grouped session writes **one** dated implementation-log entry naming both task
  files ([ADR 0066](../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
- **Test baseline:** record `uv run pytest` before the first edit; inherit D10's close-out count and say
  so before starting if yours differs.
- **Out of scope, named so a task does not drift into it:** DORA or cycle-health scoring (cut
  deliberately); any threshold, warning or gate driven by a RICE score; folding the value score into the
  risk score or vice versa; cascading regeneration to downstream packets; an `expires_at` on any
  approval; machine enforcement of an `approve_with_conditions` condition; anything in units **D10** or
  **D11**.

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-decision-column-and-the-verb-set.md) — the `decision` column, the six verbs, the resolve path and the reason rules | one |
| [`02`](tasks/02-recycle-regenerates-from-the-reason.md) — recycle re-runs the producing agent with the reason and supersedes | none |
| [`03`](tasks/03-the-rice-score-and-its-derived-inputs.md) — the versioned RICE row and its three agent-derived inputs | one |
| [`04`](tasks/04-rice-at-the-worth-it-gate-and-the-docs-reconcile.md) — RICE at `feature_scope`, the verb UI, and the two product docs reconciled | none |

---

## Verified Decisions

All closed 2026-09-06. **A task file states these; it never re-opens one.**

| # | Decision |
|---|---|
| **VD1** | The new verbs are a **separate `decision` column**, not new `status` values. `approvals.status` keeps `pending｜approved｜rejected` and stays load-bearing across ~14 dispatch branches in two backends plus the SPA; widening it would mean auditing every one for a value it was never written to see. |
| **VD2** | The six verbs and their `status` mapping are fixed by [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §1: `approve`→`approved`, `approve_with_conditions`→`approved`, `reject`→`rejected`, `kill`→`rejected`, `hold`→stays `pending`, `recycle`→`rejected`. `decision` is `NULL` on every pre-existing row. |
| **VD3** | **Recycle re-runs the producing agent with the reason as input**, writing a **new** packet whose `supersedes` names the old one. The old packet stays readable. Re-opening the packet for editing instead was considered and rejected — it is "hold with a note" renamed. |
| **VD4** | **Recycle does not cascade.** A recycled packet does not invalidate packets derived from it; downstream staleness is *surfaced* by D2/D3's existing machinery. A helpful fan-out is a regression, not a bonus. |
| **VD5** | **`hold` gets no expiry.** S5 ([phase-b/27](../../phase-b/27-queue-aging-and-urgency/spec-plan.md)) already derives `age_days`, bands the queue, and allows an urgency raise with a reason. A clock auto-resolving a human gate is [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) violated on a timer. |
| **VD6** | Feature value is **RICE** — (Reach × Impact × Confidence) ÷ Effort — on **its own versioned row** keyed to the dossier. A re-score writes a new version; what the number was when the decision was made survives. |
| **VD7** | RICE is shown at the **`feature_scope`** gate (Business Stakeholder — the worth-it question), **not** at `level_1_decision` (Architect — scope-of-touch). |
| **VD8** | Three of four inputs are agent-derived and human-editable, and the split is visible in the UI: **Effort** from the task graph, **Confidence** from packet provenance, **Impact** partly from the CIA blast radius. **Reach is human-only** — nothing in the system knows it. |
| **VD9** | RICE is **advisory**. No threshold, no block, no warning, no auto-resolution ([ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)). It stays a **separate object from the risk score** — a high-value/high-risk feature must never render as high-value/safe. **No DORA or cycle-health scoring.** |
| **VD10** | **`repo_handoff` is not recyclable.** Its only producer, `_approve_level_1_decision`, is a byproduct of approving the level-1 gate, not an independently-callable agent step — there is no "just re-run the producer" without re-doing an irreversible human decision. `POST .../decision` with `decision="recycle"` on a `repo_handoff`-backed approval is a `400` naming the reason (fix the handoff by revisiting level-1, not by recycling). Closed 2026-09-06, mid-session B1, after `tasks/01` surfaced the gap; extracting a separately-callable "just the derivation" helper (considered) was rejected as scope creep this unit did not sign up for. |
| **VD11** | **`feature_intent` is not recyclable.** Its producer, `_create_ticket_feature_intent`, is triggered by an inbound ADO webhook, not invoked on demand by our own job queue under normal circumstances — recycle is scoped to packet types with an on-demand agent producer only. `POST .../decision` with `decision="recycle"` on a `feature_intent`-backed approval is a `400` naming the reason. Closed 2026-09-06, mid-session B1. **Only `feature_spec` (`_run_feature_planning`), `test_plan` (`cmd_build`) and `deployment_view` (`_cmd_infra_audit_inventory`) get real regeneration in `tasks/02`** — `ux_intent` has no agent producer at all (Steps 4/5 already cover it as `customer_upload`/`absent`), and `repo_handoff`/`feature_intent` are excluded by VD10/VD11. |

---

## Review Notes

**Read these now, not at review time.**

1. **Every existing `status` reader must keep working untouched.** The regression is a well-meaning
   refactor that teaches one dispatch branch about `decision`. Enumerate the branches that read `status`
   and assert none of them changed.
2. **`hold` must leave `status` at `pending` and the row in the queue.** An implementation that resolves
   the approval and records `hold` in the new column has removed the item from everyone's queue while
   appearing correct. Assert the row still appears in `GET /api/approvals` and still ages.
3. **A reason is mandatory for `reject`, `kill` **and** `recycle`.** The existing reject path already
   requires one (`reject_approval` raises on empty); the two new rejecting verbs must not slip through a
   different code path that does not.
4. **Recycle must not cascade — assert it.** Seed a packet with a derived downstream packet, recycle the
   upstream, and assert the downstream is untouched: same id, same version, no regeneration job enqueued.
5. **Recycle costs money.** It re-runs an agent. It must be a deliberate action in the UI, never the
   default landing spot for a reviewer who meant "reject" — and never automatically retried.
6. **`approve_with_conditions` enforces nothing, deliberately.** The conditions travel with the packet
   and are shown to downstream signers. If the implementation grows a check that verifies a condition,
   that is a different feature needing its own ADR.
7. **No RICE threshold, anywhere.** `grep` for any comparison of a RICE score against a constant. There
   must be none — not a block, not a warning, not a sort that hides low scores.
8. **RICE and `BlastRadiusScore` must not merge.** No blended number, no shared field, no UI element
   that renders one value combining both. Assert they are two objects in the response.
9. **Reach must be human-only.** An implementation that derives or defaults Reach from anything has
   invented a number nobody can justify. Assert it starts empty and requires human entry.
10. **A versioned score must not be overwritten.** Re-scoring writes a new version. Fetch the score a
    decision was made against and assert it is still retrievable after a re-score.
