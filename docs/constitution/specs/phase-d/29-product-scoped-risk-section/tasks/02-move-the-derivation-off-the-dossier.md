# Task 02 — Move §11's derivation off the dossier; stop deriving §10

**Spec:** [phase-d/29](../spec-plan.md) · **ADR:** [0136](../../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
**Session:** A (second of two). **Do not start until every one of `tasks/01`'s criteria is verified
with real output** — this task deletes the old path.
**Migration:** none (VD8). **New tests:** none (K7).

---

## ⚠️ Before you start

- Confirm from [status/agent-context.md](../../../../../status/agent-context.md) that `tasks/01` is
  done and its criteria were verified. **If they were not, stop and say so.**
- Read **ADR 0136 §1, §2 and §4**, this spec's **Review Notes 3, 5, 6 and 7**, and
  `agent_core/agents/product_import.py::derive_product_sections_from_inputs` in full — you are adding
  a section to it, not writing a second function beside it.
- **Settle first and tell the user which you chose:** whether §11 joins the existing
  `PRODUCT_DESCRIPTION_SECTIONS` loop with a per-section input-document switch, or is a clearly named
  second loop **inside the same function**, sharing its one up-front LLM client and its skip/upsert/
  staleness tail. Either is acceptable; a *second entry point* is not (VD1/VD4 — one derivation path).
  §11's inputs differ from 01/03/12's, so `_load_product_incident_inputs` is loaded separately either
  way — and only when it is actually needed.
- **Closed, do not re-open:** no new trigger or command (VD4); no §10 replacement producer (VD5); the
  reliability digest is not an input (VD3); rows are not deleted or reset (VD9).

## Steps

1. **Wire §11 into `derive_product_sections_from_inputs`.** Same four steps, all reused unmodified:
   `assemble_input_document("11", incident_connections=…)` → `compute_input_digest` →
   skip when the stored digest matches → `BaselineDeriver` + `upsert_baseline_section` +
   `recompute_section_staleness` on a real version move. **No new trigger and no new call site** — the
   function's two existing callers (`run_product_import` and `cmd_onboard_repo`'s DB-direct branch)
   now cover §11 too.
2. **Skip §11 entirely when the corpus is empty** across every connection (Review Note 3): no draft,
   no row, no model call, no exception. Return it in the result as skipped with a reason that says
   *empty corpus*, distinct from *digest matched* — the two are different facts and the
   implementation log needs to tell them apart.
3. **Delete §11's and §10's derivation from `cmd_open_dossier`** (`agent_core/cli/dossier.py`): both
   `_derive_dossier_baseline_section` calls, the helper itself if nothing else calls it, the
   `assemble_input_document` / `structural_artifacts` calls that fed them, and the now-unused imports.
   **Keep** `state["11"]` / `state["10"]` and the `build_runs` lookup — the dossier's own section
   state machine and `waiting_for_build` are not part of this change, and `tasks/03` needs that
   lookup.
4. **Keep `cmd_open_dossier`'s credential hard-fail** (Review Note 6): Change Impact still needs a
   model and still exits 1 without one. Do not relax it because the baseline derivation left.
5. **Remove `PRODUCED_BY["10"]`'s deriver label** (VD7) and leave `"10"` in `BASELINE_SECTIONS` so the
   ingest and hand-authoring paths keep working. Make `assemble_input_document` **raise** for
   `section == "10"` with a message naming ADR 0136 §2 — an input document for §10 is now a bug, and
   it must fail loudly rather than return a stale shape.
6. **Remove the now-dead §11 `change_impact`/`incident_records` branch** from
   `assemble_input_document` and its kwargs if nothing else uses them; check `structural_artifacts`
   first, which shares the signature.
7. **Reconcile the docs the `docs_sync` hook names** — at minimum `map/01-feature-map.md`'s
   *Derives baseline* rows (both the onboarding row and F8's dossier row), `map/03-runtime-flows.md`'s
   dossier-open flow, and `map/04-data-contracts.md`'s `baseline_sections` note, all three of which
   currently say 11/10 are derived per dossier open and point at gap G4b as open.

## Evaluation Criteria

Verify each with **real printed output**.

1. **The headline:** a second derivation with **no incident-file change** returns `skipped: True` for
   §11 with `version` **unchanged** — verified against a **two-connection** fixture *and* a
   **single-connection** fixture (VD1's "one path, always"). Print both runs' results and both
   versions.
2. A changed incident postmortem **does** move §11: `version` increments by exactly 1 and
   `recompute_section_staleness` ran. Print the before/after row.
3. A product with **no incident files anywhere** derives no §11 row, raises nothing, and reports the
   empty-corpus skip distinctly from a digest-match skip. Print the result for a fresh fixture.
4. **Opening two dossiers in one repository leaves §11's and §10's `version` untouched.** This is the
   gap being closed — print both versions before and after two `cmd_open_dossier` runs.
5. `grep -n "assemble_input_document\|_derive_dossier_baseline_section" agent_core/cli/dossier.py`
   returns **nothing**. Paste the command and its empty output.
6. `assemble_input_document("10", …)` raises, with ADR 0136 §2 named in the message. Print the
   traceback's final line.
7. `cmd_open_dossier` with no model configured still exits **1** with the Change Impact credential
   error. Print the exit code and stderr.
8. A repo onboard **with no LLM credential configured** still fails the way phase-d/28 left it — the
   credential hard-fail moved to the product derivation and did not disappear, and §11 joining it
   does not change that. Print the exit code.
9. Every doc section the `docs_sync` hook named is reconciled; list them and what changed in each.
10. `uv run pytest` — **do not run it**; state the count as owed to the user.
