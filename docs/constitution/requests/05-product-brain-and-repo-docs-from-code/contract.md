# Contract — request 05

The 2026-09-30 discovery session recorded the product-shape decisions as ADRs
[0231](../../../decisions/0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md)–[0235](../../../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md)
and split the work into units U41 → U42 → U43. Each unit's own Mode A session writes its steps and
acceptance rows here, one unit at a time, following [the template](../_template/contract.md). U41's
rows were recorded in its spec ([phase-b/84](../../specs/phase-b/84-repo-docs-from-the-code/spec-plan.md))
before this file carried unit rows. U43's rows come with its own Mode A session.

## U42 — the brain checked against the code

**Date:** 2026-09-30 · **Statements covered:** #30–#37 (all dispositioned in statements.md) ·
**Spec:** [phase-b/85](../../specs/phase-b/85-the-brain-checked-against-the-code/spec-plan.md)

### Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | The acceptance case is "pause and exclusions live in one place" flagged not found in code; EventSink itself is marked found | #30; evidence § U42 sweep (EventSink exists at `5b9fd8a`) | Flag the whole EventSink entry — false at HEAD, trains false alarms | ADR 0236 §1 |
| C2 | Code checks names, routes and env vars against verified repo-docs links. AI judges where/how claims only by citing repo-docs lines, and code verifies the citations. Three marks: found / not found / not checked | #31; evidence (a): the audit extractor drops claims with no literal | A code-only keyword rule — false alarms on common words | ADR 0236 §2 |
| C3 | Marks live in a new table keyed by section version (migration 0069), read through the card's existing section lookup | #32; evidence: gates opened inside drafting | Gate `patch_data` (needs a staleness edit); `wiki_pages` cache (leaks into wiki readers) | VD |
| C4 | The check is its own step after the repo docs are written: end of setup, end of Re-run understanding | #33; evidence: drafts precede docs on a first read | Check when the card opens — slow, failure on the card | VD |
| C5 | No ship-time job. The next understanding run checks unchecked versions, and a signature made before its flags returns as needs re-signing through the stale-signature store calls | #34 | Operator command; deploy step | ADR 0236 §3 |
| C6 | Keep as a plan / remove is applied by code through the change-list applier, in one submit and one new version, which is then signed | #35; evidence: no human text-edit path exists | Record only, next redraft honours it; flags with no buttons | ADR 0236 §4 |
| C7 | Model key `brain_claims` (class B); added field `claim_checks` + route `claim-actions`; one test `tests/test_brain_claims_leave_sections_alone.py` | #36 (K6, K3, K7) | Reuse `audit_promises` (couples the audit's tuning to this check) | VD |

### Steps and acceptance criteria

| Step (spec/task) | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| phase-b/85 `tasks/01` | where the marks are kept | 1 | Table `section_claim_checks` exists on SQLite; its 4 store functions are on both backends; tenant-scoped | `tasks/01` criteria 1–3 |
| phase-b/85 `tasks/02` | "anything the code doesn't back is flagged" | 2 | On personalAgent `5b9fd8a`, §12's `EventSink` is found with its link, and the pause/exclusions claim is not found citing the collector/mapper lines | `tasks/02` criterion 2 (real key) |
| | | 3 | No false alarm: at least one other backed claim is found; every other not-found is shown to be unbacked | `tasks/02` criterion 3 |
| | | 4 | A failed or cut-off check writes no marks and exits 1; nothing reads as "all found" | `tasks/02` criterion 7 |
| | | 5 | Section rows and approvals are byte-identical after a check | `tasks/02` criterion 10 |
| phase-b/85 `tasks/03` | "the EventSink §12 re-check" | 6 | A §12 signature made before the flags becomes stale with exactly 1 new card for the same person; re-running changes nothing; an all-found section keeps its signature | `tasks/03` criteria 1–4 |
| | | 7 | The request page and who-to-ask are unchanged; a digest-matched redraft still writes nothing | `tasks/03` criteria 5–6; `uv run pytest tests/test_brain_claims_leave_sections_alone.py -q` → `1 passed` |
| phase-b/85 `tasks/04` | "flagged before I sign" | 8 | The sign-off card shows the flags above the section text; Approve stays enabled; the Dossier/request page is unchanged | `tasks/04` criteria 3, 5, 6 |
| phase-b/85 `tasks/05` | the signer decides | 9 | One Apply makes one new version, withdraws the old card, opens one new card, and makes no model call | `tasks/05` criterion 1 |
| demo | the scenario | 10 | On app.vyomgrid.com after a deploy the owner asks for: admin clicks Re-run understanding on personalAgent; §12 shows Needs re-signing; its card flags the "one place" claim and shows EventSink found | owner demo (Walk: admin, the EventSink §12 re-check) |

### Out of scope

- Sections 05 and 11 — §05 parts come from U41's folder pages; §11 is incident evidence.
- Which later steps read the marks — Section B (ADR 0231 §5).
- Checking a close-time update — U43 with D19 decides whether its close pass calls the check.
- A Postgres run of `0069` — the owner's own harness (as U41 VD21).
