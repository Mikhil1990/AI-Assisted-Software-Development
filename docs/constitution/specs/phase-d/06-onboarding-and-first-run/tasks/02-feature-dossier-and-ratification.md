# Task 02: Feature Dossier, Persona Ratification, Webhook Re-index, Handoffs

**Spec:** [Onboarding & First-Run Experience](../spec-plan.md) — Implementation Plan steps 6–10
(`approvals` schema extension, dossier open + agent sequencing, dossier + ratification UI,
webhook-driven re-index, next-steps handoffs)

**Depends on:** [Task 01](01-connect-index-and-checklist.md) — a connected, checklist-complete repo
connection is the precondition for opening a dossier against it.

All decisions answered — see spec-plan.md § Verified Decisions D5, D6, and
[ADR 0022](../../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md).
**D5 is the one decision in this spec that narrows a closed root decision (R3).** Do not extend
persona gating beyond the five gate types this task builds — see Review Notes.

**Progress: all ten Steps done and verified (2026-08-24)** — schema, DB CRUD, dossier open/get/claim
routes, the three persona-gated approval types wired into `approve_approval`/`reject_approval`
(Steps 1–6, first session), plus the dossier/ratification UI, webhook-triggered re-index, staleness
indicator, and next-steps handoffs (Steps 7–10, second session, same day). This task file — and this
spec — is complete. See `docs/status/phase-d-implementation-log.md`'s two dated entries for what was
verified each session and the judgment calls made along the way (section 11's ratification mechanism,
below, and Step 7's UI verification limits).

---

## ⚠️ Before you start — address these first

**1. The `approvals` table already has almost everything this needs except `persona`.** Read
`agent_monitoring/db_sqlite.py:177-237` (`create_approval`, `create_patch_approval`, `list_approvals`,
`get_approval`, `resolve_approval`) and `agent_monitoring/api.py:131-205` (`_approve_patch_approval`,
`approve_approval`, `reject_approval`) before writing anything — the state machine, `type`-based
branching, and `resolved_by` (added by spec 03's migration `0005_actor_attribution.py`) are the
pattern the three new gate types extend, not replace. `db_postgres.py` has the same functions in
parallel (A7) — check it in step with `db_sqlite.py`, don't do one and forget the other.

**2. New Alembic revision, chained after `0005_actor_attribution`.** Add nullable
`approvals.persona TEXT` (down_revision = `"0005_actor_attribution"`) — follow `0005`'s own docstring
and `upgrade()`/`downgrade()` shape exactly (`op.add_column` / `batch_alter_table(...).drop_column`).
Do not touch `resolved_by` — spec 03 already decided against a paired `persona` column *for that
spec's scope* (D6 there); this task is what makes `persona` the right call now, for the dossier gates
specifically, per [ADR 0022](../../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md).

**3. Three new `type` values, following the existing `code_correction_patch`/`code_correction_pr`
pattern exactly:** `feature_scope` (persona `business_stakeholder`), `feature_spec` (persona
`product_manager`), `test_coverage` (persona `qa_test_owner`). Plus: populate `persona =
"tech_lead"` on the existing blast-radius-escalation approval path (spec 03's row 7 mechanism,
currently unlabeled) — this is a one-line addition to wherever that approval is created, not a new
gate type. Domain Expert (section 12) is **ratification without a blocking approval-queue gate** —
Glossary is lower-stakes; record its ratification as a simple status flip on the dossier record
itself (see step 4), not a fifth `approvals` row. Confirm this reading against spec-plan.md's D5 text
before deviating.

**4. Self-service persona claiming is the whole access-control story here (ADR 0022) — do not build
role assignment.** `POST /api/dossiers/{id}/claim` just needs: is this persona slot already claimed on
this dossier, and if not, record `claimed_by = identity.user_id` for it. No admin UI, no per-org
persona roster, no `platform_roles`-style table. A user resolving a gate they haven't claimed → 403;
claiming an already-claimed slot → 409 or a no-op returning the existing claim, your call, but pick
one and be consistent.

**5. Dossier state needs a home — decide `dossiers` table vs. columns on `runs` before writing
migrations.** Read `runs`' current schema (`0001_baseline.py`, plus any later revisions touching it)
first. If a dossier cleanly wraps one `run_id` per constituent agent run (Product Understanding,
Change Impact, Incident Learning, Feature Build each produce their own `runs` row already), a small
new `dossiers` table (`id`, `repo_connection_id`, `pr_url` nullable, `status`, `sections_json` or five
explicit boolean/enum columns for 01/03/12/11/10, `opened_at`, `closed_at`) that references those
`run_id`s is simpler than overloading `runs`. Do not build a `Section`/correspondence-graph table —
five known, fixed sections is not a generic graph, and D5 explicitly excludes that mechanism.

**6. Agent sequencing reuses the existing six agents' entry points — it does not reimplement them.**
Trace how Product Understanding, Change Impact Analysis, Incident Learning, and Feature Build are
each already invoked (`agent-cli` subcommands per CLAUDE.md §8, or direct Python calls if that's how
`JobWorkerPool` already runs them from task 01's pattern) and chain them as sequenced jobs against the
same PR/repo, writing results into the dossier's section fields as each completes — do not fork a
second invocation path for "dossier mode."

**7. A repo with no PRs yet has nothing for sections 11/10 to amend (Risks, already named in
spec-plan.md).** Product Understanding can still open the dossier and draft 01/03/12 against the repo
as a whole. Build this as a real partial state (sections 11/10 show "waiting for a PR", not an error)
— consistent with steps 3-4's checklist-style partial-progress pattern from task 01.

**8. `GitHubWebhookHandler` is one class, reused by three cloud adapters — don't touch the adapters,
extend the handler.** `cloud_deployment/agent_serverless/adapters/azure_functions.py:30` is canonical;
GCP (`gcp_functions.py:22`) and AWS (`aws_lambda.py:20`) both import it. A push event triggering
reindex is new handling *inside* `GitHubWebhookHandler`, not per-adapter logic.

**9. Re-check the baseline.** `uv run pytest` before your first edit; confirm against task 01's
close-out count.

---

## Steps

1. ✅ **Alembic revision `0007_dossier_persona_gates`**: `approvals.persona` column, `dossiers` table
   per Before-you-start #5 (`sections_json`/`claims_json`, `primary_run_id` FK to `runs`).
2. ✅ **`db.py`/`db_sqlite.py`/`db_postgres.py`**: dossier CRUD (`create_dossier`, `get_dossier`,
   `get_dossier_by_run_id`, `set_dossier_primary_run_id`, `update_dossier_sections`,
   `update_dossier_claims`, `close_dossier`), and `create_approval` extended to accept `persona`.
3. ✅ **`POST /api/orgs/{id}/repos/{repo_id}/dossiers`**: opens a dossier against a chosen PR (or the
   repo, Product-Understanding-only per #7), enqueues `agent-cli open-dossier` (the sequenced-agent
   job from #6, `agent_core/cli.py::cmd_open_dossier`).
4. ✅ **`GET /api/dossiers/{id}`**: section status (drafted/pending-review/ratified per section,
   plus the `waiting_for_pr`/`waiting_for_build` partial states per #7), persona claims, and the
   dossier's own `approvals` rows.
5. ✅ **`POST /api/dossiers/{id}/claim`**: self-service persona claim, per #4.
6. ✅ **Wired the three new gate types + the Tech Lead label** into `approve_approval`/`reject_approval`
   — reuses the existing `POST /api/approvals/{id}/approve|reject` routes, no new approval endpoints.
   **One addition beyond this step's literal text**, needed to satisfy the Evaluation Criteria below:
   sections 11 (Tech Lead) and 12 (Domain Expert) have no `approvals`-row gate named anywhere in this
   task's Before-you-start block (only 3 new types + the Tech Lead *label* on the pre-existing,
   unrelated `code_correction_pr` type are specified) — confirmed with the user before building
   rather than guessed: both ratify as a plain, persona-claim-gated status flip via a new
   `POST /api/dossiers/{id}/sections/{11,12}/ratify`, never a `code_correction_pr`-typed approval
   (which would have repurposed a gate documented as "`gh pr merge`" for an unrelated action, and
   risked exactly the R3-creep the Review Notes warn against).
7. ✅ **Dossier + ratification UI** (`frontend/src/pages/Dossier.tsx`): open a dossier, watch sections
   fill in as agents complete, claim a persona slot, approve/reject a gate, see the Business
   Stakeholder go/no-go as the closing action.
8. ✅ **Webhook-triggered re-index**: `GitHubWebhookHandler._handle_push` (Before-you-start #8)
   recognizes a push event for a connected, already-onboarded repo (matched by `remote_url`, cross-
   org) and enqueues the same `onboard-repo` job task 01's onboarding uses, against the new HEAD.
   `POST /api/orgs/{id}/repos/{repo_id}/reindex` does the same, manually triggered.
9. ✅ **Staleness indicator**: `GET .../onboarding` returns a computed `stale` boolean
   (`last_push_seen_at` set and newer than `last_reindexed_at`, or no reindex yet) — surfaced in
   Settings' onboarding panel. Simple threshold, no new scoring mechanism.
10. ✅ **Next-steps handoffs**: once a dossier closes, `Dossier.tsx` links to invite a teammate
    ([01](../../01-accounts-orgs-and-repo-connections/spec-plan.md), a working link into Settings),
    and states plainly that the VS Code extension
    ([07](../../07-vscode-surface-parity/spec-plan.md)) and Slack
    ([08](../../08-notification-and-async-approval/spec-plan.md)) aren't available yet — both specs
    are unbuilt, so a dead link would be worse than honest text; those specs' own flows stay out of
    scope here.

---

## Evaluation Criteria

- [x] `approvals.persona` exists and is populated on every new gate type and on the Tech Lead
      escalation path; `resolved_by` behavior is unchanged — **verified live 2026-08-24**: seeded a
      real `open-dossier` run, created all four persona-labeled types via `db.create_approval`, and
      confirmed `resolved_by` still records the resolving identity's email on every one
- [x] Opening a dossier against a real PR on a connected repo produces, over time, all five sections'
      status moving from unstarted → drafted → pending-review → ratified as agents complete and
      personas approve — **verified live 2026-08-24** via the full API sequence (claim → approve
      `feature_scope` → approve `feature_spec` → ratify 12 → ratify 11 → approve `test_coverage` →
      approve the closing `feature_scope`), ending with `dossier.status == "closed"`. **Not verified
      against a real GitHub PR** — no `gh`/GitHub write credentials in this environment (same
      constraint task 01's own session noted); `cmd_open_dossier`'s no-PR path (sections 01/03/12
      only) *is* verified against a real local repo via a direct CLI run
- [x] A user who has not claimed a persona slot gets `403` attempting to approve/reject that gate;
      after claiming, the same call succeeds — **verified live 2026-08-24** for both an `approvals`
      gate (`feature_spec`) and a status-flip section (`12`)
- [x] Two different users can claim two different persona slots on the same dossier; the same user can
      claim more than one (solo-onboarding case, per spec-plan.md Risks) — **verified live
      2026-08-24**: claiming `tech_lead` then `domain_expert` as the same (local-mode) identity both
      returned 200; the claim/re-claim (409 vs. no-op) behavior was also exercised
- [x] A dossier opened against a repo/PR with no prior PRs still opens, with sections 11/10 visibly
      "waiting for a PR" rather than erroring — **verified live 2026-08-24** via a direct
      `agent-cli open-dossier` run against a real local repo clone (no `--pr-url`)
- [x] The Business Stakeholder go/no-go is the last gate resolved before the dossier's `status` flips
      to closed — **verified live 2026-08-24**; also found and fixed a bug where the closing
      `feature_scope` approval could be resolved before the opening one, incorrectly closing the
      dossier without ratifying section 01 — the closing gate now only opens once the first
      `feature_scope` approval is itself no longer `pending`
- [x] A push to a connected, onboarded repo triggers a reindex job without manual action; `POST
      /api/orgs/{id}/repos/{repo_id}/reindex` triggers the same job manually — **verified live
      2026-08-24**: a signed synthetic push payload against `GitHubWebhookHandler.handle_request`
      matched a seeded `repo_connections` row by `remote_url` and enqueued a real `onboard-repo` job
      (`job_id` returned); `POST .../reindex` verified separately via `TestClient` returning a queued
      job of the same shape
- [x] The staleness indicator changes state when a reindex is overdue (simulate by holding back a
      webhook delivery in a test) — **verified live 2026-08-24**: `GET .../onboarding`'s `stale`
      flipped `true` after `db.record_repo_connection_push_seen` with no matching
      `record_repo_connection_reindexed` yet, and back to `false` once reindex was recorded
- [x] No route or UI outside `/api/dossiers/*` and the three new gate types checks `persona` — grep
      confirms the check is confined to what this task built (R3 holds everywhere else) — **verified
      2026-08-24**: `grep -rn '"persona"' agent_monitoring/api.py agent_core/cli.py` matches only the
      dossier claim/ratify/gate-approval code paths
- [x] `uv run pytest` passes at task 01's close-out count or higher — **77 passed, unchanged**,
      verified 2026-08-24 (no new tests written — not asked this session, K7)
- [x] `docs/status/backend-ui.md`, `docs/product/approval-model.md` § *Gate types* / *What the schema
      does not have*, `docs/product/personas.md` summary table, and any `map/` rows are reconciled
      (A3/A4) — done 2026-08-24; `decided_by` was **not** added as a column (see task text above) —
      `persona` is the only schema addition, and approval-model.md now says so explicitly rather than
      leaving `decided_by` listed as still-missing

- [x] `Dossier.tsx` renders the five sections and drives claim/approve/reject/ratify against a real
      dossier — **verified 2026-08-24** via `npx tsc --noEmit` (clean) and `npm run build` (clean),
      plus a live `TestClient` sequence exercising the exact API shape the page consumes (`GET
      /api/dossiers/{id}` → claim → approve `feature_scope` → sections update → claim `domain_expert`
      → ratify `12`), confirming the `Dossier`/`Approval` type shapes match what the backend returns.
      **Not click-tested in a real browser** — no way to drive a browser session in this environment;
      the same constraint task 01's and this task's earlier session both noted for the equivalent gap

**Pre-existing, unrelated issue re-encountered (not fixed, same as task 01's session flagged):**
running the full HTTP job-queue path (`enable_worker_pool=True`, a real subprocess
`agent-cli open-dossier` dispatched by `JobWorkerPool`) reproduces the same
`agent_monitoring/db_sqlite.py::init_db()` concurrency bug task 01 found — two threads calling
`get_connection()` at once can both enter Alembic's `EnvironmentContext`, and one raises `KeyError:
'script'` in `alembic/util/langhelpers.py::_remove_proxy`, killing the dispatcher thread before the
job runs. Reproduced here only by starting the worker pool immediately after opening a dossier (the
dispatcher thread's first `get_connection()` races the main thread's); calling `cmd_open_dossier`
directly (no job queue in the loop) is unaffected and is what verified the criteria above. Still not
this task's seam to fix.
