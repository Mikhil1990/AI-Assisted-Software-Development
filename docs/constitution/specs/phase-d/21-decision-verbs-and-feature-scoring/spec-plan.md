# Spec Plan: Decision verbs and advisory feature scoring — kill, hold, recycle, conditions, and RICE

**Unit:** D12 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-06 · unit D12 · stream `agent-context` · pytest **653 passed, 12 skipped** (unchanged; no new tests, K7). All four task files across two sessions (B1: `01`+`02` — 2026-09-06; B2: `03`+`04` — 2026-09-06). [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md); VD1-VD11 in the spec (VD10/VD11 added 2026-09-06 mid-session B1: `repo_handoff` and `feature_intent` are not recyclable — see Verified Decisions). **`tasks/01`+`02` (session B1) are built and verified:** kill / hold / recycle / approve-with-conditions as a **separate `decision` column** (never new `status` values, `tasks/01`); **recycle re-runs the producing agent with the reason** (`feature_spec`/`test_plan`/`deployment_view` only) and writes a superseding packet, closing [approval-model.md](../../../../product/approval-model.md)'s ⬜ *no regeneration from reason* for those three types (`tasks/02`) — `repo_handoff`/`feature_intent` refuse recycle outright (VD10/VD11); no cascade (Review Note 4). **`tasks/03`+`04` (session B2) are now built and verified:** a versioned, insert-only `feature_scores` row (migration `0046`) with Effort/Confidence/Impact deterministically derived (no LLM) and independently human-editable, Reach human-only with no default anywhere, `rice` `NULL` until Reach is entered, kept a strictly separate object from `BlastRadiusScore`; rendered at the `feature_scope` gate (never `level_1_decision`, VD7) with per-input source labels, no threshold/badge/colour/sort; the SPA's `DecisionActions` component brings all six verbs to every approval card, with `recycle` behind its own confirmation naming the producing agent. **Unit D12 is complete — nothing left in this spec.** Depends on [phase-d/19](../19-typed-handoff-packets/spec-plan.md) `tasks/01` only; independent of [phase-d/20](../20-mandatory-packet-inputs/spec-plan.md). See [status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) 2026-09-06 entries (four: B1 `tasks/01`, B1 `tasks/02`, then B2 `tasks/03`+`04` combined).

---

## Start here

This spec adds four new decision verbs—kill, hold, recycle, and approve‑with‑conditions—by introducing a separate `decision` column, leaving the existing `status` values untouched. A `recycle` verb re‑runs the producing agent with the reviewer’s reason, finally consuming that reason. Business Stakeholders now see an advisory RICE score at the worth‑it gate, which never blocks and is kept separate from the risk score. The changes close two long‑standing gaps: the approval model’s lack of regeneration from a reason and the absence of any feature‑value scoring.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | one (`decision` column) | The verb, and what the verb *does*. `recycle` recorded in a column but regenerating nothing is the half-feature the spec exists to avoid shipping |
  | **B2** | `03` + `04` | one (the score table) | `04` renders exactly what `03` computes; either alone is half a feature |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-decision-column-and-the-verb-set.md) — the `decision` column, the six verbs, the resolve path and the reason rules | one |
| [`02`](tasks/02-recycle-regenerates-from-the-reason.md) — recycle re-runs the producing agent with the reason and supersedes | none |
| [`03`](tasks/03-the-rice-score-and-its-derived-inputs.md) — the versioned RICE row and its three agent-derived inputs | one |
| [`04`](tasks/04-rice-at-the-worth-it-gate-and-the-docs-reconcile.md) — RICE at `feature_scope`, the verb UI, and the two product docs reconciled | none |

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

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
