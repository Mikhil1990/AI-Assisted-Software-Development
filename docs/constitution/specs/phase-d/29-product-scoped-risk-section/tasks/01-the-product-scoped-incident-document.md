# Task 01 — The product-scoped incident input document for §11

**Spec:** [phase-d/29](../spec-plan.md) · **ADR:** [0136](../../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
**Session:** A (first of two task files in this session; `tasks/02` follows only after every criterion
below is verified).
**Migration:** none (VD8). **New tests:** none — do not add tests (K7).

---

## ⚠️ Before you start

- Read **ADR 0136 §1** and **§ Rejected alternatives**, this spec's **Review Notes 1–4**, and
  **ADR 0135 §1** (the shape you are copying).
- Read `agent_core/agents/product_import.py:396–452` (`_connection_readme_files`,
  `_load_product_inputs`) and `agent_core/baseline_deriver.py:217–260`
  (`assemble_input_document`'s branching). **The sibling you are writing is
  `_connection_readme_files` + `_load_product_inputs`, one level down — copy their shape, their
  sorting discipline and their docstring conventions; do not refactor them into a shared generic
  helper.** Two small explicit loaders beat one parameterized one here: their filters differ
  (top-level `README*` vs. everything under `incidents/`) and the digests must be able to move
  independently.
- **This task changes no trigger and deletes no code path.** When you finish, `cmd_open_dossier` still
  derives §11 and §10 exactly as it does today. That is `tasks/02`'s job.
- Settle and state before writing: whether `get_doc_mirror_files` returns a path relative to the repo
  root (it does — `discover_doc_mirror_files` stores `path.relative_to(clone_dir).as_posix()`), so the
  incident filter is a path-prefix test on `incidents/`, not a basename test.

## Steps

1. **Add `_connection_incident_files(conn, org_id, repo_connection_id)`** beside
   `_connection_readme_files` in `agent_core/agents/product_import.py`: every `doc_mirror_files` row
   for that connection whose `file_path` is under `incidents/`, as `{"path", "text"}`, **sorted by
   path**. Return `[]` — never a missing entry — for a connection that mirrored none (Review Note 2).
2. **Add `_load_product_incident_inputs(conn, org_id, product_id)`**, the `_load_product_inputs`
   sibling: every repo connection in the org as
   `{"repo_connection_id", "remote_url", "incident_files"}`, **sorted by `repo_connection_id`** at the
   loader (Review Note 1 — `list_repo_connections` orders by `created_at DESC`). Returns
   `{"connections": [...]}`.
3. **Add the §11 branch to `assemble_input_document`**: a new `incident_connections` kwarg, and for
   `section == "11"` return the product-scoped document built from it — `{"section": "11",
   "connections": [...]}`. **Delete nothing yet:** the existing `change_impact` / `incident_records`
   branch for §11 must stay reachable until `tasks/02` removes its only caller. Gate on which kwarg
   was passed, and make the precedence explicit in the docstring.
4. **Bump `baseline/11`'s `prompt_version`** in `agent_core/prompts/baseline/11/system.md` (VD7) and
   rewrite that prompt pair for the new input shape: a standing, product-level risk and
   technical-debt list drawn from a corpus of incident postmortems across several repositories —
   **not** a single PR's impact narrative. The prompt must say that an empty or thin corpus yields a
   short section, never invented risks.
5. **Change `PRODUCED_BY["11"]`** in `agent_core/baseline_deriver.py` to a product-scoped label
   (`"baseline-deriver:product-incidents"`). Leave `PRODUCED_BY["10"]` and `BASELINE_SECTIONS` alone
   in this task.

## Evaluation Criteria

Verify each with **real printed output** — assembled documents and compared digests, not assertions
that it should work.

1. `_connection_incident_files` returns only `incidents/**` rows, sorted by path, and `[]` for a
   connection with none. Print both cases.
2. `_load_product_incident_inputs` output is **byte-identical across two calls** with the
   connection rows inserted in a different order. Print both `canonical_json` strings and show they
   match.
3. A connection with no incident files appears in the document as a named entry with an empty
   `incident_files` list — **present, not omitted**. Print the assembled document for a
   two-connection fixture where one has incidents and one does not.
4. `compute_input_digest("11", doc, prompt_version)` for that fixture is **stable across two
   assemblies** and **differs** from the digest the old dossier-scoped document produces for the same
   product. Print all three.
5. ~~Adding a third connection with **no** `incidents/` directory does **not** change the digest from
   criterion 4. Print before and after.~~ **Superseded 2026-09-15 — spec VD10.** Not met, and it
   cannot be: it contradicts Review Note 2 (a named entry for an incident-less connection puts its
   id and URL in the document, so the digest moves), and it contradicts the 01/03/12 shape this task
   mandates copying, which already behaves that way. Review Note 2 governs.
6. `load_section_prompt("11")` returns the **bumped** `prompt_version`, and the section still loads
   (the marker regex matches). Print the returned version.
7. `assemble_input_document("11", change_impact=…, incident_records=…)` — the old call shape — still
   returns the old document, so nothing is broken before `tasks/02` runs. Print it.
8. `uv run pytest` — **do not run it**; state the count as owed to the user, who will run and verify
   it at the end of the spec.
