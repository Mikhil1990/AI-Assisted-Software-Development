# Task 01 — `REQUEST_STAGES` replaces the persona-keyed step lists

**Spec:** [phase-b/74](../spec-plan.md) · **Unit:** U31 · **Request:** 04, step S1 · No migration.

## ⚠️ Before you start

- Read the spec plan's **Start here** and **Review Notes** in full, and [ADR 0216](../../../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md)'s
  §2 table and its Review section — the stage vocabulary and VD2's mapping are decided; do not
  re-derive or re-order them.
- Read `_helpers.py:1408-1600` (`request_sequence`, `SIGNOFF_STEPS` block through
  `stored_signoff_order`/`signoff_order_pending`) and `request_summary`'s use of `_REQUEST_SECTIONS`
  before touching either — this task repoints both, it does not rewrite their logic.
- Read `Dossier.tsx:150-200` and `2140-2200` (`SECTIONS`, `DIRECT_RATIFY_SECTIONS`, `featureStages`)
  before touching the SPA side.
- Record the test baseline (`uv run pytest`) before your first edit.

## Steps

1. **Add `REQUEST_STAGES`** to `agent_monitoring/api/_helpers.py`, next to where `SIGNOFF_STEPS`
   lives today: an ordered dict keyed by the seven stage keys (`intake`, `triage`, `analysis`,
   `design`, `implementation`, `verification`, `release_readiness`), each entry carrying `label`,
   `gate_question` (ADR 0216 §2's second column), `must_exist` (a human-readable string, not
   enforced yet — spec VD4), and `signers`: a list of `(persona, kind, gate_type_or_None, section_or_None,
   conditional: bool)` tuples, populated per the spec's VD2 table (Implementation's Tech Lead slot
   gets an empty `signers` list, not a fabricated gate).
2. **Derive, don't duplicate, the persona order.** Keep a `STAGE_OF_PERSONA` reverse map built from
   `REQUEST_STAGES` (not hand-written) so `request_sequence` can still report `stage` per step
   alongside `persona`, PM's direct-ratify section, and every existing field it returns today.
3. **Repoint `request_sequence`** to read persona/gate/section data from `REQUEST_STAGES` instead of
   `SIGNOFF_STEPS`/`DEFAULT_SIGNOFF_ORDER`. Its live-step selection, send-back parking (ADR 0185 §5)
   and grandfathering (§7) logic are unchanged — only the source of the step vocabulary moves.
4. **Repoint `request_summary`** to derive its section grouping from `REQUEST_STAGES` instead of
   `_REQUEST_SECTIONS`; delete `_REQUEST_SECTIONS`, `_LEGACY_SECTION_PERSONA`, `_LEGACY_GATE_SECTION`
   only if their content is now fully expressed in `REQUEST_STAGES` — if any legacy-shape field has
   no home in the new table, add it there rather than keeping a second list alive.
5. **Delete `SIGNOFF_STEPS` and `DEFAULT_SIGNOFF_ORDER`** once every reader is repointed; grep for
   both names to confirm zero remaining references before moving on.
6. **Serve the stage grouping to the SPA.** Add a `stages` field (key, label, order) to whichever
   response `Dossier.tsx` already fetches for a request (extend, do not add a new route) so the SPA
   never hand-derives the same table.
7. **Repoint `Dossier.tsx`'s `SECTIONS`/`featureStages`** to read the served `stages` field; delete
   the hardcoded `SECTIONS` array and `DIRECT_RATIFY_SECTIONS`'s standalone copy if it duplicates
   what the server now sends — keep `DIRECT_RATIFY_SECTIONS` only if the server field doesn't yet
   carry a per-section "direct ratify" flag; if it doesn't, add one rather than leaving a second
   hardcoded list.
8. **Grep-verify** both deletions (`SIGNOFF_STEPS`/`DEFAULT_SIGNOFF_ORDER`/`_REQUEST_SECTIONS` on
   the server; `SECTIONS` as a hardcoded array on the SPA) before calling this done.

## Evaluation Criteria

Same as the spec plan's — verify all five there, in full, before closing this task. In particular:
criterion 3 (identical live-step output before/after) needs a real before/after diff, not a claim;
run `request_sequence` (or its existing tests) against the same fixture dossier both before and
after your changes and paste the diff (or its absence) into the implementation log.
