# tasks/07 (session D) — a gate points at its artifact; a stale approve is refused

**Stream `frontend-ux` (backend). No migration.** Touches `agent_monitoring/api/_helpers.py`,
`agent_monitoring/api/_app.py`. **Depends on sessions B and C** — reuses the shared empty-gate check
(tasks/03) and needs the card branches sessions A–C already render.

## ⚠️ Before you start

- Read ADR 0214 §1–§3 in full, and the spec's VD10–VD11, Review Notes 5–6.
- Read `_approve_section_ratification` (`_helpers.py:4139-4172`) — the existing precedent for a
  stale-version refuse: it compares the section's current `version` against the version stored at
  gate-open (`target_version`) and raises `ValueError` on mismatch, which the route already turns into
  409 (`_app.py:4251`). `test_coverage`/`ui_review`/`feature_spec_build`'s pointer check copies this
  pattern exactly — do not invent a new mechanism.
- Read `_test_coverage_build_evidence`/`_test_coverage_test_plan` (near `_helpers.py:4373-4396`) and
  the §03 card's spec-packet binding (`Dossier.tsx:313-319`, evidence.md) — today nothing binds a
  pending gate to the packet version it opened against.
- Record the test baseline. Do not add tests (K7).

## Steps

1. At gate-open (`_open_persona_gate` for `test_coverage`; the `ui_review`/`feature_spec_build`
   opening call sites), add `patch_data.artifact_refs: [{kind, id, version}]` — version = the
   artifact's stored version, or a sha256 of its stored content where it has none. Keep the existing
   frozen copy (`build_evidence`, `test_plan`, etc.) only as the "version at open" record — the card
   (tasks/08) reads the artifact's *current* stored version through the pointer, not this copy.
2. Bind the §03 card the same way: when a §03/§11/§12 gate opens while a `feature_spec` packet exists,
   record `{kind: "feature_spec", id, version}` in the same `artifact_refs` shape.
3. Extend the shared empty-gate check from tasks/03 (`approve_approval`, `_helpers.py:5243`+) with a
   second branch for gates carrying `artifact_refs`: if any ref's version no longer matches the
   artifact's current stored version, raise the same `ValueError` shape, worded "it changed — look
   again". The approve body must carry the `artifact_refs` version the signer was shown (add it to
   the approve request schema for these gate types); mismatch → refuse before dispatch.

## Evaluation Criteria

Scratch script, temp DB, a `test_coverage` gate opened against one build-evidence version, then the
evidence re-produced (a second build run) before approving.

1. `uv run pytest` identical before/after.
2. Gate-open stores `artifact_refs` with the version at open; the card's read-path (verified in
   tasks/08) is not yet required to change here — this task is the backend pointer + check only.
3. Approving with the **stale** version the signer was shown (before the second build) → 409 "it
   changed — look again".
4. Approving with the **current** version → 200.
5. A gate with no artifact change since open still approves normally (no false 409).
6. `git diff --stat` matches this task's Touches list.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (steps, criteria + signals,
test counts, files, where tasks/08 starts). Update `map/` rows the `docs_sync` hook names. Do not
flip the spec Status line — tasks/08 owns it.
