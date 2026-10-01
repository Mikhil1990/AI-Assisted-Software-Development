# Task 06 — the card holds the proposal: approve writes and ratifies, reject writes nothing

**Spec:** [phase-b/86](../spec-plan.md) · ADR 0237 §1, ADR 0113, ADR 0047 §5, ADR 0168 · VD12–VD14 · session C · no migration

## ⚠️ Before you start

- `tasks/05` is verified and logged.
- Read the spec's **Review Notes 7–10** and VD12–VD14.
- Approve runs **existing** functions in VD12's order: refuse if moved → point the card at the next
  version → upsert → `recompute_section_staleness` → marks copy → `_approve_section_ratification`.
  `staleness.py`, `upsert_baseline_section`, `_withdraw_stale_section_ratifications` and
  `_approve_section_ratification` are **not edited**. `_approve_section_ratification` stays the only
  writer of `ratified`.
- Only a card whose `patch_data` has `close_proposal` takes the new path. Every other section card
  approves and rejects exactly as today.
- No test (K7). No commit or push (K8).

## Steps

1. In `agent_monitoring/api/_helpers.py`, add `_approve_close_proposal(conn, approval, org_id,
   resolved_by)` implementing VD12 steps 1–5. Route to it from the resolve dispatch (`:6562-6563`)
   when `close_proposal` is in `patch_data`, after `_require_section_ratification_approver`.
2. In the reject branch (`:6647-6680`), for a `section_ratification` with `close_proposal`, resolve it
   `rejected` after the approver check and return before `withdraw_product_notes`.
3. In `agent_monitoring/frontend/src/pages/Approvals.tsx`, add VD13's sub-branch to
   `isSectionRatification`: the "Proposed after … shipped" heading, evidence lines, Before → After
   from `close_proposal.diff`, the proposed text, and `ClaimChecksPanel` (controls hidden) for
   01/03/12. The section fetch's 404 is not an error here, and the version-mismatch check uses 0 for
   an absent row. Add the `close_proposal` type to `api.ts`.

## Evaluation Criteria

The DB after `tasks/05` criteria 1 and 5 (a §02 card on a new section; a §01 card on an existing
signed §01).

1. **Reject writes nothing** (Review Note 10). Reject the §01 card. The §01 row's `text`,
   `content_hash`, `version` and `status`, its approvals other than this one, and its active product
   notes are identical before and after (diff pasted). The card is `rejected`.
2. **Approve on an existing section.** Open a fresh §01 proposal and approve it. §01 has `version + 1`,
   `text = proposed_text`, `status = ratified`, `ratified_against_version` = the new version. The
   earlier approved §01 signature is `stale = 1`. **0** pending §01 cards remain (Review Note 8). The
   approval carries a snapshot of the new text. Rows pasted.
3. **Approve half-done recovers** (Review Note 7). Patch `_approve_section_ratification` to raise once
   and approve a proposal. The section is at the new version, and the card is still `pending` with
   `target_version` = that version and was not withdrawn. Remove the patch and approve again: it
   ratifies.
4. **The fresh signature is not returned** (Review Note 9). After criterion 2, run `agent-cli
   understand-product`. The new §01 version's `section_claim_checks` row is the one copied at approve,
   and the new signature keeps `stale = 0` with no new card.
5. **New section.** Approve the §02 card. A §02 row now exists: `version = 1`, `status = ratified`,
   `produced_by = close:<dossier id>`.
6. **Moved section refused.** Open a §01 proposal, then redraft §01 (Re-run understanding with changed
   inputs). The proposal card is `withdrawn` with decision `stale` (ADR 0168). A proposal whose
   `target_version` no longer matches is refused with the existing "open a fresh gate" message and
   writes nothing.
7. **Other cards unchanged.** An ordinary §12 card (no `close_proposal`) approves and rejects with the
   same row effects as before the change. Its card DOM, the Dossier page and the request page's §12
   artifact are identical (screenshots + `_merge_baseline_fields` JSON diff pasted). The proposal card
   shows the heading, evidence, Before → After and (for §01) the claim panel (screenshot to
   `evidence/`).
8. `git diff --stat agent_monitoring/staleness.py agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py`
   prints nothing.

## Blast radius

| Touched | Path:line | Who else reads it | Proof it is unaffected |
|---|---|---|---|
| Resolve dispatch | `agent_monitoring/api/_helpers.py:6562-6563` | every `section_ratification` approve | Criterion 7 |
| Reject branch | `_helpers.py:6647-6680` | section / profile / patch rejects | Criterion 7; only the `close_proposal` case returns early |
| `_approve_section_ratification` | `_helpers.py:4960-4995` | every section sign-off | Called, not edited (criterion 8) |
| `upsert_baseline_section` + ADR 0168 withdraw | `agent_monitoring/db_sqlite.py:2914-3041` | drafting, ingest, claim-actions | Called, not edited |
| `recompute_section_staleness` | `agent_monitoring/staleness.py:66-111` | drafting, ingest, claim-actions | Called, not edited |
| `update_approval_patch_data` | `db_sqlite.py:956`, `db_postgres.py:912` | existing callers | Called, not edited |
| Card | `agent_monitoring/frontend/src/pages/Approvals.tsx:299`, `:916-941`; `api.ts` | every card | Criterion 7 |
| `/approvals/{id}/delta`, `SectionDelta` | `agent_monitoring/api/_app.py:4561-4620` | stale cards | Not rendered for a proposal card |
| Who-to-ask, request page | `agent_monitoring/benchmark.py:94-104`, `_helpers.py:2605-2629` | routing, request page | They read the ratification the unchanged ratify path writes (criterion 7) |

**Failure:** criterion 3 (recoverable, never half-signed); criterion 6 (refused, nothing written).
**What the user sees:** on approve, Product shows the section signed at its new version; on reject,
nothing changes. **Backends:** no store function added or edited; the owner runs Postgres.
**Docs to reconcile:** the `docs_sync` sections for `_helpers.py` and `Approvals.tsx`; `map/` in
`tasks/07`.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`, naming session C done.
