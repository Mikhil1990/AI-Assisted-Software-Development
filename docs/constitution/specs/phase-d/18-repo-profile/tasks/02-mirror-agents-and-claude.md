# Task 02 — mirror the customer's own `AGENTS.md` and `CLAUDE.md`

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D9 · **Governing ADR:** [0096](../../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) §3 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0096 §3 and [ADR 0075](../../../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
  **in full** — the mirror's custody boundary (documentation roots plus a *named* set of top-level
  files, never an arbitrary source file) is the thing this task widens by exactly two names and
  nothing more.
- Record `uv run pytest` before your first edit.
- Read, before writing: `agent_core/agents/onboarding.py` lines 18–100 —
  `DOC_MIRROR_EXTENSIONS`, `DOC_MIRROR_MAX_FILE_BYTES`, `DOC_MIRROR_TOPLEVEL_PREFIXES`,
  `discover_doc_mirror_files` — and `agent_core/hosted_client.py::post_docs_mirror_files`.
- **This task adds no migration, no table and no route.** `doc_mirror_files` already stores arbitrary
  customer markdown with no `status` and no `ratified_*` columns, and that is correct and stays.
- **Two names, not a category.** `agents` and `claude`. Widening `DOC_MIRROR_EXTENSIONS` to catch
  `.cursorrules` is explicitly **out of scope** and is recorded as an accepted gap, because the
  allowlist is what keeps arbitrary non-documentation text out of the mirror.

## Steps

1. `DOC_MIRROR_TOPLEVEL_PREFIXES` becomes `("readme", "contributing", "changelog", "agents",
   "claude")`. Update the module docstring above it to say **why** the two new names are there — the
   subtraction set (`tasks/03`) and the contradiction check (`tasks/05`) both need them — so the next
   reader does not take them for stylistic drift.
2. Confirm by reading, not by assuming, that the root-glob branch of `discover_doc_mirror_files`
   already covers them: `.md` is in `DOC_MIRROR_EXTENSIONS`, the glob is `clone_dir.glob("*")`, and
   matching is `path.name.lower().startswith(...)`. If any of those is not true, fix the branch rather
   than special-casing the two names.
3. **Do not mirror our own materialized file.** `tasks/01` writes `<folder>/AGENTS.md` into the tree,
   and `discover_doc_mirror_files` runs on that same tree. Exclude the resolved folder from the walk
   explicitly — mirroring our own draft back as "customer documentation" would poison the subtraction
   set in `tasks/03` with its own output. **This is the defect this task is most likely to ship.**
4. Record in the run's mirror stats how many of the discovered files were `agents`/`claude` files, so
   `tasks/03` and `tasks/05` can tell "they have one" from "they do not" without re-walking.
5. Reconcile whatever the `docs_sync` hook names, and the `map/` row for the mirror's discovery scope.

## Evaluation Criteria

- Against a scratch tree containing `README.md`, `AGENTS.md`, `CLAUDE.md`, `notes.md` and
  `.sdlc-agent/AGENTS.md`: `discover_doc_mirror_files` returns exactly the first three, and **not**
  `notes.md`, and **not** the file under `.sdlc-agent/`. Paste the returned path list.
- The stats dict reports the agents/claude count, and it is `2` for that tree.
- A file over `DOC_MIRROR_MAX_FILE_BYTES` named `AGENTS.md` is skipped and counted in
  `skipped_oversize`, exactly as any other oversized file — the two new names get no special treatment.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Reading the mirrored files (`tasks/03` subtracts against them, `tasks/05` compares against them).
Widening `DOC_MIRROR_EXTENSIONS`. Any change to `doc_mirror_files`' schema or to the mirror's
custody boundary beyond the two names.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` — as `tasks/01`, plus where `tasks/03`
starts. Stream `agent-context`. No stream-ledger entry, no `direction-wedge.md` line.
