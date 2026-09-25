# tasks/04 (session B) — four cards, and close session B

**Stream `frontend-ux`. SPA only.** Touches `agent_monitoring/frontend/src/pages/Approvals.tsx`.

## ⚠️ Before you start

- Read `Approvals.tsx:240-310` (the type flags and evidence parsing) and `:1035-1045`
  (`security_review`'s current static sentence) — the pattern `isTestCoverage`/`buildEvidence` sets
  up is what the four new flags/branches follow.
- Read ADR 0187 §3 for the empty-state shape (who produces it, a link) already used elsewhere on the
  page (e.g. `Dossier.tsx:321-322`'s pattern).
- `policy_guardrail`'s stored shape is `PolicyGuardrailCandidate` (`context_bus.py:116`) — rule text,
  category, rationale, implicated files. `profile_ratification`'s `patch_data` carries
  `target_versions` ({field_key: version}); join `product_profile_answers` by field key/version to
  render actual answer text (same join the ratify helper already does for `_ratified_fields`).
- Record the test baseline. Do not add tests (K7).

## Steps

1. `security_review`: replace the static sentence with a rendered `constraints` list, each entry with
   its source; empty → ADR 0187 §3 empty state naming the producer.
2. `ux_intent`: new card branch rendering the `ux_intent` list the same way; empty → same empty-state
   shape.
3. `policy_guardrail`: new card branch rendering the stored candidate (rule text, category, rationale,
   files) — render only, no producer change.
4. `profile_ratification`: new card branch rendering the answers named by `target_versions` — render
   only, no producer change.

## Evaluation Criteria

Browser-verify with session B's scratch data (one gate of each of the four types, one populated and
one artifact-less).

1. `uv run pytest` identical before/after (SPA-only).
2. Each of the four gate types renders its real content when populated; each renders the empty state
   (producer named, no Approve control, Send back / Reject present) when artifact-less.
3. `curl -s -o /dev/null -w '%{http_code}'` on approve for an artifact-less `security_review` → `409`;
   send-back on the same gate → `200`.
4. No other gate card's rendering changed.

## Close the loop

1. Reconcile `map/` rows the `docs_sync` hook names for `Approvals.tsx`.
2. Append one dated entry to `docs/status/phase-b-implementation-log.md` covering tasks/03+04
   (session B): steps, criteria + signals, test counts, files, any decision made and where recorded.
3. Do not flip the spec Status line — session D owns it.
4. State plainly anything not verified.
