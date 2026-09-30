# Task 03 — a signature made before its flags returns as needs re-signing; the one test

**Spec:** [phase-b/85](../spec-plan.md) · ADR 0236 §3 · VD9, VD15 · session B · no migration

## ⚠️ Before you start

- Session A is done and its log entries are written.
- There is no separate job, command or deploy step for the re-check (owner #34). It happens inside
  `check_brain_claims`, right after a row with a `not_found` claim is written.
- `agent_monitoring/staleness.py` is **not edited** and `recompute_section_staleness` is **not
  called** here. VD9 calls the store functions `mark_ratification_stale`,
  `find_open_section_ratification` and `create_section_ratification_approval`, and imports
  `staleness._substitute_flag` and `staleness.reliability_digest_patch_data` as they are.
- A section whose claims are all `found` or `not_checked` is never touched.
- The one test named below is owner-approved (#36). No other test (K7). No commit or push (K8).

## Steps

1. **Return flagged signatures (VD9).** In `agent_core/brain_claims.py`, add
   `return_flagged_signatures(conn, org_id, section_row, check_row)` and call it from
   `check_brain_claims` right after an insert whose `claims_json` has at least one `not_found` claim.
   - It selects the approved, non-stale ratifications from `list_resolved_section_ratifications` that
     meet all three conditions:
     - snapshot version equals `check_row["section_version"]`;
     - `resolved_at` is earlier than `check_row["checked_at"]`;
     - no open gate for `(section, persona, version)`.
   - For each, it calls `mark_ratification_stale`, then `create_section_ratification_approval` with
     VD9's arguments.
   - It returns the count, which goes into the step detail.
2. **The one test** `tests/test_brain_claims_leave_sections_alone.py` (VD15). It uses a temp SQLite DB
   and a stub client whose replies make every claim `found`. It seeds a product with §01/§03/§12 and one
   approved ratification per section, then runs `check_brain_claims`. It asserts the three VD15 facts.

## Evaluation Criteria

Scratch SQLite DB, seeded as in `tasks/02`, plus an approved §12 `section_ratification` at the current
version with `resolved_at` earlier than the check.

1. After `check_brain_claims` flags §12, that ratification has `stale = 1` and
   `stale_against_version` = the current version. Exactly **1** new `pending` `section_ratification`
   exists for §12, with the same `persona`, the same `assigned_to`, `target_version` = the current
   version, and `supersedes` = the old id. Paste both rows.
2. A second `check_brain_claims` with nothing changed leaves exactly 1 pending gate and no new stale row
   (count query pasted).
3. For a §03 whose claims are all `found`, its approved ratification keeps `stale = 0` and no gate is
   opened.
4. A §12 ratification whose `resolved_at` is later than the flagging row's `checked_at` (signed after
   the flags were shown) is untouched: `stale = 0` and no new gate.
5. **Readers unchanged.**
   - `_merge_baseline_fields`'s output for a dossier's §12 artifact is JSON-identical before and after
     criterion 1 (diff pasted).
   - `benchmark._section_signer` returns the same `(persona, assigned_to)` before and after.
   - *Corrected 2026-09-30 (session C, owner ruling):* the returned signature shows as the new pending
     sign-off card in the Inbox. `GET /api/products/{id}/baseline` `has_stale_ratification` is unchanged
     (`false`) — the Product-list flag reads `ratified_against_version < version`, which a returned
     signature does not move. Measured in session B.
6. **A digest-matched redraft still writes nothing.** Call `derive_product_sections_from_inputs` with
   unchanged inputs after criterion 1. It leaves `version`/`content_hash` unchanged, adds 0
   `section_claim_checks` rows, and opens 0 gates.
7. `uv run pytest tests/test_brain_claims_leave_sections_alone.py -q` prints `1 passed`.
8. `git diff --stat agent_monitoring/staleness.py` prints nothing.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Start `tasks/04` only after all eight
criteria are verified.
