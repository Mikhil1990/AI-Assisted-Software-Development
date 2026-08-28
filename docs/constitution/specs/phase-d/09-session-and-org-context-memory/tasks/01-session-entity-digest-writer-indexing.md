# Task 01 — Session entity, digest writer, bridge indexing

**Spec:** [09 — Session & Org Context Memory](../spec-plan.md)
**Covers Implementation Plan steps:** 1 (`sessions`/`session_runs` schema), 2 (open/close
lifecycle + run association), 3 (digest writer), 4 (index digests via the existing bridge)
**Not covered here:** step 5 (retrieval into Product Understanding), step 6 (session views + file
context UI), step 7 (review/correct a digest) — `tasks/02`.

---

## ⚠️ Before you start

- **Read the spec's Verified Decisions D1–D6 in full** before touching code. The shape that
  matters most in this task:
  - **D1 — sessions are explicit, user-opened/closed.** There is no inactivity timeout and no
    per-PR/branch auto-derivation anywhere in this task. A session exists only because a user
    opened one and stays open until they (or an API caller acting on their behalf) close it.
  - **D2 — a digest is platform-side, projected into a second doc root.** The digest's system of
    record is a new table in `agent_monitoring/db_sqlite.py` / `db_postgres.py` (the Markdown
    body lives in a column, per the Data Changes section — see Step 1). Materializing that body to
    a file the bridge can walk is a **separate, explicit step** (Step 4) — do not skip straight
    to writing files and treat the filesystem as the source of truth; the row is the source of
    truth, the file is a projection of it. Do not write digest files into the customer's repo's
    existing `docs/`, `constitution/`, or `incidents/` trees — those are for human-authored/synced
    docs. Use a new root, `session-digests/`, a sibling of those three.
  - **D3 — unreviewed digests are still retrievable, marked as such.** This task adds the
    `reviewed_by`/`reviewed_at` (nullable) columns and writes digests with them null. Nothing in
    this task gates retrieval on review — that would be D3's rejected "required" option. The
    review/correct flow itself is `tasks/02` step 7.
  - **D6 — digests expire after N months.** This task adds an `expires_at` column, computed at
    write time (`closed_at` + N months). N itself is a config value — add
    `SESSION_DIGEST_RETENTION_MONTHS` (default `6`) alongside the other env-driven config in
    `agent_core/cli_config.py::load_config`, do not hardcode it in the writer. Actually *enforcing*
    expiry (excluding expired digests from the materialized doc root / a prune job) is this task's
    job too (Step 4) — D6 was resolved because it's cheap, not because it's optional.
  - **D4 dropped scope item 7** — do not add any ownership/dependency/CODEOWNERS field anywhere in
    this task's schema or digest template.
  - **D5 — only Product Understanding will ever consume digests** — this task does not touch
    `product_understanding.py` at all (that's `tasks/02` step 5); just be aware the digest template
    (Step 3) is being written for that one consumer, not a general-purpose report.
- **Schema changes go through Alembic**, per [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md).
  Follow `agent_monitoring/migrations/versions/0005_actor_attribution.py`'s pattern: one new
  revision file (next number after `0009_notification_preferences.py`, i.e.
  `0010_sessions.py`), `op.create_table`, a real `downgrade()`. Both backends come from the same
  revision.
- **`db_sqlite.py`/`db_postgres.py` need matching functions with identical signatures**, mirroring
  the existing `save_context_snapshot`/`get_context_snapshot` pair at `db_sqlite.py:126-141` — same
  shape, new table.
- Read `agent_core/agents/incident_learning.py::_parse_postmortem` (lines 17–40ish) and
  `agent_core/context/docs_bridge.py` in full first — the digest writer's frontmatter shape
  mirrors postmortems' `files:`/`title:` convention exactly, and indexing reuses `build_index()`
  unmodified except for its `doc_roots` argument.
- Record the test baseline before your first edit: `uv sync --extra dev --extra monitoring && uv
  run pytest`.

---

## Steps

1. **Migration** (`agent_monitoring/migrations/versions/0010_sessions.py`, `down_revision`
   pointing at the current head):
   - `sessions(id TEXT PRIMARY KEY, org_id TEXT FK, repo TEXT, title TEXT, opened_by TEXT,
     opened_at TEXT, closed_at TEXT NULLABLE, digest_markdown TEXT NULLABLE, digest_path TEXT
     NULLABLE, reviewed_by TEXT NULLABLE, reviewed_at TEXT NULLABLE, expires_at TEXT NULLABLE)`.
     `digest_markdown` is the source of record (D2); `digest_path` is where it was last
     materialized to disk, filled in by Step 4, not Step 2/3.
   - `session_runs(session_id TEXT FK, run_id TEXT FK, PRIMARY KEY (session_id, run_id))`.
2. **`db_sqlite.py` / `db_postgres.py`** — add, identical signatures in both files:
   - `open_session(conn, id, org_id, repo, title, opened_by, opened_at) -> dict`
   - `close_session(conn, id, org_id, closed_at) -> Optional[dict]` — sets `closed_at`; does
     **not** write the digest (that's the writer in Step 3, called by the API route in `tasks/02`
     — or, if simpler, called from this same function; your call, but keep digest generation
     out of the raw DB layer, matching how `db_sqlite.py` never calls agent code anywhere else).
   - `add_run_to_session(conn, session_id, run_id)` — a run belongs to at most one open session at
     a time; enforce this by rejecting (return `False` or raise, match the existing error
     convention in `api.py`'s callers) if the run is already linked to a different session.
   - `get_session(conn, org_id, id) -> Optional[dict]`
   - `list_sessions(conn, org_id, repo=None, file=None, actor=None) -> list[dict]` — `file`
     filtering here is a simple `LIKE`/substring match against `sessions.repo` scope for now; true
     per-file filtering is the file-context query in `tasks/02` (`GET /api/files/context`), not
     this one.
   - `save_session_digest(conn, id, digest_markdown, digest_path, expires_at)`
3. **Digest writer** (`agent_core/agents/session_digest.py`, new file — justified: no existing
   module assembles a session-level Markdown artifact; this mirrors `incident_learning.py` being
   its own file for the postmortem side of the same pattern):
   - `render_digest(session: dict, runs: List[dict], context_snapshots: List[dict]) -> str` —
     produces YAML-frontmatter Markdown:
     ```
     ---
     title: <session.title>
     session_id: <session.id>
     files: [<derived from the runs' modified_files, deduped>]
     opened_by: <session.opened_by>
     opened_at: <session.opened_at>
     closed_at: <session.closed_at>
     reviewed: false
     ---
     # <title>

     ## What was investigated
     ...
     ## What changed
     ...
     ## What was decided
     ...
     ## Still open
     ...
     ```
     Populate the four body sections from what's actually on the linked runs' `ContextBus` result
     models (`ProductUnderstandingContext.modified_files`, `CodeCorrectionResult`,
     `FeaturePlanResult`, `FeatureBuildResult` — see `agent_core/context/context_bus.py`), not from
     an LLM call. This is a deterministic template render, matching this spec's own framing ("the
     work is the writer... not a memory system") and `_compute_blast_radius_score`'s
     no-LLM-for-structure precedent. If a section has nothing to say (e.g. no decision was made),
     write `_none recorded_` rather than omitting the heading — a human editing this later
     (`tasks/02` step 7) needs every heading present to know what to fill in.
   - The `files:` frontmatter list is what makes `resolve_file_mentions()` trust this doc
     precisely instead of substring-scanning the body (`docs_bridge.py:128`) — get it right; it's
     the union of every `modified_files`/`related_files` entry across the session's runs.
4. **Index digests via the existing bridge**:
   - Add a helper, `agent_core/context/docs_bridge.py::materialize_session_digests(repo_root,
     conn, org_id, db_path=None) -> int` — queries `sessions` for rows in this org with
     non-null `digest_markdown` and `expires_at` in the future, writes each to
     `<repo_root>/session-digests/<session_id>.md`, and removes files for sessions that are now
     expired or no longer present. Returns count written. This keeps the "digest expires" contract
     (D6) enforced at materialization time, not scattered across every reader.
   - Call `docs_bridge.build_index(repo_root, doc_roots=docs_bridge.DEFAULT_DOC_ROOTS +
     ("session-digests",))` after materializing — **do not change `DEFAULT_DOC_ROOTS` itself**
     (that would make every other caller of `build_index()` walk a directory that doesn't exist in
     repos with no monitoring backend attached, e.g. plain local CLI use with no sessions ever
     opened — harmless but pointless work). Pass the extended tuple explicitly at the one call
     site that needs it.
   - Wire this into `close_session`'s call path (from `tasks/02`'s API route) and/or
     `scripts/hooks/docs_bridge_refresh.py` — for this task, a CLI entry point is enough:
     `agent-cli materialize-session-digests --repo-path . [--db-path ...]` in `agent_core/cli.py`,
     following `cmd_index_docs`'s exact shape (`cli.py:967-988`). The API route that calls this on
     session close is `tasks/02`'s job; this task only needs the underlying function and a way to
     invoke it for verification.

---

## Evaluation Criteria

- `uv run pytest` passes with the same or higher count than the recorded baseline; no existing
  test regresses.
- A fresh `alembic upgrade head` (clean SQLite file and a throwaway Postgres, per the verification
  pattern [ADR 0007](../../../../../decisions/0007-storage-backend-router.md) established) creates
  `sessions` and `session_runs` with the columns above, in both backends, from the same revision
  file. `alembic downgrade -1` then `upgrade head` again succeeds without error.
- Opening a session, linking two runs, then calling `close_session` and `render_digest` on it
  produces Markdown with valid YAML frontmatter containing a non-empty `files:` list drawn from
  the linked runs' context, and all four body headings present even when a section has nothing to
  report (`_none recorded_` literal text appears for at least one empty section in a test case
  with a run that made no decision).
- `materialize_session_digests()` writes exactly one file per non-expired session with a digest to
  `<repo_root>/session-digests/`, and `agent-cli index-docs`'s existing logic — called with the
  extended `doc_roots` — indexes it: `docs_bridge.docs_relevant_to_files(repo_root,
  {<one of the session's linked files>})` returns a set containing
  `"session-digests/<session_id>.md"`.
- A session whose `expires_at` is in the past is **not** present in `session-digests/` after
  `materialize_session_digests()` runs, even if its row still exists in the `sessions` table —
  proving expiry is enforced at materialization, not by deleting history.
- Calling `add_run_to_session` for a run already linked to a different open session fails
  (returns `False` or raises, whichever convention you picked) rather than silently double-linking
  it — verified with a direct test against the DB functions.
- `git diff --stat` shows changes confined to: one new migration file, `db_sqlite.py`,
  `db_postgres.py`, `db.py` (re-export list), one new `agent_core/agents/session_digest.py`, the
  new `materialize_session_digests` function in `docs_bridge.py`, and the new `agent-cli
  materialize-session-digests` subcommand in `cli.py`. **No API routes and no frontend changes** —
  those are `tasks/02`. **`DEFAULT_DOC_ROOTS` itself is unchanged.**
