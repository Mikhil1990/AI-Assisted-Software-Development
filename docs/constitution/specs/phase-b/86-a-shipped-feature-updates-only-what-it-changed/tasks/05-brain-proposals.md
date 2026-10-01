# Task 05 — brain proposals from the signed record, one card per changed section

**Spec:** [phase-b/86](../spec-plan.md) · ADR 0154 §2–§3, ADR 0235 §4, ADR 0237 §1 · VD9–VD11, VD14, VD15 · session C · no migration

## ⚠️ Before you start

- Session B is verified and logged.
- Read the spec's **Review Notes 6, 9, 15**, VD9–VD11, VD14, VD15.
- **The section is not written at close.** A proposal lives only on its card (ADR 0237 §1).
  Approve/reject is `tasks/06`.
- Candidates are exactly `01`, `03`, `12`, `02`, `04`, `06`, `08`. The model key is `baseline_deriver`
  (class D). No config change, no new key (K6 not asked).
- Every op's `evidence` must be a verbatim line of the signed-record input; code drops the rest.
- No test (K7). No commit or push (K8).

## Steps

1. Add the four `SECTION_SHAPES` entries VD10 lists to `agent_core/baseline_ops.py:364-370`.
2. New prompt pack `agent_core/prompts/close_proposals/` (`system.md` with `<!-- prompt_version: 1 -->`,
   `propose.md`). The prompt gives the section's headings, its current text, and the signed record.
   It asks for ADR 0170 ops only where the record states a change, with `evidence` quoting the
   record. For §06 it asks for one line per scenario naming the repo-docs `workflows/<slug>` page key,
   never the steps.
3. New module `agent_core/close_proposals.py::propose_close_amendments(conn, org_id, product_id,
   signed_record, client=None) -> dict` (VD9), importing nothing from `agent_monitoring.api`. In
   `cmd_close_update`, render `signed_record` from `_helpers._assemble_decision_record`, the ratified
   dossier sections, the signed `feature_spec` and the session digest. In the module, for each candidate call the
   model once, parse with `baseline_ops.validate_ops`, drop ops whose evidence is not verbatim, and
   `apply_ops` against the current text (or `""`). If the text is unchanged, record `no change`.
4. For 01/03/12 with a change, run `brain_claims.check_text` on the proposed text (VD14); a failure
   puts `{"error": …}` in `claim_checks`.
5. In `cmd_close_update`, open the card as VD11 states: skip rule first, then `create_section_ratification_approval` with the
   `close_proposal` payload, including `diff = _helpers.prose_diff(before_text, <version>,
   proposed_text, "proposed")`.
6. Call steps 3–5 from `cmd_close_update` after the repo-docs half. Fill `cards_opened` and `failures` in the
   JSON line (VD15).

## Evaluation Criteria

The DB after session B. The model is stubbed for criteria 1–4 and 6, and the real key is used for
criterion 5.

1. A signed record stating "the app must run offline" and a stub returning one `add` op for §02
   (`Technical Constraints`, evidence = that sentence) open exactly **1** pending
   `section_ratification` card. It has `arc42_section = 02`, `persona = architect`, `target_version =
   0`, `assigned_to` = the org's architect or else the earliest admin, and `close_proposal` with
   `proposed_text`, `diff`, `evidence` and `claim_checks = null`. No `baseline_sections` row for 02
   exists (query pasted).
2. A stub op whose evidence is not in the record is dropped. `dropped_ops = 1`, and with no other op
   no card opens.
3. **No stated change → nothing.** A stub returning no ops for every section opens 0 cards and writes 0
   `baseline_sections` rows (counts before/after pasted).
4. **Idempotent** (VD15). Running `close-update` twice on the same dossier leaves exactly the cards of
   the first run (count pasted). A second dossier proposing into the same section opens its own card.
5. **A real proposal, §01, with the real key.** On a personalAgent dossier whose signed spec states a
   scope change, a §01 card opens whose `claim_checks` carries the U42 marks. Paste the card's
   `patch_data`. A §06 proposal, if one is produced, contains `workflows/` and no step table (grep
   pasted).
6. **Shapes left alone.** `apply_ops` on the stored 01/03/05/11/12 texts with an empty op list returns
   them byte-identical, and `REPAIR_PROMPTS == {"12-repair", "prose-repair"}`.

## Blast radius

| Touched | Path:line | Who else reads it | Proof it is unaffected |
|---|---|---|---|
| `SECTION_SHAPES` | `agent_core/baseline_ops.py:364-370` | `BaselineDeriver.derive` (`agent_core/baseline_deriver.py:518-521`), U42 `plan_claim_actions` (`agent_core/brain_claims.py:428`), `REPAIR_PROMPTS` | Criterion 6; existing keys untouched |
| `check_text` | `brain_claims.py` (from `tasks/02`) | `check_brain_claims` | Writes nothing |
| `create_section_ratification_approval` | `agent_monitoring/db_sqlite.py:519` | staleness, Re-sign, claim-actions | Called, not edited; `close_proposal` is an extra `patch_data` key |
| `prose_diff` | `agent_monitoring/api/_helpers.py:2589` | `_merge_baseline_fields` | Called, not edited |
| New module + prompt pack | `agent_core/close_proposals.py`, `agent_core/prompts/close_proposals/` | none | No other pack edited (K9); `grep -n "agent_monitoring.api" agent_core/close_proposals.py` prints nothing |
| Inbox / Product | ADR 0211; `pages/product/sections.tsx` | every user | A proposal card is a product-level `section_ratification` card like the others |

**Failure:** one section's model failure opens no card for it; the others proceed and the job exits 1
naming it (VD15). **What the user sees:** a sign-off card in the accountable person's Inbox; the section
on Product unchanged. **Backends:** no store function added. **Docs to reconcile:** the `docs_sync`
sections for `baseline_ops.py`; `map/` in `tasks/07`.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Start `tasks/06` only after all six
criteria are verified.
