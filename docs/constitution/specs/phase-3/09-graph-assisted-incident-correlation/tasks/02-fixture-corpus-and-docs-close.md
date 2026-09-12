# A9 · tasks/02 — Fixture corpus end-to-end, prompt-surfacing confirmation, docs close

## ⚠️ Before you start

- `tasks/01` must be done and its Evaluation Criteria verified first — this task adds no new
  matching logic, only a fixture corpus proving `tasks/01`'s path end to end, a confirmation that
  `match_basis` reaches the correction prompt with no template edit, and the doc/map/status
  reconciliation every code-lane session owes (CLAUDE.md §9).
- Read `agent_core/agents/code_correction.py:180-210` in full — `past_incidents_json` is built
  from `record.model_dump_json(indent=2)` for each `IncidentRecord`. VD6 states this already
  serializes `match_basis` with **no template change**; this task's job is to confirm that by
  test, not to add a `{{MATCH_BASIS}}`-style placeholder or otherwise touch the prompt template.
- Read `docs/constitution/product/map/04-data-contracts.md`'s `IncidentRecord` field list
  (currently: `title`, `date`, `severity`, `summary`, `files`, `commit`, `postmortem_path`,
  `matched_files`, plus `enrichment` from A8) before editing it.
- Record the `uv run pytest` baseline before the first edit (should match `tasks/01`'s closing
  count if no time has passed).
- K7: the fixture test named below is this task's one acceptance criterion. No other tests
  without asking.

## Steps

1. Build a small fixture corpus: 2–3 fixture postmortem `.md` files (frontmatter + body, following
   `test_incident_learning.py`'s existing fixture convention — read that file first and match its
   style rather than inventing a new one) and a fixture edge list / `CodebaseMap` instance
   representing a small dependency graph, covering at minimum: one exact-path match, one
   basename-only match, and one graph-neighbour-only match (one hop) and one file that is
   deliberately two hops away and must **not** match. Name the fixture files so their purpose is
   obvious (e.g. `fixture_postmortem_graph_neighbor.md`) and state in a comment or docstring that
   this is a constructed fixture graph, not this repo's real `codebase-map.json` (VD7).
2. Write one integration-style test that runs `IncidentLearningAgent().execute(context)` against
   the full fixture corpus in one pass (not one test per postmortem) and asserts the resulting
   `context.past_incidents` list's `matched_files` and `match_basis` match the corpus's intended
   shape exactly — this is the "verified against fixtures" claim this spec is allowed to make;
   name it as such in the test's docstring.
3. Write one test — or add to the one above — that takes an `IncidentRecord` with a non-empty
   `match_basis` (from the fixture run, or constructed directly), runs it through
   `code_correction.py`'s prompt-building path (or calls `record.model_dump_json()` directly and
   asserts `"match_basis"` and `"graph_neighbor"` appear in the resulting JSON string, whichever
   is the smaller, more direct check), and confirms the value reaches the string that would be
   substituted into `{{PAST_INCIDENTS}}` with no code change to the template itself. State
   explicitly in the test or a completion note that `code_correction.py`'s prompt template file
   was not edited — confirm via `git diff --stat` naming which prompt file (if any) was touched
   (expected: none).
4. Reconcile `docs/constitution/product/map/04-data-contracts.md`: add `match_basis` to the
   `IncidentRecord` field list, its type (`Dict[str, str]`), default (`{}`), and its three-value
   vocabulary (`exact_path` / `basename` / `graph_neighbor`) in the Status vocabularies table or
   the field-list bullet, whichever the existing entry for `IncidentRecord` uses (currently the
   bullet list at the file's `IncidentRecord:` line — extend it there, do not create a new
   section).
5. Follow whatever the `docs_sync` PostToolUse hook names for the files this task actually
   touches — that list is the reconcile set, not a suggestion. If it names
   `docs/architecture/blocks/incident-learning.md` or similar, reconcile that too.
6. Flip this spec-plan's **Status** line to `built · <date> · pytest <count>`.
7. Update `docs/roadmap/unit-catalog.md`: move A9 out of the open-units table into a closed detail
   note (mirroring A8's/A10's closure notes), naming ADR 0125 and this spec, and stating plainly
   that verification is fixture-based — real-world precision against a genuine `incidents/`
   directory remains an open, named follow-up (do not let this line read as "fully verified").
8. Append one dated entry to `docs/status/phase-3-implementation-log.md` — this is a spec-lane
   unit (spec `phase-3/09`), and CLAUDE.md §9/§10 route a spec-lane diary entry to
   `docs/status/<phase>-implementation-log.md`, the same ledger A6/A7/A8 already used, **not** the
   `agent-context` stream ledger. Cover both this task and `tasks/01` if not already recorded,
   naming files touched, the test count before/after, and stating explicitly that verification is
   fixture-based (VD7) with real-postmortem verification named as unverified.
9. Run `uv run python scripts/spec_status_rollup.py --write`.

## Evaluation Criteria

- [ ] The fixture-corpus test passes and asserts on the actual `matched_files`/`match_basis`
      shape for each of the four fixture cases (exact, basename, one-hop, deliberately-unmatched
      two-hop) — not merely that the list is non-empty.
- [ ] The prompt-surfacing test confirms `match_basis` content reaches the serialized
      `IncidentRecord` JSON with no prompt template file touched — verified by `git diff --stat`
      showing no change under any `agent_core/prompts/` path.
- [ ] `uv run pytest` passes at or above the `tasks/01` closing count.
- [ ] `docs/constitution/product/map/04-data-contracts.md` names `match_basis`, its type, default,
      and vocabulary.
- [ ] `git grep -n "Status:" docs/constitution/specs/phase-3/09-graph-assisted-incident-correlation/spec-plan.md`
      shows `built` with today's date and the closing pytest count.
- [ ] `uv run python scripts/spec_status_rollup.py --check` exits 0 after the `--write` run.
- [ ] `docs/roadmap/unit-catalog.md` no longer lists A9 among the open units, and its closure note
      states the verification is fixture-based.
- [ ] Exactly one new dated entry appended to `docs/status/phase-3-implementation-log.md` for this
      spec (verify by reading the diff — not two entries, none left in
      `docs/status/agent-context.md`, and no `direction-wedge.md` line).

## Out of scope for this task

- Any change to the matching logic itself (`tasks/01`, already done and verified).
- Any change to `agent_core/cli/correct.py`, its refusal gate, or any prompt template file.
- Verifying against a real `incidents/` directory or real production postmortems — named as this
  spec's own unverified follow-up, not required to close it.
