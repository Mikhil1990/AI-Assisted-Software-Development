# Task 01 — The intake route opens the level-1 gate (backend)

⚠️ **Before you start**

- Read [ADR 0182](../../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
  in full — especially §1 (route-side open, server-derived description, the pending-approval 409,
  the job's refresh) and §3 (run-report header, suggestion-error note). Every step below is a
  decided decision; none is a fork.
- Read the spec plan's §*Review Notes* — the six regressions a naive reading lets through are
  named there. Checkpoint 1's criteria are written to catch them.
- Record the test baseline before the first edit: `uv sync --extra dev --extra monitoring && uv run
  pytest` — **691 passed** expected. If yours differs, say so before starting rather than absorbing
  it. **No new tests (K7).**
- Both stores change (SQLite `db_sqlite.py` + Postgres) — through the `db.py` seam only, as every
  store change in this repo does (ADR 0097 §3's shape). No migration: no column, no table.

## Steps

1. **Extract the one open path.** Add a server-side helper (module-level in
   `agent_monitoring/api/_helpers.py`, e.g. `open_level_1_for_dossier(conn, org_id, dossier_id)`)
   that: reads the dossier (404 if absent); derives `feature_description` from
   `dossier["request_text"]`; calls `level_1.compute_level_1_dispatch(conn, org_id,
   dossier["product_id"], feature_description)`; threads the existing
   `required_personas`/`request_text`/`work_kind`/`requested_by` fields exactly as the route does
   today (`_app.py:4538–4564`); and calls `db.create_level_1_decision_approval`. It returns the
   approval id.
2. **Guard the route.** In `api_open_level_1_decision` (`_app.py:4521`): make the body optional
   (`Level1DecisionRequest`'s `feature_description` field optional or the body defaulting empty) —
   the caller-supplied description is **ignored and removed**; before creating, check
   `db.find_level_1_decisions` (plus a status filter) for a **pending** `level_1_decision` approval
   on this dossier and raise `409` naming the existing approval id if found. Then delegate to the
   Step-1 helper. Resolved/superseded gates do not trip the guard — that is the superseding
   re-decision path (ADR 0100 §6), which stays.
3. **Open at submission.** In `api_open_dossier` (`_app.py:4290`): after `db.create_dossier` and
   `db.open_session`, call the Step-1 helper **inside the same request** (same open connection,
   same transaction scope as dossier creation) and include `"level_1_approval_id": <id>` in the
   201 response. The enqueue of the `open-dossier` job is unchanged and stays after it.
4. **The job's persona refresh.** Add a narrow store helper (e.g.
   `db.refresh_level_1_dispatch_personas(conn, org_id, dossier_id, required_personas)`) that
   updates `patch_data.dispatch.required_personas` on the dossier's **newest, still-`pending`**
   `level_1_decision` approval only — a resolved or superseded approval is never rewritten. In
   `cmd_open_dossier`, call it right after `_compute_and_store_required_personas` succeeds, reading
   back what was stored (`_helpers.dossier_required_personas`'s shape: `proposed`,
   `over_inclusive`, `over_inclusive_note`).
5. **Surface the suggestion failure.** In `_compute_and_store_required_personas`
   (`dossier.py:283`): the `except Exception` branch keeps its never-blocks behaviour and
   additionally records the failure reason into the stored proposed-personas payload as
   `suggestion_error` (the same write path as the empty set it already stores).
6. **The run report names the request.** In `cmd_open_dossier`, build a report header from the
   dossier row it already reads — `Request (<work_kind>): <request_text>` plus `PR: <pr_url>` when
   one was given — and prefix both `finish_run_record` reports (the fixed no-PR string at
   `dossier.py:161–167` and the PR-path impact report at `dossier.py:225`); when the Step-5
   suggestion error exists, append `persona suggestion failed: <reason> — ratify by hand` to the
   report. `request_text`/`work_kind` are already in scope (`dossier.py:79–80`).

## Evaluation Criteria

All verified with real signals, in order — **before task 02 starts**:

- `uv run pytest` exits 0 with **691 passed** (unchanged; no new tests, K7).
- Against a running dev server with one org, product and connected repo, signed in as a member:
  `POST /api/orgs/{org_id}/dossiers` with `{request_text, work_kind}` returns **201** whose body
  carries a `level_1_approval_id`; a sqlite read of `approvals` shows a `level_1_decision` row with
  `status='pending'` **before** the `open-dossier` job's run completes, and its
  `patch_data.dispatch.request_text` equals the submitted text and
  `required_personas.proposed == []` (Review Note 1).
- After the job finishes, the same approval row's `patch_data.dispatch.required_personas` reflects
  the computed set (or an empty set **with** `suggestion_error` when no LLM credentials are
  configured) — the refreshed payload is on the **same approval id**, and the run's report begins
  with the request header.
- Repeating `POST /api/dossiers/{id}/level-1` against that dossier returns **409** naming the
  approval (Review Note 3); the route accepts an **empty body** (no `feature_description`) and does
  not 422 (Review Note 4).
- Resolving the gate (as a non-requester PM or admin per ADR 0151 §2) and calling the route again
  returns **201** — a superseding gate, never a 409 (Review Note 3's resolve-side half).

## Close the loop

Per [ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)
and `90-spec-synthesizer.md`: this task's events are recorded by **task 02's** single diary entry
(one entry for the session, not one per task). Do not write a `direction-wedge.md` line for a build
event; do not hand-edit any `<!-- BEGIN/END GENERATED -->` block.
