# Task 02 — Digest retrieval, session UI, review flow

**Spec:** [09 — Session & Org Context Memory](../spec-plan.md)
**Covers Implementation Plan steps:** 5 (retrieval into Product Understanding), 6 (session views +
file context view), 7 (review/correct a digest)
**Depends on:** `tasks/01` verified working — the `sessions`/`session_runs` schema, the digest
writer, and `materialize_session_digests()`/the extended `build_index()` call must exist first.

---

## ⚠️ Before you start

- **Read the spec's Verified Decisions D1–D6 and `tasks/01`'s file in full** before touching code.
  What matters most here:
  - **D5 — Product Understanding only.** The retrieval change in Step 5 touches
    `agent_core/agents/product_understanding.py` and nothing else in `agent_core/`. Do not wire
    digest retrieval into Code Correction, Feature Planning, Feature Build, Change Impact, or
    Incident Learning — that widening was explicitly deferred.
  - **D3 — review is optional, with a marker, not a gate.** The `PATCH
    /api/sessions/{id}/digest` route in Step 7 sets `reviewed_by`/`reviewed_at` (added in
    `tasks/01`'s migration) and optionally rewrites `digest_markdown`. It does **not** block
    retrieval of unreviewed digests — Step 5's retrieval path must surface both reviewed and
    unreviewed digests, distinguishing them (Step 6 renders the marker), never filtering unreviewed
    ones out.
  - **Degrade like Phase C already does** (Contracts section of the spec): if the bridge index
    isn't built yet, `docs_relevant_to_files()` returns `None` and callers fall back to unfiltered
    — or, for digests specifically, to "no digests" rather than erroring. Do not turn a missing
    index into an exception anywhere in this task.
  - This spec's Contracts section: **"a digest is evidence, not instruction"** — the UI (Step 6)
    and the retrieval payload (Step 5) must present digests as read-only context, never as
    something that changes agent behavior automatically. There is no "apply this digest's
    recommendation" affordance anywhere in this task.
- Read `agent_core/agents/product_understanding.py`'s `_load_synced_docs()` (lines 60–107) in full
  before writing Step 5 — the new digest loader is the same shape, reusing
  `docs_bridge.docs_relevant_to_files()`, just pointed at `session-digests/` instead of
  `constitution/docs/`.
- Read `agent_monitoring/api.py`'s existing `/api/runs*` routes (around line 1000) and
  `_require_org_membership` (line 397) — every new route in Step 6/7 needs the same
  `Depends(get_identity)` + org-scoping pattern, no exceptions.
- Record the test baseline before your first edit: `uv sync --extra dev --extra monitoring && uv
  run pytest`.

---

## Steps

1. **Retrieval into Product Understanding** (`agent_core/agents/product_understanding.py`):
   - Add `_load_session_digests(digests_dir: Path, repo_root: Path, relevant_files: set) ->
     List[Dict[str, str]]`, mirroring `_load_synced_docs`'s shape exactly: glob
     `digests_dir.glob("*.md")`, parse the `title`/`session_id`/`reviewed` frontmatter fields,
     filter through `docs_bridge.docs_relevant_to_files(repo_root, relevant_files)` the same way,
     return `None`-safe (empty list, not an exception, when the bridge isn't indexed).
     `digests_dir` defaults to `repo_root / "session-digests"`.
   - Add a `session_digests: List[Dict[str, str]] = Field(default_factory=list)` field to
     `ProductUnderstandingContext` (`agent_core/context/context_bus.py:17-25`), alongside the
     existing `synced_docs` — do not repurpose `synced_docs` itself, they have different
     provenance (human/synced-tool vs. session-generated) and the UI needs to tell them apart.
     Include `reviewed: bool` per entry so downstream prompts/UI can flag unreviewed ones (D3).
   - Wire the call into `ProductUnderstandingAgent.execute()` (`product_understanding.py:164-174`)
     alongside the existing `synced_docs=` line, passing `all_scanned_files` the same way.
2. **`GET /api/sessions`** (`agent_monitoring/api.py`) — org-scoped list, `repo`/`file`/`actor`
   query params delegate to `tasks/01`'s `list_sessions`.
3. **`GET /api/sessions/{id}`** — digest, member runs (join `session_runs`), participants (distinct
   `opened_by` plus every linked run's `initiated_by`, per
   [03](../../03-actor-chain-and-attribution/spec-plan.md)'s attribution fields). 404 on an id
   outside the caller's org, matching `api_get_run`'s pattern exactly.
4. **`POST /api/sessions/{id}/close`** — calls `tasks/01`'s `close_session`, then
   `session_digest.render_digest`, then `save_session_digest`, then
   `docs_bridge.materialize_session_digests` for that org's repo. Returns the closed session
   including its digest.
5. **`PATCH /api/sessions/{id}/digest`** — body `{digest_markdown: str}`; sets
   `reviewed_by=identity.user_id`, `reviewed_at=now()`, `digest_markdown=<new text>`; re-runs
   `materialize_session_digests` so the corrected text is what the next run retrieves. This is the
   whole of scope item 8 — there is no separate "review without editing" endpoint; approving
   as-is is a PATCH with the same text unchanged.
6. **`GET /api/files/context?path=…`** — digests (via `session_digests` table joined through
   `session-digests/<id>.md` → `docs_bridge`) and doc sections (existing bridge) touching one path.
   This powers scope item 6. Reuse `docs_bridge.docs_relevant_to_files(repo_root, {path})` directly
   — do not build a second query path for this (the spec's own invariant: "a parallel retrieval
   path... is the regression").
7. **Session views + file context view** (`agent_monitoring/frontend/src/pages/`):
   - New `Sessions.tsx` (list, matching `RunList.tsx`'s existing structure/fetch pattern) and
     `SessionDetail.tsx` (digest body rendered as Markdown, participant list, linked runs,
     reviewed/unreviewed badge, and — only for org members, no role check needed per root R3 — an
     edit-and-save control that calls the `PATCH` route from Step 5).
   - A "session history" section added to whatever view already shows a file (check
     [04](../../04-workspace-shell-and-navigation/spec-plan.md)'s shipped shell for the closest
     existing per-file or per-repo view before adding a new route — reuse it if one exists) backed
     by Step 6's endpoint.
   - Add the `/orgs/{org}/sessions` and `/orgs/{org}/sessions/{id}` routes
     [04](../../04-workspace-shell-and-navigation/spec-plan.md) D3 already reserved in the nav
     shell — do not invent a different URL shape.

---

## Evaluation Criteria

- `uv run pytest` passes with the same or higher count than the recorded baseline; no existing
  test regresses.
- With a bridge index built (via `tasks/01`'s materialize step) linking a digest to file `X`, a
  `ProductUnderstandingAgent.execute()` run whose modified files include `X` produces a
  `product_understanding.session_digests` list containing that digest's title and `reviewed:
  False`; a run touching only unrelated files produces an empty list.
- With no bridge index at all (fresh repo, `.agent-docs-bridge.db` absent), the same agent run
  completes without raising and `session_digests` is `[]` — proving the degrade-cleanly contract.
- `POST /api/sessions/{id}/close` on a session with two linked runs returns a response containing
  non-empty `digest_markdown`, and a subsequent `GET /api/sessions/{id}` returns the same digest
  with `reviewed: false`.
- `PATCH /api/sessions/{id}/digest` with edited text updates `reviewed_by`/`reviewed_at` to the
  calling identity and the current time, and a following `GET /api/files/context?path=X` (for a
  file the digest names) returns the **edited** text, not the original — proving materialization
  re-runs on review.
- Every new route rejects a caller from a different org with 404, matching `api_get_run`'s
  existing behavior — verified the same way existing org-scoping tests in
  `tests/agent_monitoring/` already check other routes.
- `git diff --stat` shows changes confined to: `product_understanding.py`, `context_bus.py`,
  `api.py`, and new/modified files under `agent_monitoring/frontend/src/pages/`. **No schema
  changes** — every column this task needs came from `tasks/01`'s migration.
