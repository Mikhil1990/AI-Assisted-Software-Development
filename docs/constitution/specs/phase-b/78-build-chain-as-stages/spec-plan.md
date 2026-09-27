# Spec Plan: the build chain's own signals — a PR, a build-backed test gate, a recorded merge decision — answer the Implementation, Verification and Release readiness gates

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U35** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S5** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0216](../../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md)
§2's Implementation/Release readiness rows (reviewed and closed for this spec 2026-09-27 — see the
ADR's third Review section).
**Builds on:** [phase-b/75](../75-stage-handover-and-section-signatures/spec-plan.md) (`section_artifact_ready`,
`stage_gate_passed` — this spec adds branches to both, it does not add a second dispatch), the
already-built merge ledger ([phase-b/51](../51-close-waits-for-merge-gate-decisions/spec-plan.md),
ADR 0179) and the closing go/no-go (D5/D10).
**Status:** `built` · 2026-09-27 · unit U35 · one session, `tasks/01`, no migration. EC5 (`uv run
pytest`) was **waived by the owner** (2026-09-27, "tests not required") rather than run — the
77+78 batched suite pass never executed; EC1–EC4 verified with real signals and the closure review
(2026-09-27) re-verified the code paths by reading and corrected this spec's ADR premise (see ADR
0216's Correction 2026-09-27: `dossiers.pr_url` is request-origin and write-once — a non-PR
originated request's `ui_review` approve deadlocks until the owner rules on the fix; recorded in
map/05's approve row).

---

## Start here

- **What this delivers, in one sentence:** the three must-exist/pass checks the build chain already
  produces the data for — Implementation's "an actual PR", Verification's "test plan and results
  produced against a real build", Release readiness's "every live repo's merge decision recorded"
  plus the closing go/no-go — are read by `section_artifact_ready`/`stage_gate_passed` instead of
  being trivially `True`. **No new approval type, no new packet type, no migration, no SPA change**
  (`request_stages_view`'s `passed` field has no consumer yet — S7's job, same as phase-b/75).
- **The session unit is the whole spec — one task file, one session** (one migration-free task; the
  two-condition grouping rule does not bind a single task).
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
  first edit and report the real count; do not trust a number in this file.
- **What is genuinely true today, verified 2026-09-27 against source:**
  - `section_artifact_ready("implementation", …)` (`_helpers.py:1622-1623`) returns `True`
    unconditionally — the one must-exist column ADR 0216 §2 names that has never been wired
    (recorded by phase-b/74's Start Here and phase-b/75's Start Here as "S5's job").
  - `section_artifact_ready("verification", …)` already requires
    `_test_coverage_build_evidence(conn, org_id, dossier.get("pr_url"))` to be non-`None`
    (`_helpers.py:1624-1628`, built by phase-b/75), and that function reads build evidence keyed off
    a real build run against `pr_url` — a `test_coverage` gate is already unreachable before a PR
    exists. **Nothing here needs to change**; this spec only confirms it (VD3) rather than silently
    assuming it, since the contract names it as part of this step's acceptance.
  - `dossier_merge_gate_ledger` (`_helpers.py:4043-4118`, phase-b/51/ADR 0179) already computes, per
    live `repo_handoff`, whether that repo's `feature_build_pr` decision is `decision_recorded`
    (approved or rejected — never "merged", ADR 0153 §4). `_maybe_open_closing_gate`
    (`_helpers.py:4121-4186`) already opens a second `feature_scope` approval (Business
    Stakeholder, or the Product Manager fallback per ADR 0151 §1) only once that ledger and every
    other gate has resolved. Both already exist and already gate the dossier's own close; neither is
    read by `stage_gate_passed`, which is why `REQUEST_STAGES["release_readiness"]["signers"]` is
    `[]` and the stage always reads `passed: True`.
  - `feature_build_pr`'s persona is already `tech_lead` (`RATIFIED_PERSONA_APPROVAL_GATE`-adjacent
    map, `_helpers.py:2172`) — that is Release readiness's "Tech Lead: merge" signer, already
    correct; it is Implementation's *separate* "Tech Lead: the change" signer (ADR 0216 §2) that has
    no backing gate anywhere in this codebase.
  - The ADR's third Review closes the question of whether to build that missing Implementation
    signer now: **no** — `feature_build_pr` is typically resolved *after* Verification (a Tech Lead
    merges once tests pass), so reusing it for Implementation's gate would make Implementation wait
    on an event that routinely happens after the stage that must follow it (ADR 0216 §4's strict
    ordering), and inventing a second, new Tech Lead approval type is new product surface with no
    owner statement asking for a second sign-off point. This spec does not build it. The slot stays
    `signers: []`, unchanged from phase-b/74.

## Verified Decisions

Implementation-shape only — the ADR's third Review already closed the product-shape questions (see
that Review section). These are this spec's own calls, editable in place with a dated note if a
later step needs to revise one.

- **VD1 — Implementation's readiness check is `bool(dossier.get("pr_url"))`, nothing more.**
  `section_artifact_ready`'s `"implementation"` branch currently short-circuits to `True` before
  reaching any check; it becomes the one-line PR-presence read, the same shape every other branch
  in that function already uses. No signer is added — the Tech Lead slot stays deferred (Start Here,
  ADR Review).
- **VD2 — Release readiness gets a bespoke branch in `stage_gate_passed`, not a signer-list
  entry.** Neither of its two real conditions fits the generic
  `(persona, kind, gate_type, section, conditional, order)` tuple: the merge decision is per-repo
  and multi-valued (`dossier_merge_gate_ledger` returns a list), and the closing gate has no
  `gate_type`/`section` of its own (it is a second `feature_scope` approval on the same run,
  distinguished by being the *second* one — `_maybe_open_closing_gate`'s own convention). This
  mirrors how `section_artifact_ready` already special-cases Verification's two-artifact check
  outside the generic signer loop (phase-b/75 VD1). `REQUEST_STAGES["release_readiness"]["signers"]`
  stays `[]`; `stage_gate_passed`'s dispatch gains an explicit `if stage_key == "release_readiness":`
  branch before the generic signer loop, mirroring the existing `if not signers: return True`
  shortcut it replaces for this one key.
- **VD3 — Release readiness "passes" on *decision recorded*, not on a positive outcome.**
  `dossier_merge_gate_ledger`'s own `decision_recorded` state already conflates approved and
  rejected (a killed repo still "decided" — ADR 0153 §4, "merged" is never read); the closing gate
  mirrors that: `status != "pending"` (approved *or* rejected/killed), not `status == "approved"`.
  A feature the owner kills at go/no-go still closes the request — it does not strand Release
  readiness forever `passed: False`. This is a real, deliberate asymmetry from `_stage_gate_approved`
  (which *does* require literal `"approved"` for `ux_intent`/`security_review`/`ui_review` — those
  gate what happens *next*, whereas Release readiness's own must-exist is "the decision exists", ADR
  0216 §2's own wording) — named here so a future reader does not "fix" it into strict-approved.
  With no live `repo_handoff` at all, the ledger check is vacuously true (mirrors
  `_maybe_open_closing_gate`'s own `if not handoffs` early return elsewhere in this file).
- **VD4 — Verification needs no code change; this spec records the confirmation as its own
  Evaluation Criterion rather than silently trusting the ADR Review's prose.** No signer, no branch,
  no migration — `section_artifact_ready("verification", …)`'s existing `pr_url`-gated
  `_test_coverage_build_evidence` read already makes the stage's readiness build-order-correct.
- **VD5 — no migration.** Every read is against data the build chain already produces
  (`dossiers.pr_url`, `repo_handoff` packets, `feature_build_pr`/`feature_scope` approvals). If a
  future step needs a stored pointer this spec does not have, that is a scope surprise to report at
  session close, not to quietly add here.

## Steps

1. **`tasks/01`** — wire VD1 into `section_artifact_ready("implementation", …)`; add the VD2/VD3
   bespoke branch to `stage_gate_passed` for `"release_readiness"`; update the block comment above
   `REQUEST_STAGES` (`_helpers.py:1428-1448`) and the two per-stage inline comments (Implementation's
   "Tech Lead: the change... not fabricated here" note, Release readiness's "not sequenced here, S5's
   job" note) to say what this spec actually did and did not build, so a future reader does not
   re-discover the same ordering conflict from scratch; confirm VD4 with a fixture/script check
   (no code change expected).

## Review Notes

A naive read of "build chain as stages" can pass while missing the real regressions:

- **Do not wire the Implementation stage's Tech Lead signer** by reusing `feature_build_pr` — the
  ADR's third Review names exactly why (the ordering conflict with Verification) and rules this out
  for this spec. Building a second Tech Lead approval type is a further, separate decision, not a
  sub-task here.
- **Release readiness must pass on a *rejected* merge decision and a *killed* go/no-go, not only on
  approved ones** (VD3) — a test that only exercises the happy path will pass while leaving a killed
  feature's request permanently `passed: False`, which is the opposite of what "decision recorded"
  means everywhere else this ledger is read.
- **Do not touch `_maybe_open_closing_gate` or `dossier_merge_gate_ledger` themselves.** Both already
  work and already gate the dossier's real close; this spec only adds a second reader
  (`stage_gate_passed`), the same non-destructive addition phase-b/75's `tasks/02` made for Design.
- **A dossier with zero live `repo_handoff` packets must not get stuck at `passed: False`** for
  Release readiness — the vacuous-true case (VD3) needs its own check, not just the populated case.

## Evaluation Criteria

1. `section_artifact_ready("implementation", dossier, conn, org_id)` returns `False` for a dossier
   with no `pr_url` and `True` once `pr_url` is set — fixture/script check, before/after.
2. `stage_gate_passed("release_readiness", dossier, conn, org_id)` returns `False` while any live
   repo's merge decision is unresolved or the closing go/no-go is still pending, and `True` once
   every live repo's decision is recorded (approved **or** rejected) and the closing gate is
   resolved (approved **or** rejected/killed) — exercised against a fixture dossier at each
   intermediate state, including the zero-handoff case (VD3).
3. `stage_gate_passed("verification", …)` is confirmed (not re-derived) to already return `False`
   before a PR exists and `True` only once build evidence backed by a real `pr_url` exists — a
   fixture/script check demonstrating the existing behavior, satisfying the contract's "tests signed
   only after the build" without a code change (VD4).
4. `grep -n "signers: \[\]" agent_monitoring/api/_helpers.py` still shows exactly the Intake,
   Implementation (Tech Lead slot) and Release readiness entries — Release readiness's `signers`
   list itself is unchanged by this spec (VD2: the fix is in `stage_gate_passed`, not the table).
5. `uv run pytest` passes at the recorded baseline count; any pre-existing failure is named, not
   silently absorbed.
