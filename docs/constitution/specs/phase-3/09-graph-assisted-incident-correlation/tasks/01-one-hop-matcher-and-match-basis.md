# A9 · tasks/01 — One-hop graph matcher, `match_basis`, `CodebaseMap` load/degrade

## ⚠️ Before you start

- Read [ADR 0125](../../../../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md)
  in full and this spec plan's **Verified Decisions** VD1–VD5 and VD8, and **Review Notes** 1–3.
- Read `agent_core/agents/incident_learning.py` **in full**. Read
  `agent_core/context/codebase_map.py::CodebaseMap.trace_dependencies` and `::get_relevant_edges`
  in full — confirm `trace_dependencies([f], max_depth=1)` returns exactly the one-hop neighbour
  set of `f` (both directions; the adjacency it builds is already bidirectional, see the comment
  at `codebase_map.py:83`) before writing any new traversal code. Read
  `agent_core/agents/product_understanding.py:310-335` for the existing precedent on loading a
  `CodebaseMap` instance from `repo_root / "codebase-map.json"` and degrading when the file is
  missing or has zero edges.
- **This task does not touch `agent_core/cli/correct.py` or any other file's refusal logic.** If
  you find yourself editing a gate, threshold, or `if not context.past_incidents` anywhere, stop —
  VD5 explicitly rejects this.
- **This task does not touch `agent_core/integrations/observability/` or `IncidentRecord.enrichment`.**
  That is unit A8/ADR 0124, already built and orthogonal (Review Note 5).
- Record the `uv run pytest` baseline before the first edit.
- K7: you may add/extend the unit tests named in Evaluation Criteria below — they are acceptance
  criteria, not net-new coverage. No other tests without asking.

## Steps

1. In `agent_core/context/context_bus.py`, add to `IncidentRecord` (immediately after
   `matched_files`):
   ```python
   match_basis: Dict[str, str] = Field(default_factory=dict)
   ```
   Import `Dict` if not already imported in that file's typing imports.
2. In `agent_core/agents/incident_learning.py::IncidentLearningAgent.execute`, load a
   `CodebaseMap` once per run, the same way `ProductUnderstandingAgent` does: resolve
   `map_file = repo_root / "codebase-map.json"`, construct `CodebaseMap(map_file)`. If the file is
   absent or `codebase_map.data.edges` is empty, graph-adjacency matching contributes nothing for
   this run — do not raise, and do not add a blind-spot note for this (a missing map is not a
   per-postmortem problem; `ProductUnderstandingAgent`'s own confidence-note path already reports
   a graph-blind run elsewhere).
3. Replace the existing matching block:
   ```python
   matched = sorted(
       f for f in files
       if f in candidate_files or Path(f).name in candidate_basenames
   )
   ```
   with a version that, for each `f` in `files` not already caught by exact-path or basename,
   additionally checks graph adjacency: `f in codebase_map.trace_dependencies([f], max_depth=1) &
   candidate_files` when the map has edges. Build `match_basis: Dict[str, str]` alongside
   `matched`, one entry per file in `matched`, valued `"exact_path"` when `f in candidate_files`
   (checked first — exact takes priority when more than one basis would apply to the same file),
   else `"basename"` when `Path(f).name in candidate_basenames`, else `"graph_neighbor"`.
4. Pass `match_basis=match_basis` into the `IncidentRecord(...)` construction alongside the
   existing `matched_files=matched`.
5. Confirm no other call site constructs `IncidentRecord` directly with a hard-coded field list
   that would now need updating (`grep -rn "IncidentRecord(" agent_core/ tests/` and check each
   result) — the field's default (`{}`) means only this one production call site needs the new
   argument.

## Evaluation Criteria

- [ ] A fixture postmortem whose `files` entry is byte-identical to a candidate file still
      produces `match_basis == {"<file>": "exact_path"}` — run the existing
      `test_incident_learning.py` suite unmodified and confirm it is still green (no behaviour
      change for any postmortem shape that predates this task, byte-for-byte on `matched_files`).
- [ ] A fixture postmortem file whose basename matches a candidate but whose full path differs
      produces `match_basis == {"<file>": "basename"}`.
- [ ] A fixture postmortem file that is one graph hop from a candidate file — via a fixture
      `CodebaseMap`/edge list constructed in the test, not a real `codebase-map.json` — and
      matches by **neither** exact path nor basename, produces a `matched_files` entry for that
      file with `match_basis[<file>] == "graph_neighbor"`. State explicitly in the test or its
      docstring that the graph is a fixture, not this repo's real map (VD7 / Review Note 4).
- [ ] A fixture postmortem file that is **two** hops away (not one) from any candidate file does
      **not** match by graph adjacency (confirms VD1's width is enforced, not accidentally
      unbounded via `trace_dependencies`'s own `max_depth` default of 2).
- [ ] A record with one file matching by `exact_path` and a second file (same postmortem) matching
      only by `graph_neighbor` produces a `match_basis` dict with both distinct values present —
      not collapsed to one label (Review Note 1).
- [ ] With no `codebase-map.json` on disk (or a fixture with zero edges), the exact-path and
      basename matches still work exactly as before, `match_basis` contains only
      `"exact_path"`/`"basename"` values, and `execute()` raises nothing (Review Note 3).
- [ ] `git diff --stat` after this task names only `agent_core/agents/incident_learning.py`,
      `agent_core/context/context_bus.py`, and the test/fixture files added.
- [ ] `git diff --stat -- agent_core/cli/correct.py` is empty (VD5, Review Note 2).
- [ ] `uv run pytest` passes at or above the recorded baseline.

## Out of scope for this task

- Any change to `agent_core/cli/correct.py` or `agent_core/agents/code_correction.py` (that
  confirmation-only check is `tasks/02`).
- The fixture postmortem corpus proving this end to end through `IncidentLearningAgent.execute`
  against a realistic multi-file scenario, and the docs/map/status close-out (`tasks/02`).
- `IncidentRecord.enrichment` / A8 (untouched, orthogonal).
