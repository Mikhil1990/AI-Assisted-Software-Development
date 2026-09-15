# U3 · tasks/01 — Settings: declare how many repos, connect, reached-and-read

**Session A.** Stream `deployment`. One migration (`0054`).

## ⚠️ Before you start

- Read ADR 0139 in full, the spec's VD1–VD3 and Review Notes 6 and 8.
- **Closed:** the count is an `org_runtime_config` column, admin-only, no cap, no maximum; a connected
  repo is never edited, only removed (with the cascade in VD3) and re-added; Settings has **two**
  sections; product questions are not shown in Settings at all.
- Read before editing: `pages/Settings/ConnectRepoForm.tsx`, `pages/Settings/OnboardingPanel.tsx`, the
  Settings page that mounts them, `api.ts` repo + runtime-config calls, the store functions for
  `org_runtime_config` and repo disconnect (both backends — `agent_monitoring/db.py` seam), the latest
  migration file. Graph first: `search_graph(name_pattern=".*runtime_config.*", limit=15)`,
  `search_graph(name_pattern=".*disconnect.*|.*delete_repo.*", limit=15)`.
- `scan_root` inputs are already removed by the 2026-09-15 decision; if they are still present, stop and
  say so — that is a separate change.

## Steps

1. Migration `0054_org_runtime_config_expected_repo_count.py`: nullable `INTEGER` + `CHECK (>= 1)`.
   Store read/write in both backends; expose through the existing runtime-config GET and admin-only write.
2. Server: one pure function `repos_readiness(conn, org_id) -> {declared, connected, read, all_read}`
   (VD2). Add it to the Product journey payload and to the Settings repos payload.
3. Repo remove: extend the existing disconnect cascade with VD3 (`block_realizations` for the connection;
   `parts` items whose `repo_url` matches; `product_questions` cascade is added in tasks/03 — leave a
   single call site named for it, no stub table access).
4. SPA Settings → Connected repos, **section 1 "Your repositories"**: if `declared` is null, show only
   "How many repositories make up your product?" (number input ≥ 1, admin; members see "An admin sets
   this"). Then "*connected* of *declared* connected" and the connect form. Under the form, a one-line
   warning: "A connected repository can't be edited. To change it, remove it and add it again — this
   clears everything learned from it."
5. **Section 2 "Reached and read"**: one row per repo — URL, *Reachable* (yes / no + plain reason),
   *Read* (not yet / reading / read *time ago* / failed + Why), buttons *Re-read* and *Remove*. Local
   command, project notes and finish-installing move into a per-row `<details>` "More". Remove opens a
   confirm naming the repo and repeating the warning.
6. When `all_read`: a single banner at the top of Settings → repos: "All *N* repositories are read. **Go to
   Product to answer questions →**" linking to `/app/orgs/:orgId/product`.
7. Reconcile: `map/04` (`org_runtime_config` row), `map/05` (Settings surface), `docs/status/backend-ui.md`
   § repos, help page for connecting repos if it names the old layout.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Migration applies both ways | `uv run alembic upgrade head` then `downgrade -1` then `upgrade head` exit 0 on SQLite; column present: `sqlite3 <db> ".schema org_runtime_config"` shows `expected_repo_count` |
| 2 | Admin-only write | member `PUT/POST` of the count → 403; admin → 200 and GET returns the value (curl output) |
| 3 | `CHECK` holds | writing `0` → 400/422, never stored |
| 4 | Readiness is correct | local run with declared 2, one repo read → payload `{declared:2, connected:1, read:1, all_read:false}`; after second read → `all_read:true` (JSON before/after) |
| 5 | Exactly two sections | `grep -c "<h2" ` on the repos Settings component(s) → 2 section headings; screenshot |
| 6 | Warnings present twice | text "clears everything learned from it" appears under the form and in the remove confirm (grep + screenshot) |
| 7 | Cascade scoped | two-repo fixture: remove repo 1 → its `block_realizations` rows 0, repo 2's unchanged (row counts before/after via `sqlite3`) |
| 8 | Hand-off banner only when all read | screenshot at 1/2 (absent) and 2/2 (present, link resolves) |
| 9 | Nothing broken | `uv run pytest` count ≥ baseline, `npx tsc --noEmit` exit 0, `npx vitest run` count ≥ baseline; X1 connect still reaches install (manual click-through note) |
