# tasks/02 — SPA: the request form loses the repo input; docs reconcile set; close the loop

**Stream `agent-context`. No migration.** Touches
`agent_monitoring/frontend/src/components/RaiseRequestModal.tsx`,
`agent_monitoring/frontend/src/api.ts` (`openDossier`), the `map/` rows and workflow-doc sections
named in VD9, and one dated ledger entry. Starts **only after tasks/01's Evaluation Criteria are
verified in full** (CLAUDE.md §2, grouped-session condition 2).

## ⚠️ Before you start

- Read [ADR 0176](../../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
  §1/§5 and the spec's §Verified Decisions (VD1, VD2, VD9). **Closed, not choices:** the form has
  no repo input of any kind; the old route gets no alias; the reconcile set below is the reconcile
  set, not a suggestion (A4).
- Read `agent_monitoring/frontend/src/components/RaiseRequestModal.tsx` in full (167 lines) — the
  `repos`/`repoId` state, the `fetchRepoConnections` call and the "No repo is connected yet" guard
  are what you are removing; the kind dropdown, the PR-url field and the submit flow stay.
- Read `agent_monitoring/frontend/src/api.ts::openDossier` (`:1035`) and the
  `docs/constitution/product/map/05-surface-map.md` rows named in VD9 before editing either.
- Confirm tasks/01 landed: `grep -c "repos/{repo_id}/dossiers" agent_monitoring/api/_app.py` →
  **0**. If it is not, stop — this task has nothing to reconcile.
- `uv sync --extra dev --extra monitoring && uv run pytest` and report the count (expected: the
  count tasks/01 recorded). Frontend check command:
  `cd agent_monitoring/frontend && npx tsc -b && npm run build` (repo convention — no frontend
  test runner).

## Steps

1. **`api.ts::openDossier`.** Drop the `repoId` parameter; the request targets
   `/orgs/${orgId}/dossiers` with the unchanged body (VD2).
2. **`RaiseRequestModal.tsx`.** Remove the `repos`/`repoId` state, the `fetchRepoConnections`
   call and the no-repo guard; submit calls the new `openDossier(identity.org_id, …)`. A request
   with zero repos connected submits normally (VD2). The header comment (lines 1–12) is updated to
   state the product-scoped intake — ADR 0104 §1's contract, no repo in it.
3. **`map/05-surface-map.md`.** Three rows: §1's `open-dossier` row (new argv, no clone on the
   default path, the PR's-own-connection clone on the PR path), §2's intake route row (the new
   path; the old route recorded as deleted 2026-09-20 by ADR 0176, no alias), and the §7 summary
   line (`:1411`).
4. **`map/04-data-contracts.md`** — the route note that says the path keeps `repo_id` as the clone
   target (`:763`) is corrected to the new shape.
5. **`map/01-feature-map.md`** — the `open-dossier` "Invoked by" row (`:147`) names the new route
   and the narrowed argv.
6. **Workflow docs.** `docs/architecture/workflows/02-persona-work-cycle.md` rows 1–2 (the route
   anchor, the "user picks one repo" wording, the job's read shape, the per-run clone moved to the
   PR path) and `docs/architecture/workflows/03-agent-test-workflows.md` A1/A2. These docs
   describe the code as it is after this spec — the edits land in this task because that is when
   the code matches them.
7. **Unit catalog.** Update the gap **G4d** row in
   `docs/roadmap/unit-catalog.md` § *Cross-cutting gaps still open*: from "decided" to
   "decided + built", with the spec link.
8. **Ledger.** Append one dated entry to **`docs/status/phase-b-implementation-log.md`** (the
   phase log — a spec-lane session never writes the stream ledger; ADR 0066 / §10) naming the
   stream, the SPA change, the reconcile set covered, and the before/after counts. Status ledgers
   like `backend-ui.md` get no rewrite — if the intake's one-line summary there needs the new
   route, it is a dated correction appended, never a history rewrite (N12).
9. **Run the status rollup** if the spec's Status line moved this session:
   `uv run python scripts/spec_status_rollup.py --write` — never hand-edit the generated blocks.

## Evaluation Criteria

- `grep -n "fetchRepoConnections\|repoId" agent_monitoring/frontend/src/components/RaiseRequestModal.tsx`
  → **0 hits**.
- `grep -n "repos/" agent_monitoring/frontend/src/api.ts` → **0 hits on the dossier call**; the
  `openDossier` function posts to `/orgs/${orgId}/dossiers` exactly once.
- `cd agent_monitoring/frontend && npx tsc -b && npm run build` → **exit 0**, no type errors.
- `uv sync --extra dev --extra monitoring && uv run pytest` → **all tests pass**, count level with
  tasks/01's (frontend-only task; any backend drift is investigated before closing, not absorbed).
- Every VD9 reconcile target shows the new shape:
  `grep -rn "repos/{repo_id}/dossiers" docs/constitution/product/map/ docs/architecture/workflows/`
  → **0 hits** (ADR 0104's historical Context mentions are quotations of the past and stay; if a
  hit is one of those, it is named in the session notes, not edited — ADRs are append-only, N13).
- `grep -n "G4d" docs/roadmap/unit-catalog.md` → the gap row reads **built**, with the spec link.
- The phase-log entry (step 8) is dated and names the stream; **no** `agent-context.md` write — a
  spec-lane session writes the implementation log only (ADR 0066).

## Close the loop

- The ledger entry (step 8) is the session's close. It names: files touched, evaluation criteria
  met and by what signal, the pytest before/after counts, anything left unverified and why, and
  exactly where the next session starts (this spec is `built` when both tasks are done — flip the
  spec-plan `**Status:**` line and run the rollup; do not edit any generated table by hand).
- No `direction-wedge.md` write — the direction change was recorded at decision time
  (2026-09-20); this is a build event.
