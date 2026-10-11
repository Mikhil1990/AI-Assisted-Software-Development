# Task 02 — The run chooses pages, reads them whole, fetches once more, and saves the choice

**Spec:** [phase-b/96](../spec-plan.md) · VD1, VD3–VD8, VD10–VD13 · session B · no migration

## ⚠️ Before you start

- `tasks/01` must be logged done with every criterion verified (the table, the store functions and
  `bundle["repo_docs_toc"]` exist). Reuse its scratch copy `~/.cache/vyomgrid-spec96/s96.db` and its `base_plan_context.json`.
- Read the spec's VD3–VD8, VD10–VD13, *What stays unchanged* and Review Notes 1–9, 11.
- Read `agent_core/agents/feature_planning.py` (`execute`, `_read_overflow`, `DEFAULT_USER_TEMPLATE`,
  `_parse_plan_output`), `agent_core/cli/run_inputs.py` and `agent_core/cli/plan_build.py` (`_load_planning_inputs`,
  `_apply_planning_inputs`, `_run_feature_planning` up to the submit) in full before editing.
- K9 applies: the planning prompts change. This spec is the ask; change only what VD6–VD8 name.
- **The harness.** Drive a planning run end to end against the scratch DB with
  `agent_core.cli.plan_build.build_llm_client` patched to return a stub `LLMClient` that records each call's system
  prompt, user content, `reasoning_effort` and `max_tokens`, and answers by call kind (pick / plan / reading pass)
  from a script kept in `~/.cache/vyomgrid-spec96/`. Use `cmd_level_2` on a signed `repo_handoff` of `baa206d2` for
  personalAgent if the snapshot has one, else `cmd_plan --phase analysis --dossier-id baa206d2-… --org-id <org>
  --repo-connection-id <personalAgent> --repo-path <a scratch git repo>`. Record which one you used. Both reach the
  same `_load_planning_inputs` → `_run_feature_planning` path.
- Graph first; no CLI re-index (N2). No new test (K7). No commit (K8).

## Steps

1. `agent_core/cli/run_inputs.py` — `CAPS` and `render_run_inputs` stay as they are (VD13). Add:
   - `REPO_DOCS_SLOT_CHARS = 100_000` (VD5);
   - `repo_docs_toc_lines(bundle)` → the VD4 lines, own repo first;
   - `rule_choice(bundle)` → ordered `[(key, reason)]` per VD3 (fixed of own repo and of `touches.repos`; block
     folders by `folder_path == p or startswith(p + "/")` over every repo's `realizations`; one link step from
     `links_to`, never from or to `decisions/request-*`);
   - `apply_repo_docs_choice(slots, manifest, bundle, chosen, skipped, gone, ...)` → fills `slots["REPO_DOCS"]` per
     VD8 (whole pages, order fixed → block → link → picker → plan asked; a page that does not fit goes whole to
     `OVERFLOW` under `repo_docs`, after first removing every `repo_docs` item the render put there), sets
     `slots["REPO_DOCS_TOC"]`, and rewrites the manifest `repo_docs` row with VD12's fields.
2. `agent_core/agents/feature_planning.py`:
   - `FeaturePlanningAgent(llm_client, prompt_dir=None, pick_client=None)`;
   - a `PICK_SYSTEM_PROMPT` per VD6 and the pick step in `execute` (only when `context.metadata` carries a choice
     plan with no saved row and a non-empty table of contents); validate the reply per VD6 and raise with VD6's
     message;
   - `DEFAULT_USER_TEMPLATE` gains `## Repo docs — table of contents` + `{{REPO_DOCS_TOC}}` directly above
     `## Repo docs` (static half, cache order kept); the three system prompts gain one rule for
     `## Pages still needed` (VD7);
   - after the plan call: strip and read `## Pages still needed`, fetch per VD7 from the bundle's bodies (own
     `repo_docs`, other repos' `repo_docs_toc[].pages[].body_md`), re-apply the slot, call the plan once more at most;
   - the reading pass for overflow key `repo_docs` uses VD8's 3,000-character instruction and keeps the first 3,000
     characters of each part's notes; other keys unchanged. `READING_PASS_CHUNK_CHARS` keeps its name and value.
   - record `pick_calls`, `plan_calls`, `ignored_asks`, the final chosen list on `context.metadata`.
3. `agent_core/cli/plan_build.py`:
   - build the pick client from `load_config(repo_root, agent="feature_planning")` with
     `reasoning_effort="low"`, `max_tokens=8000` (a copy; config files untouched) and pass it to the agent;
   - after `_load_planning_inputs`: on the DB-direct path with a dossier, read `get_repo_docs_choice` for
     `(org, dossier, connection)`; build the choice plan (rule or saved keys, `gone` keys) and apply it;
   - on a pick failure: the run finishes `failed` with VD6's message through the same path a `RunInputsError` uses;
   - after the plan (questions **or** spec), on the DB-direct path with a dossier: `save_repo_docs_choice` with the
     final chosen (`{key, reason, version}`) and skipped keys; the manifest row goes on the packet as today.
4. Reconcile the `docs_sync` sections; map/02 `:64` (`run_inputs.py` row), map/03 (level-2 and Design read: pick,
   fill, fetch, save), map/04 "Run inputs and the context manifest" (`repo_docs` row fields), map/01 `:85`.
5. Append the implementation-log entry.

## Evaluation Criteria

All on the scratch DB with the stub client, for request `baa206d2` and repo personalAgent unless stated.

1. **The rule.** `rule_choice(bundle)` returns exactly 22 keys: 4 `fixed` (`overview`, `contracts`, `entry-points`,
   `decisions` of personalAgent), 17 `block` (every folder page under `android/` or `backend/`), 1 `link`
   (`Mikhil1990/agentWhatsAppInterface:contracts`). No `decisions/request-*` key. `repo_docs_toc_lines` gives 41
   lines; `Mikhil1990/personalAgent:folders/android/gradle/wrapper` ends its line with `(no summary)`.
2. **One pick, one plan.** Stub pick `{"add": [], "remove": []}`, stub plan a valid Format B reply → the stub records
   exactly 2 calls: call 1 with `reasoning_effort == "low"` and `max_tokens == 8000`, call 2 the plan. The plan's user
   content holds the 41 table lines and a `### … (\`Mikhil1990/personalAgent:folders/backend/app\`` heading, and holds
   no heading for `Mikhil1990/personalAgent:workflows/backend-api-tests`. Manifest `repo_docs`: `count` 22,
   `chars_kept` 73,079, `pass_chars` 0, `pick_calls` 1, `plan_calls` 1, 19 `skipped`.
3. **The picker adds and removes.** Stub pick `{"add": ["Mikhil1990/personalAgent:workflows/android-sync-upload"],
   "remove": ["Mikhil1990/personalAgent:folders/android/gradle/wrapper"]}` → 22 chosen; the added page has reason
   `picker`; the removed page is in `skipped`.
4. **A bad pick fails the run.** Each of: an empty reply; `not json`; `{"add": ["Nope/repo:overview"]}` (also the
   other-org case — the key is not in the table); `{"remove": ["Mikhil1990/personalAgent:overview"]}` (a fixed page) →
   the run exits non-zero, stderr starts `Choosing repo-docs pages failed:` and names the cause, the stub records
   exactly 1 call, and no `repo_docs_choices` row is written.
5. **Fetch one more.** Plan reply 1 ends with `## Pages still needed` listing
   `Mikhil1990/personalAgent:workflows/backend-api-tests` and `Nope/repo:x` → exactly 3 calls (pick, plan, plan);
   the third call's user content holds the `workflows/backend-api-tests` heading; `ignored_asks` holds `Nope/repo:x`;
   the saved row lists `workflows/backend-api-tests` with reason `plan asked`; the parsed spec text has no
   `Pages still needed` heading. With plan reply 2 also asking → still 3 calls, and `ignored_asks` holds its keys with
   `second ask`.
6. **The choice is saved and reused.** After criterion 2's run, `repo_docs_choices` has 1 row for
   `(org, baa206d2, personalAgent)` with 22 chosen and 19 skipped. A second run (a questions round, or the Design run)
   makes exactly 1 call (the plan); manifest `pick_calls` 0. After deleting `folders/backend/scripts` from the scratch
   DB, the next run makes 1 call, lists it in `gone`, and the saved row has 21 chosen.
7. **A questions round still saves.** A first run on a fresh copy whose stub plan returns Format A
   (`## Clarifying Questions`) writes the row (22 chosen), though no packet is stored.
8. **Surplus, never cut.** Stub pick adds all 19 skipped keys (41 chosen, 177,872 body characters): the slot holds
   at most 100,000 body characters; `REPO_DOCS` contains no `… (cut at the cap)`; `pass_chars` equals the body
   characters of the chosen pages not in the slot; reading-pass calls for `repo_docs` = `ceil(pass_chars / 20000)`;
   with a stub pass reply of 5,000 characters, each `repo_docs` notes part in the plan prompt is 3,000 characters.
9. **Other inputs unchanged.** A scratch brief longer than 6,000 characters still makes one reading-pass call labelled
   `feature brief, the part past the cap`.
10. **Claude Code byte-identical.** `json.dumps(native._run_inputs_output(<bundle>), sort_keys=True)` equals
    `tasks/01`'s `base_plan_context.json` (`cmp` exits 0).
11. **Evidence step untouched.** `git diff --stat -- agent_core/evidence_page.py` is empty and
    `grep -n "READING_PASS_CHUNK_CHARS = 20_000" agent_core/agents/feature_planning.py` matches.
12. **No repo docs.** On a scratch DB whose org has no repo-docs pages: 1 call (the plan), manifest row
    `none: not generated yet`, no `repo_docs_choices` row.
13. **Manifest on the packet.** The `feature_spec` packet from criterion 2 has `payload_json.context_manifest`
    `repo_docs` row with keys `chosen`, `skipped`, `gone`, `ignored_asks`, `toc_chars`, `pick_calls`, `plan_calls`.
14. `uv run python -m py_compile agent_core/cli/run_inputs.py agent_core/agents/feature_planning.py agent_core/cli/plan_build.py` exits 0.
15. Related existing tests, end of session: `grep -rl "feature_planning\|run_inputs\|plan_build" tests`, then
    `uv run pytest <those files> -q`. All pass; record the line.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md` (stream `agent-context`); name what was not
  verified (a real model's pick, Postgres, a hosted run).
- map/01, 02, 03, 04 rows updated.
