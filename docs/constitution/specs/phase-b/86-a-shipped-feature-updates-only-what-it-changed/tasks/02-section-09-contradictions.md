# Task 02 — §09 contradictions marked by the brain-claim check

**Spec:** [phase-b/86](../spec-plan.md) · ADR 0237 §3 · VD3, VD14 (the `check_text` refactor) · session A · no migration

## ⚠️ Before you start

- `tasks/01` is verified and logged.
- Read phase-b/85's VD3–VD5 and VD9: §09 reuses them. The model never sees marks; code decides.
- §09 claims are built **by code** (no extraction call). The record text is never rewritten, and
  §09 gets **no** keep/remove: the claim-actions route's 01/03/12 allowlist stays as it is.
- The `check_brain_claims` refactor into `check_text` must not change a single mark on 01/03/12.
- No test (K7). No commit or push (K8).

## Steps

1. In `agent_core/brain_claims.py`, split the per-section body of `check_brain_claims` (`:509-540`)
   into `check_text(conn, org_id, product_id, arc42_section, text, client) -> dict` returning
   `{claims_json, limits_json, docs_fingerprint}` and writing nothing (VD14). `check_brain_claims`
   calls it and keeps its own store writes, reuse rules and `return_flagged_signatures` call.
2. Handle `09` in `check_brain_claims` after `SECTIONS` (`:33`): when a §09 row exists, build one
   `where` claim per entry (`unit_key` = heading, `quote` = the `Decision:` text; `not stated` → no
   claim), run the VD4 citation check through `check_text`, insert the row with
   `arc42_section="09"`, and call `return_flagged_signatures` as for any section.
3. In `agent_monitoring/frontend/src/pages/Approvals.tsx`, when the card's section is `09`, render
   `ClaimChecksPanel`'s `not_found` group under the heading "The code docs say otherwise" and hide its
   keep/remove controls and Apply button.

## Evaluation Criteria

Scratch DB from `tasks/01` plus U41 repo-docs pages for connection 1, with a stubbed model.

1. With repo docs whose contracts page says "all data is stored in SQLite" (verified link) and a §09
   decision "Use Postgres for all storage", the stub citing that line as `contradicted` yields one
   `section_claim_checks` row, `arc42_section = 09`, with that claim `not_found` and the cited line.
   Paste the row.
   *Corrected 2026-10-01 (owner #51):* as first written this criterion could not pass — the two
   sentences share no word, so U42's candidate rule never showed the line to the model. With VD3's
   widened §09 candidates it must pass as written, and additionally: (a) a contracts-page line
   sharing no word or stem with the decision is among the call's candidate lines (paste the
   candidate list); (b) `candidate_lines` for a 01/03/12 claim returns the same list as before
   (paste one before/after).
2. The §09 sign-off card (open one with `POST /api/baseline/sections/{id}/ratification`) shows
   "The code docs say otherwise" with the cited line, no Keep/Remove/Apply controls, and Approve
   enabled (screenshot to `evidence/`).
3. `POST …/baseline/09/claim-actions` returns `4xx` and writes nothing (row counts pasted).
4. §09's `text` and `content_hash` are identical before and after the check.
5. **U42 unchanged.** Re-run phase-b/85 `tasks/02` criterion 2 (personalAgent `5b9fd8a`, real key):
   the §12 marks — `EventSink` found, the "one place" `where` claim not_found — are the same claims with
   the same marks as the stored phase-b/85 evidence.
6. `uv run pytest tests/test_brain_claims_leave_sections_alone.py -q` prints `1 passed`.

## Blast radius

| Touched | Path:line | Who else reads it | Proof it is unaffected |
|---|---|---|---|
| `check_brain_claims` | `agent_core/brain_claims.py:493` | end of setup (`agent_core/cli/onboard.py`, after `run_understanding`), Re-run understanding | Criteria 5–6 |
| `check_text` (new) | `brain_claims.py` | `tasks/05` | — |
| `section_claim_checks` rows | U42 store functions | section lookup `claim_checks` field (`agent_monitoring/api/_app.py:2887-2902`) | A 09 row is read the same way |
| Claim-actions route | `_app.py:2918` | the card | Not edited (criterion 3) |
| Card panel | `Approvals.tsx:916-927` | every `section_ratification` card | Only the `09` sub-case changes; a §12 card renders as before (criterion 2 companion screenshot) |

**Failure:** as U42 VD7: no row on failure, the step reports `error`, the card reads "Claims not
checked yet". **Backends:** no store function added. **Docs to reconcile:** none here (`tasks/07`).

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`, naming session A done.
