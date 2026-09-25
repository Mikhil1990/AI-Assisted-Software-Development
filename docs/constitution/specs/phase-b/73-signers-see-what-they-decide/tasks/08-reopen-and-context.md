# tasks/08 (session D) — the "changed since" banner, shared reopen attach, unsigned context, and close the request

**Stream `frontend-ux`.** Touches `Dossier.tsx`, `Approvals.tsx`, `agent_monitoring/staleness.py`,
`agent_monitoring/api/_app.py`.

## ⚠️ Before you start

- Read ADR 0214 §3–§5 in full, and the spec's VD11–VD13, Review Note 6.
- Read `staleness.py::recompute_section_staleness` (`:50-90`ish, `_substitute_flag` at `:40-47`) and
  `api_open_section_ratification`'s hand-open reliability-digest attach (`_app.py:2698-2745`) — today
  the reopen path only calls `_substitute_flag`; the hand-open path also attaches the digest. Pull the
  digest-attach block into one shared function both paths call.
- Read `Dossier.tsx:321-322`'s existing empty-state pattern (naming the producer, a link) to match its
  voice for §12/§10's remaining empty states.
- Confirm where "What earlier steps learned" (ADR 0189 §3(a)) and the feature brief (ADR 0195)
  currently render, to add them to `ux_intent`/`security_review` cards without duplicating an existing
  render path.
- Record the test baseline. Do not add tests (K7).

## Steps

1. On any card whose gate carries `artifact_refs` (tasks/07) and whose pointer no longer matches the
   artifact's current version, lead the card with "changed since this sign-off was asked: vN → vM"
   and the current artifact beneath — the gate itself is never withdrawn or requeued.
2. Extract the reliability-digest attach from `api_open_section_ratification` into one function; call
   it from both the hand-open route and `recompute_section_staleness`'s reopen path, so a
   staleness-reopened §11 sign-off carries the digest exactly as a hand-opened one does.
3. Render "What earlier steps learned" and the feature brief, labelled as unsigned context, on every
   request-bound gate card that lacks them today — explicitly `ux_intent` and `security_review`.
4. Give §12 and §10 empty states the same producer-named, linked shape `Dossier.tsx:321-322` already
   uses, if either still shows a bare or unnamed empty state.

## Evaluation Criteria

Browser-verify with a scratch dossier: a `test_coverage` gate pending, then its build re-run before
approval; a §11 sign-off re-opened by staleness propagation.

1. `uv run pytest` identical before/after.
2. The re-produced `test_coverage` card leads with "changed since this sign-off was asked: vN → vM"
   and shows the current evidence beneath; approving with the old version still 409s (tasks/07),
   approving with the new one succeeds.
3. A staleness-reopened §11 sign-off's `patch_data` carries the reliability digest, matching a
   hand-opened one field-for-field.
4. `ux_intent` and `security_review` cards show "What earlier steps learned" and the brief, clearly
   set apart from the signed constraints/intent list above them.
5. §12 and §10 empty states name their producer and link to it.

## Close the loop — this session closes the spec

1. Reconcile every `map/` row the `docs_sync` hook names for the touched files, and
   `docs/product/hitl-decision-model.md` rows for any gate whose card changed across the whole spec.
2. Append one dated entry to `docs/status/phase-b-implementation-log.md` covering tasks/07+08
   (session D): steps, criteria + signals, test counts before/after, files, any decision made and
   where recorded.
3. Flip this spec's **Status** line to `built <date>`.
4. Run the close-out demo named in the spec's §Start here (the request's Scenario, walked on
   app.vyomgrid.com). Report what was shown and what could not be verified.
5. Update request 03's Steps table and, once the owner has seen the scenario and accepts it, its
   `state` — the owner ticks acceptance, not this session.
