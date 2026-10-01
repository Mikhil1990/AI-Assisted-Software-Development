# Task 03 — A folder of written docs is read, described and linked

**Spec:** [phase-b/91](../spec-plan.md) · VD3 · contract row A5 · session B · no migration

## ⚠️ Before you start

- Confirm session A (`tasks/01`, `tasks/02`) is logged verified.
- Read VD3, spec 84 VD2, VD4, VD14 and Review Note 12.
- **Storage is unchanged** (ADR 0232 §2): reading a markdown file must not store its text. `assert_storable`
  runs on every body; its verbatim-line check covers the markdown files read (they go into `ctx.read_files`).
- `tasks/04` changes the folder depths; this task works at today's depths (≤ 2) so it can be verified alone.
- No new test (K7). No commit (K8).

## Steps

1. `agent_core/repo_docs.py`: a folder whose direct files include no read-suffix/build file but some
   `.md .mdx .txt .rst` file is no longer skipped (`:752-761`); `select_files` reads those files whole for that
   folder (respecting the never-open list).
2. The folder page's `## Files` list (`:390`, `:458`) includes those files with `file` links.
3. `file` links to non-code files resolve and link-check against `ctx.blobs` (the clone's blob list), not the
   map's `files`.
4. `agent_core/brain_claims.py::_name_links`: a target containing `/` or ending in an extension matches a verified
   `file` link with `target_path` equal to it.
5. Reconcile hook-named docs; append the implementation-log entry.

## Evaluation Criteria

1. **(A5)** Scratch first-read of `../personalAgent` (stub or real `repo_docs` key, stated in the log):
   `folders/docs` has a non-empty "what it does" line and ≥ 5 `file` links to `docs/*.md`, each `verified`.
2. `part_summary` for `docs` returns that line; `sync_roster_from_parts` on a scratch product gives the docs block
   a `purpose` that is not `Realizes the docs part at …`.
3. A name claim `docs/03-dogfood-log.md` is `found` through its `file` link.
4. A page body containing a ≥ 60-char line copied from one of the markdown files raises `UnstorableText` (spot
   check with a stub reply).
5. `py_compile` exits 0 on the edited files; at session end `uv run pytest tests/test_repo_docs_storable.py -q` →
   all passed.
