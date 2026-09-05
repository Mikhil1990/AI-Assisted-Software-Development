# Task 01 — rename the connection document, retarget materialization, and settle the collision rule

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D9 · **Governing ADR:** [0096](../../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) §1/§6 · **Migration:** `0043`

## ⚠️ Before you start

- Read ADR 0096 **in full**, and the spec's Review Notes 1 and 2 — both name regressions that this
  task, specifically, is the place to introduce.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**. Say so if yours differs.
- Read, before writing: `agent_core/agents/onboarding.py::RepoOnboarder.materialize` (the whole
  method); `agent_monitoring/db_sqlite.py::set_repo_connection_product_rules_override` and its
  `db_postgres.py` twin; `agent_monitoring/db.py`'s two export lists; `agent_monitoring/api/_app.py`
  — `api_repo_product_rules_action` and the `has_product_rules_override` key in the onboarding-state
  response; `agent_core/cli/onboard.py` wherever it passes `product_rules_override`.
- **Migration numbering:** D8's spec owns `0040`–`0042`. This is `0043`. Check
  `agent_monitoring/migrations/versions/` before you name it — if `0043` is taken, the D8 lane moved
  and you should say so rather than picking `0044` silently.
- **The destination path is decided, not a choice.** `.sdlc-agent/AGENTS.md`, hidden folder, file
  named `AGENTS.md`. Collision: `.sdlc-agent-vyomgrid/`, then `-2`, `-3`, … A task that reads like a
  fork on this is a defect.

## Steps

1. **Migration `0043`.** Rename `repo_connections.product_rules_override` → `repo_profile` (text,
   nullable, semantics unchanged) and add `repo_connections.repo_profile_version` (text, nullable —
   the content hash, populated from `tasks/04` onward). Both backends. **No new table.** Downgrade
   restores the old column name.
2. **Store functions.** `set_repo_connection_product_rules_override` → `set_repo_connection_repo_profile`
   in both backends, plus a `get_` counterpart returning body and version. Update the two lists in
   `agent_monitoring/db.py`. No call site may keep the old name — Success Criterion 2 greps for it.
3. **Collision resolution, as one pure helper.** Add a function that takes the tree root and returns
   the folder to use: `.sdlc-agent` if absent or if this runtime created it (marked by a sentinel file
   inside it), otherwise `.sdlc-agent-vyomgrid`, then `-2`, `-3`, … until free. **Pure and testable
   against a temp dir** — it takes a path, not a connection.
4. **Retarget `materialize`.** Replace the `constitution/product/product-rules.md` write with the
   resolved `<folder>/AGENTS.md`, and **remove the `not local_checkout` guard** — a local checkout is
   the common case and the one that most needs the profile (Review Note 1). The chosen folder name is
   returned in `materialize`'s result dict so later steps and the plugin address the same path.
   Rename the `product_rules_override` parameter to `repo_profile` throughout the call chain,
   including `run()` and `agent_core/cli/onboard.py`.
5. **Never stage it.** Audit every `git add` on the path this touches and confirm none can reach the
   materialized file. The `product_rules` progress step's `notify(...)` payload renames to
   `repo_profile` and reports the resolved folder.
6. **API and SPA rename.** `has_product_rules_override` → `has_repo_profile` in the onboarding-state
   response; `POST .../product-rules` → `POST .../repo-profile`, keeping its `template` | `skip`
   actions; the `Settings/OnboardingPanel.tsx` checklist row renames with it.
   `STARTER_PRODUCT_RULES_TEMPLATE` is left in place for now — `tasks/03` replaces its contents.
7. **Map rows.** `docs/constitution/product/map/` — the contract row for the connection document and
   the module edge for `materialize`. This is a surface and contract change, so the map edit is
   mandatory, not optional.

## Evaluation Criteria

- `uv run alembic upgrade head` then `downgrade -1` then `upgrade head` succeeds on SQLite with no
  error, and the column is `repo_profile` after the final upgrade.
- `grep -rn "product_rules_override" agent_core/ agent_monitoring/ vscode_extension/` returns **0**.
- A local-checkout onboard against a scratch git repo produces `<root>/.sdlc-agent/AGENTS.md`, and
  `git status --porcelain` in that repo shows it as `??` (untracked) — **not** `A ` and not absent.
  Paste the real `git status --porcelain` output in the log.
- With a pre-existing `.sdlc-agent/` directory the helper returns `.sdlc-agent-vyomgrid`; with both
  present, `.sdlc-agent-vyomgrid-2`. Verify against a temp dir and show the values.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The document's *contents* (`tasks/03`) — this task moves an existing body to a new path under a new
name and changes not one word of it. Editing (`tasks/04`). The guardrail writer (`tasks/06`).

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` — spec, this task file, Steps done,
criteria with their real signals, pytest before/after, files touched, the map rows updated, and where
`tasks/02` starts. Stream `agent-context`, named in that entry. No stream-ledger entry, no
`direction-wedge.md` line.
