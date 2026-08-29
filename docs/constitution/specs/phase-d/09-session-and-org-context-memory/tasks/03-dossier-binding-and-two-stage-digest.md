# Task 03 — Dossier binding and the two-stage digest

**Spec:** [09 — Session & Org Context Memory](../spec-plan.md)
**Covers Implementation Plan steps:** 8 (session bound to a dossier: `dossier_id` / `input_digest`
columns, open/close wiring, run linking), 9 (`write-session-digest` job + input-gated LLM re-draft),
10 (fail-open + degradation checks)
**Depends on:** `tasks/01` and `tasks/02` verified working (built 2026-08-24) — the
`sessions`/`session_runs` schema, `render_digest`, `materialize_session_digests`,
`_load_session_digests`, and the `/api/sessions*` routes must all exist. This task adds no retrieval
or UI code; it gives the existing machinery its trigger.
**Governing decision:** [ADR 0049](../../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
(and Verified Decisions D7–D10 in the spec plan).

---

## ⚠️ Before you start

- **Read [ADR 0049](../../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
  in full, then spec Verified Decisions D7–D10, then `tasks/01` and `tasks/02`.** The shape that
  matters:
  - **D7 — a session is bound 1:1 to a Feature Dossier.** It is *not* a user-managed concept. There
    is **no** new "start session" route or UI control — adding one is the rejected alternative in
    ADR 0049. A session exists because a dossier was opened, and closes because the dossier's closing
    go/no-go gate was approved.
  - **D9 — two stages, and Stage 1 is exactly what is already built.** Do not rewrite `render_digest`.
    Do not move digest generation off the synchronous close path — the deterministic digest must
    exist the instant the dossier closes. The LLM work is Stage 2, an async job, and every failure
    path in it is a no-op that leaves Stage 1 standing.
  - **D9 — the input-gate is a hard no-op, not a "best effort".** If the computed `input_digest`
    equals the stored `sessions.input_digest`, Stage 2 makes **zero** `LLMClient` calls and does not
    `PATCH`. This is the same pattern as
    [ADR 0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
    §2 — read `agent_core/baseline_deriver.py`'s `compute_input_digest` / `assemble_input_document`
    and mirror its structure (canonical JSON, `prompt_version` folded into the hash).
  - **D9 — fail-open, unlike ADR 0048's onboarding.** No LLM credentials configured → Stage 2 job is
    a clean no-op (log and exit 0), **not** a hard failure. A dossier close must never fail because
    of the digest. This is a deliberate departure from `cmd_onboard_repo`'s hard-fail — do not copy
    that behaviour here.
  - **D8 — link the dossier's runs.** `add_run_to_session` is called next to
    `set_dossier_primary_run_id` (`agent_core/cli.py:350`), and at the section-10 Feature-Build-run
    lookup if one is wired. A v1 session spans one or two runs; that is expected, not a bug.
  - **D10 — the `AGENT_REPO_ROOT` seam stays.** Stage 1 already uses
    `_require_session_repo_root(app)` (`agent_monitoring/api.py:788`); the close path 503s when it is
    unset, same as the other three routes. Do not add a per-org resolver — that is a separate unit.
- **Schema changes go through Alembic** ([ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)).
  Run `uv run alembic heads` first — `0018` is taken by `phase-d/10`. Your revision's
  `down_revision` is the current head. One `op.add_column` per column, real `downgrade()`, both
  backends from the one revision.
- **`db_sqlite.py` / `db_postgres.py` need matching signatures** — mirror the existing
  `open_session` / `close_session` pair added in `tasks/01`.
- Read `agent_monitoring/api.py::_approve_dossier_gate` (line ~575) and `_maybe_open_closing_gate`
  (line ~546) and `api_open_dossier` (line ~2142) — the two ends of the dossier lifecycle you are
  hooking. Read how `open-dossier` jobs are created (`db.create_job(... action="open-dossier" ...)`,
  same file) and how the orchestrator dispatches an action to `agent-cli`, so
  `write-session-digest` registers the identical way.
- Record the test baseline before your first edit: `uv sync --extra dev --extra monitoring && uv run
  pytest`. Note the count in the implementation-log entry.

---

## Steps

1. **Migration** (`agent_monitoring/migrations/versions/00NN_session_dossier_binding.py`):
   - `sessions.dossier_id TEXT NULLABLE` with a `UNIQUE` constraint (a dossier has at most one
     session). On SQLite use `batch_alter_table` for the constraint, matching how other constraints
     are added in the existing revisions.
   - `sessions.input_digest TEXT NULLABLE`.
   - No backfill — existing (test-only) sessions get `NULL` and fall through to Stage-1-only
     behaviour.

2. **DB layer** (`db_sqlite.py` / `db_postgres.py`, identical signatures, re-export in `db.py`):
   - Extend `open_session` to accept `dossier_id: Optional[str] = None` and write it.
   - `get_session_by_dossier_id(conn, org_id, dossier_id) -> Optional[dict]`.
   - `set_session_input_digest(conn, session_id, input_digest)`.
   - Confirm `close_session` (from `tasks/01`) already sets `closed_at`; if it also computes
     `expires_at` keep that — do not duplicate the D6 logic.

3. **Open the session** — `agent_monitoring/api.py::api_open_dossier`: after `db.create_dossier`,
   call `db.open_session(conn, id=<new uuid>, org_id=org_id, repo=repo["remote_url"] or repo_id,
   title=body.pr_url or f"Dossier {dossier_id[:8]}", opened_by=identity.email or identity.user_id,
   opened_at=<now iso>, dossier_id=dossier_id)`. Same `conn`, same handler, before the `return`.

4. **Link runs** — `agent_core/cli.py`, immediately after
   `monitoring_db.set_dossier_primary_run_id(conn, org_id, dossier_id, run_record.run_id)` (line
   ~350): look up the session via `monitoring_db.get_session_by_dossier_id(conn, org_id,
   dossier_id)` and, if found, `monitoring_db.add_run_to_session(conn, session["id"],
   run_record.run_id)`. Wrap in the existing `try/finally conn` block. If a section-10
   Feature-Build-run association is wired elsewhere, add the same call there.

5. **Close the session + Stage 1 digest** — `agent_monitoring/api.py::_approve_dossier_gate`, in the
   branch that calls `db.close_dossier(conn, org_id, dossier["id"])` (the closing `feature_scope`
   go/no-go, line ~588):
   - `session = db.get_session_by_dossier_id(conn, org_id, dossier["id"])`. If none, do nothing
     further (a dossier opened before this task shipped) — never raise.
   - `db.close_session(conn, org_id, session["id"], <now iso>)`.
   - Reuse the **exact** Stage-1 sequence the standalone `POST /api/sessions/{id}/close` route
     already runs (`tasks/02` step 4): fetch linked runs + context snapshots, `render_digest`,
     `save_session_digest`, `materialize_session_digests` + `build_index`. Factor that sequence into
     one helper (e.g. `_write_session_digest_stage1(conn, app, org_id, session_id)`) and call it
     from both the existing route and here — do not copy-paste the body. It needs
     `_require_session_repo_root(app)`; if that 503s, the gate approval must still succeed — catch
     the "repo root unset" case and skip digest materialisation with a logged warning rather than
     failing the approval (the dossier close is the user's action; the digest is a side effect).
   - Enqueue Stage 2: `db.create_job(conn, org_id, action="write-session-digest",
     args_json=json.dumps({"argv": ["--session-id", session["id"], "--org-id", org_id]}),
     initiated_by=resolved_by)`.

6. **`write-session-digest` job entry point** (`agent_core/cli.py::cmd_write_session_digest`,
   registered in the arg parser exactly like `materialize-session-digests` / `open-dossier`):
   - Args: `--session-id`, `--org-id`, optional `--repo-path` (default from `AGENT_REPO_ROOT`,
     matching `cmd_materialize_session_digests`).
   - Load the session, its linked runs, and each run's `get_context_snapshot`.
   - **Assemble the input document** — new `assemble_session_input_document(session, runs,
     context_snapshots, dossier_sections) -> dict` in `agent_core/agents/session_digest.py`: a
     deterministic dict from the linked runs' `ContextBus` result models (the same fields
     `render_digest`'s four sections read) **plus** the dossier's `sections_json` (ratified section
     map) and the closing gate's `resolved_by`. Pull the dossier via
     `monitoring_db.get_dossier_by_run_id(conn, org_id, session's primary run)`.
   - **Compute the input digest** — `compute_session_input_digest(input_document, prompt_version) ->
     str`: `"sha256:" + sha256(canonical_json(input_document) + "\n" + prompt_version)[:…]`. Mirror
     `baseline_deriver.compute_input_digest` byte-for-byte in approach. `prompt_version` is read
     from a `<!-- prompt_version: N -->` marker in the prompt template (see Step 7).
   - **The gate:** if `session["input_digest"] == computed`, log `"unchanged; skipping"` and exit 0.
     No `LLMClient` construction, no call, no `PATCH`.
   - Otherwise: `config = load_config(repo_path, agent="session_digest")`. If
     `not config_has_credentials(config)`: log `"no LLM configured; keeping deterministic digest"`
     and exit 0 — **fail-open** (D9). Else build the client, render the four narrative sections from
     the input document via the prompt template, splice them into the digest **keeping the
     deterministic frontmatter block unchanged** (parse the existing `digest_markdown`, replace only
     the body under the four headings), and `PATCH` it back through the existing
     `/api/sessions/{id}/digest` contract — or, if the job runs co-located with the DB (as
     `open-dossier` does), call `save_session_digest` + `materialize_session_digests` directly, then
     `set_session_input_digest(conn, session_id, computed)`. **`reviewed` must stay `false`** — a
     re-draft is not a review; do not touch `reviewed_by`/`reviewed_at`.
   - Any exception in the draft/PATCH path: log and exit 0. Stage 1 stands.

7. **Prompt template** — `agent_core/prompts/session_digest/system.md` and `user.md`, with a
   `<!-- prompt_version: 1 -->` marker in `system.md` (mirror
   `agent_core/prompts/baseline/01/`). The system prompt frames the task: "summarise a completed
   change dossier for the next engineer who touches these files — four sections: what was
   investigated, what changed, what was decided, what is still open. Evidence, not instruction. Be
   concise and specific; do not invent detail not in the input." The user template interpolates the
   canonical input document.

8. **Register the job action** with the orchestrator so a `write-session-digest` job dispatches to
   `agent-cli write-session-digest <argv>` the same way `open-dossier` does. Grep for where
   `"open-dossier"` is dispatched and add the sibling entry.

---

## Evaluation Criteria

- `uv run pytest` passes at or above the recorded baseline; no existing test regresses.
- **Migration:** a fresh `uv run alembic upgrade head` on a clean SQLite file **and** a throwaway
  Postgres 16 container adds `sessions.dossier_id` (unique) and `sessions.input_digest`, both
  nullable, from the one revision. `alembic downgrade -1` then `upgrade head` round-trips cleanly.
- **Open:** calling `api_open_dossier` (via `TestClient`) creates a `sessions` row whose
  `dossier_id` equals the returned dossier id, `opened_by` is the caller, `closed_at` is null —
  verified by a direct `get_session_by_dossier_id`.
- **Run linking:** after the `open-dossier` job path runs `set_dossier_primary_run_id`, the
  dossier's primary run id appears in `session_runs` for that session — verified against the DB.
- **Close + Stage 1:** approving the closing `feature_scope` go/no-go gate on a dossier with a
  linked run returns success, and immediately afterward `GET /api/sessions/{id}` returns a
  non-empty `digest_markdown` with `reviewed: false` and the four headings present. The gate
  approval still returns success when `AGENT_REPO_ROOT` is unset (digest not materialised, warning
  logged) — verified by unsetting it and re-running.
- **Stage 2 gate — no-op on unchanged input:** run `agent-cli write-session-digest --session-id X
  --org-id Y` twice with no change to the linked runs between calls; the second invocation makes
  **zero** `LLMClient` calls (verified with a spy/fake client that raises if called) and does not
  change `digest_markdown`. `sessions.input_digest` is non-null after the first run.
- **Stage 2 — redraft on changed input:** mutate a linked run's context snapshot, re-run the job
  with a fake `LLMClient` returning known text; `digest_markdown`'s body under the four headings is
  replaced with that text, the frontmatter block (`files:`, `session_id`, `opened_by`, `reviewed`)
  is byte-identical to before, `reviewed` is still `false`, and
  `docs_bridge.docs_relevant_to_files(repo_root, {<a linked file>})` returns the digest path (the
  redraft was materialised and re-indexed).
- **Stage 2 — fail-open:** with no LLM credentials configured, the job exits 0 and leaves the
  Stage-1 digest unchanged. With a client that raises, same outcome. Neither surfaces to the gate
  approval.
- **No new retrieval or UI code:** `git diff --stat` is confined to — the new migration,
  `db_sqlite.py`, `db_postgres.py`, `db.py`, `agent_monitoring/api.py`, `agent_core/cli.py`,
  `agent_core/agents/session_digest.py`, `agent_core/prompts/session_digest/*`, the orchestrator
  action-dispatch file, and test files. **No changes to `product_understanding.py`,
  `_load_session_digests`, `context_bus.py`, or any `frontend/` file.** `_load_session_digests`
  already reads whatever `digest_markdown` materialises to — Stage 2 changes the content, not the
  path.
- **`DEFAULT_DOC_ROOTS` is unchanged** — the extended `doc_roots` tuple is still passed explicitly
  at the one call site, per `tasks/01`.

---

## Out of scope (do not build here)

- A "start session" route or UI control (D7 — rejected).
- Sessions spanning multiple dossiers, or sessions for runs outside any dossier (ADR 0049 §1).
- A per-org/per-repo repo-root resolver (D10 — separate unit).
- A "regenerating…" UI state for the digest (ADR 0049 Consequences — the change is monotonic).
- Widening digest retrieval beyond Product Understanding (D5).
