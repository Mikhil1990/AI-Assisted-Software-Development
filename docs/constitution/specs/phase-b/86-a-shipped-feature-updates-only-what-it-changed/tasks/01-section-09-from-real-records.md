# Task 01 — §09 drafted by code from the customer's records and our repo ADRs

**Spec:** [phase-b/86](../spec-plan.md) · ADR 0154 §1, ADR 0237 §2 · VD1, VD2 · session A · no migration

## ⚠️ Before you start

- Read the spec's **Start here**, **Review Notes 11–12**, VD1–VD2, and this file's Blast radius. Read
  the last two entries of `docs/status/direction-wedge.md` and the newest entries of
  `docs/status/phase-b-implementation-log.md`.
- §09 is written **by code**. No model call, no prompt, no `SECTION_SHAPES` / `BASELINE_SECTIONS` /
  `PRODUCED_BY` entry for `09`.
- The decision-record rule is `agent_core/repo_docs.py::_decision_records` — import it. Do not write a
  second rule. The doc-mirror scope (`agent_core/agents/onboarding.py:80-160`) is not touched.
- No record in either source → no §09 row. Never write an empty §09, never delete a row.
- No test (K7). No commit or push (K8).

## Steps

1. In `agent_core/agents/product_import.py`, add `derive_section_09(conn, org_id, product_id) -> dict`
   (VD1):
   - gather, for every repo connection of the product, the mirrored paths selected by
     `_decision_records` (reading `db.get_doc_mirror_files`) and the `repo_docs_pages` rows whose
     `page_key` starts with `decisions/request-`;
   - render one entry per record as VD1 states (title, `Status:`, `Date:`, `Decision:`, `Record:`);
   - with no entry, return `{"written": False, "reason": "no decision records"}` and write nothing;
   - otherwise `upsert_baseline_section(..., arc42_section="09", produced_by="decision_records",
     input_digest=sha256(rendered text))`; when the version rose, call
     `recompute_section_staleness` exactly as `_derive_one` does after its upsert.
2. Call it at the end of `derive_product_sections_from_inputs` (`:959`), after the §11 block
   (`:1128-1135`), and add its result to the returned outcome under key `"09"` (VD2).

## Evaluation Criteria

Scratch SQLite DB with one product and two connections.

1. Seed connection 1's mirror with `docs/adr/0001-use-postgres.md` (heading `# Use Postgres`,
   `Status: Accepted`, `Date: 2026-01-02`, a `## Decision` section) and `docs/guide.md`. After
   `derive_product_sections_from_inputs`, one §09 row exists: `status = observed`, `version = 1`,
   `produced_by = decision_records`, text holding exactly **1** `## ` heading "Use Postgres" with
   Status/Date/Decision/Record lines. `docs/guide.md` is absent. Paste the row.
2. A second run with nothing changed leaves `version = 1` and `updated_at` unchanged, and opens 0
   approvals (query pasted).
3. On a fresh product with no mirrored record but one `repo_docs_pages` row
   `decisions/request-abcd1234`, §09 is written with that one entry (Review Note 11). On a product
   with neither, `SELECT COUNT(*) FROM baseline_sections WHERE arc42_section='09'` is `0`.
4. Adding a second record bumps §09 to `version = 2`, and a pending §09 card opened at v1 becomes
   `withdrawn` with decision `stale` (ADR 0168 unchanged).
5. **01/03/12/11 left alone.** For the product of criterion 1, the `text`, `content_hash`, `version`
   and `input_digest` of 01/03/12/11 are identical to a run of the same inputs with `derive_section_09`
   stubbed out (diff pasted).
6. `git diff --stat agent_core/baseline_deriver.py agent_core/baseline_ops.py agent_core/agents/onboarding.py agent_core/cli/audit.py`
   prints nothing (Review Note 12).

## Blast radius

| Touched | Path:line | Who else reads it | Proof it is unaffected |
|---|---|---|---|
| `derive_product_sections_from_inputs` | `agent_core/agents/product_import.py:959` | `run_understanding` (`agent_core/cli/onboard.py:757`), Re-run understanding, first read, new repo | Criterion 5 |
| `derive_section_09` (new) | `product_import.py` | none | — |
| `baseline_sections` §09 row | via `upsert_baseline_section` (`agent_monitoring/db_sqlite.py:2914`) | Product sections page, sign-off card, `benchmark._section_signer` | A new row is read like any section; the store is not edited |
| Doc mirror | `agent_core/agents/onboarding.py:80-160` | corpus, ranker, audit, U41 index | Not edited (criterion 6) |

**Failure:** a store error in `derive_section_09` propagates like `_derive_one`'s, and `run_understanding`
reports it; the 01/03/12/11 rows written before it stay. **What the user sees:** no §09 on Product when
there are no records (truthful absence). **Backends:** no store function added. **Docs to reconcile:**
none in this task (`tasks/07` does `map/`).

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Start `tasks/02` only after all six
criteria are verified.
