# U4 · tasks/01 — The folder report goes breadth-first, and a part carries its own `produced_by`

**Session A.** Stream `agent-context`. **No migration.** Backend only — no SPA file is edited in this session.

This is a small session on purpose: one rewritten function, two constants, one ontology field, one
line in the interview. If you find yourself editing a route, a store function or a React file, stop.

## ⚠️ Before you start

- Read [ADR 0142](../../../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
  §1, §2 and §7, the spec's VD1–VD4, and Review Notes 1, 3, 4 and 7.
- **Closed, not choices:** breadth-first (complete each level before descending); depth **3**;
  budget **800**; the skip list is unchanged; `parts` stays **one** answer row with **no** new table
  and **no** migration; `produced_by` is an *item* field, and the answer row's own `produced_by`
  semantics do not change.
- Read before editing: `agent_core/agents/onboarding.py` (the folder-report block around
  `FOLDER_REPORT_MAX_DEPTH`, and both `build_folder_report` call sites — the `map_built` notify and
  `agent_core/cli/onboard.py`'s repo-evidence builder), `agent_core/ontology/product_ontology.v3.json`
  (the `parts` field), `agent_core/ontology/loader.py` (how `produced_by` is read today — do not
  change it), and the place in `agent_core/onboarding_interview.py` where a proposed `parts` value is
  built.
- Confirm `0056` is still the migration head, and that this session adds none.
- Do **not** run pytest. The user runs and verifies it; mark every test-count criterion "owed by the user".

## Steps

1. **Rewrite `build_folder_report` breadth-first.** Keep the signature and the return shape
   (`[{"path", "depth"}, …]`). Walk with a queue, one level at a time: list every folder at depth 1,
   then every folder at depth 2, then every folder at depth 3. Stop when the output reaches
   `FOLDER_REPORT_MAX_ENTRIES` or depth 3 is done. Keep `sorted()` ordering within a level, keep the
   `OSError` skip (a folder that will not list is skipped, never a step failure), keep the skip list.
2. `FOLDER_REPORT_MAX_DEPTH` 2 → **3**; `FOLDER_REPORT_MAX_ENTRIES` 200 → **800**. Update the block
   comment above them so it states breadth-first and cites ADR 0142 §1 rather than phase-b/41 VD13.
3. **Report truncation** (VD2). Return the count as well as the list — the simplest shape that does
   not change every caller is to keep `build_folder_report` returning the list and add a sibling
   helper (or a second return value) giving `folders_total`, the number the walk would have listed
   within depth 3 without the budget. Both `map_built` call sites write
   `folders`, `folders_truncated` (bool) and `folders_total` (int) into the step detail. Pick one
   shape and use it at both call sites; do not let them drift.
4. **`product_ontology.v3.json`**: add `produced_by` to `parts.item_fields` —
   `{"key": "produced_by", "label": "Set by", "question": "Was this label proposed by the assistant or set by a person?", "type": "enum", "enum_values": ["auto", "human"], "required": false}`.
   Leave every other field, `required`, and `consumed_by` alone. `CURRENT_ONTOLOGY_VERSION` stays 3.
5. **`onboarding_interview.py`**: every `parts` item the model proposes is stored with
   `produced_by: "auto"`. Nothing else about how proposals are stored changes — the answer row is
   still written `produced_by: "auto"` exactly as today.
6. **Do not touch** `loader.py`'s completeness count, `repos_readiness`, any route, any store
   function, `_run_loop` or `derive_product_sections_from_inputs` (VD12).

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Breadth-first, siblings never starved | Build a fixture tree whose **first** top-level folder alone contains >800 descendants within depth 3, alongside 5 other top-level folders. `build_folder_report` output contains **all 6** depth-1 paths. Paste the depth-1 slice of the output. |
| 2 | Levels complete in order | On the same fixture: every depth-1 entry appears before any depth-2 entry, and every depth-2 before any depth-3. `python3` one-liner over the output asserting the depth sequence is non-decreasing — paste it and its output. |
| 3 | Depth cap is 3 | A fixture with `a/b/c/d`: output contains `a`, `a/b`, `a/b/c` and **not** `a/b/c/d`. Paste the matching lines. |
| 4 | Budget is 800 and truncation is reported | Fixture over 800 folders → `len(folders) == 800`, `folders_truncated is True`, `folders_total > 800`. Fixture under → `folders_truncated is False` and `folders_total == len(folders)`. Paste both. |
| 5 | Skips unchanged | Fixture containing `node_modules/`, `.git/`, `dist/`, `.venv/` at depth 1 → none appear in the output. |
| 6 | A real repo reports sanely | Run it against this repository's own checkout: `jq '.steps.map_built | {n: (.folders|length), truncated: .folders_truncated, total: .folders_total}'` — or the equivalent direct call — and paste the numbers, plus the first 15 paths. |
| 7 | Ontology loads and `parts` is unchanged otherwise | `python3 -c` loading `product_ontology.v3.json` through `loader.py`: `parts` still `required: true`, item field keys are exactly `repo_url, path, role, build_command, test_command, produced_by`, and the required-field count is still **7**. Paste the output. |
| 8 | The AI still confirms nothing | A proposed `parts` answer written by the interview: its items carry `produced_by: "auto"` **and** completeness still reports `parts` as not answered. Paste the completeness JSON. (Review Note 1 — this is the regression to look for.) |
| 9 | Nothing out of scope moved | `git diff --stat` lists only `agent_core/agents/onboarding.py`, `agent_core/cli/onboard.py`, `agent_core/ontology/product_ontology.v3.json`, `agent_core/onboarding_interview.py` and docs. Paste it. |
| 10 | Suite | `uv run pytest` — **owed by the user**; state the baseline `669 passed` carried forward and that you did not run it. Name any existing assertion about depth 2 or 200 entries that you updated. |

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md` naming stream `agent-context`; the
`map/04` row for the folder-report shape and the `parts` item shape; every section the `docs_sync`
hook names; `uv run python scripts/spec_status_rollup.py --check` exit 0. Do not start `tasks/02`.
K7, K8, N18.
