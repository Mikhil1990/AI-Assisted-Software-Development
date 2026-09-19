# tasks/02 — run route as a hosted job, report route, Product-page button, report screen, markdown download

**Stream `agent-context`. No migration.** Backend: `agent_monitoring/api/_app.py` /
`_helpers.py` (two routes + one enqueue site). Frontend: the Product page (Run audit button + report
screen) and Home (link the latest report). Builds on tasks/01's shared run core.

## ⚠️ Before you start

- Read [ADR 0171](../../../../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)
  §7–§9 and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** admin runs,
  any member reads (VD7); enqueue like `enqueue_reindex_job`, never `ALLOWED_HTTP_JOB_ACTIONS` (VD7,
  Review Note 7); view-only — nothing is triggered or queued by the report itself.
- Read `agent_monitoring/api/_helpers.py::enqueue_reindex_job` (~`:2843`) and `_require_org_admin`
  (~`:4670`), and the route that calls them (`/reindex`) — copy that shape, including how the job's
  argv is assembled and how `trigger` threads through. Read how the reindex job's worker invokes the
  CLI helper so the audit job invokes the tasks/01 core the same way, with `per_run_checkout`.
- Read the Product page component (map/01, the understanding-journey rows) and
  `agent_monitoring/frontend/src` Home (`Activity.tsx`'s Home replacement, ADR 0163) before editing
  either. Members see state in words, never a disabled-looking control pretending (ADR 0166 §2 pattern).
- Confirm tasks/01's Evaluation Criteria are all met and logged — this task starts only after that.
- `uv run pytest` baseline; do not add tests (K7).

## Steps

1. **Run route.** `POST /api/orgs/{org_id}/products/{product_id}/audit` — `_require_org_admin`; assembles
   and enqueues a hosted audit job over the product's repo connections exactly as
   `enqueue_reindex_job` does; returns the queued job/run id. The job runs the tasks/01 core against
   `per_run_checkout` and stores the report (`kind="critical_promises"`). No new entry in
   `ALLOWED_HTTP_JOB_ACTIONS`; nothing scheduled.
2. **Read routes.** `GET …/audit/reports` (latest per kind + list) and `GET …/audit/reports/{id}` —
   org membership is enough (VD7). `GET …/audit/reports/{id}?format=markdown` serves the report as
   `text/markdown` (limits line, ranked findings with citations, delta) for the human who raises work
   requests by hand.
3. **Product page.** An admin-only **Run audit** button (one primary action; members see "runs are
   started by an admin" in words). It enqueues via the run route and links to the resulting run in
   Activity. Below it, the latest report renders when one exists: limits line first, then ranked
   findings (document + code anchor + why-critical), then the delta against the previous report.
4. **Home.** Home's "what was found" (ADR 0163 §2) gains the latest `critical_promises` report when a
   new one exists since last seen — built only from the read route that already exists after Step 2;
   no new route, table or response shape for Home itself.
5. **Markdown download.** A Download control on the report screen hitting the `format=markdown` route.

## Evaluation Criteria

Verify with the running app against a test org/product with a stored report (fake-LLM seeded via the
tasks/01 scratch path), plus `curl` for the routes. Real output, not belief.

1. **Baseline unchanged.** `uv run pytest` before and after gives identical counts (no tests added). Report both.
2. **Member is refused, admin runs.** `POST …/audit` as a member → `403`; as an admin → a queued job id; the job completes and `audit_reports` gains exactly one `critical_promises` row for the clone.
3. **The hosted job reads the clone, not the worker's tree.** Change a file in the fixture repo, re-run from the route, the new report reflects it (the done-when's clone check).
4. **Read is open, run is not.** `GET …/audit/reports/{id}` as a member → `200` with the report; the member still gets `403` on the run route.
5. **Markdown.** `?format=markdown` → `text/markdown` whose first line is the limits line and whose findings are the ranked, cited set; a fresh screen render shows the same content.
6. **Delta on screen.** After a second run with one promise fixed in the fixture repo, the report screen leads with the delta (1 resolved) — not a full re-listing.
7. **Home links it.** With a new report, Home's "what was found" shows it and links the report screen; with none, Home is unchanged (ADR 0163's reads-only rule).
8. **Nothing fires off the report.** Confirm in diff and runtime: no schedule, no trigger, no work request created — the only writes are the `audit_reports` row(s).
9. **Diff scope.** `git diff --stat` shows only the API and frontend files the header names, plus the docs the hook names.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (Steps 1–5 done, criteria with
signals, test counts, files). Flip the spec-plan `**Status:**` line to `built` and run
`uv run python scripts/spec_status_rollup.py --write` (never hand-edit the generated tables). Update
the `map/` rows the `docs_sync` hook names (map/01 audit + Home rows, map/03 runtime flow for the
hosted audit job). This is the spec's last task — after the rollup, the unit is done.
