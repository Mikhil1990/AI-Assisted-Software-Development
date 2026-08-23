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

1. **Alembic revision `0006_dossier_persona_gates`** (or next free number): `approvals.persona`
   column, `dossiers` table (or equivalent) per Before-you-start #5.
2. **`db.py`/`db_sqlite.py`/`db_postgres.py`**: dossier CRUD (create, get, update section status),
   and `create_approval` extended to accept `persona`.
3. **`POST /api/orgs/{id}/repos/{repo_id}/dossiers`**: opens a dossier against a chosen PR (or the
   repo, Product-Understanding-only per #7), enqueues the sequenced agent jobs from #6.
4. **`GET /api/dossiers/{id}`**: section status (drafted/pending-review/ratified per section),
   persona claims, and any open `approvals` rows for it.
5. **`POST /api/dossiers/{id}/claim`**: self-service persona claim, per #4.
6. **Wire the three new gate types + the Tech Lead label** into `approve_approval`/`reject_approval`
   (`api.py:166-205`) — reuse the existing `POST /api/approvals/{id}/approve|reject` routes
   (`api.py:856,871`), no new approval endpoints.
7. **Dossier + ratification UI** (`frontend/src/pages/`): open a dossier, watch sections fill in as
   agents complete, claim a persona slot, approve/reject a gate, see the Business Stakeholder go/no-go
   as the closing action.
8. **Webhook-triggered re-index**: `GitHubWebhookHandler` (Before-you-start #8) recognizes a push
   event for a connected, already-onboarded repo and enqueues the same `--ephemeral` deploy job from
   task 01 against the new HEAD. `POST /api/orgs/{id}/repos/{repo_id}/reindex` does the same,
   manually triggered.
9. **Staleness indicator**: checklist/dossier UI shows the map's age since last successful reindex;
   a simple threshold (e.g. "no reindex since last push" if webhook delivery failed) is enough —
   no new scoring mechanism.
10. **Next-steps handoffs**: after a dossier closes (or the checklist completes), UI links to invite a
    teammate ([01](../../01-accounts-orgs-and-repo-connections/spec-plan.md)), install the VS Code
    extension ([07](../../07-vscode-surface-parity/spec-plan.md)), connect Slack
    ([08](../../08-notification-and-async-approval/spec-plan.md)) — links only; those specs' own
    flows are out of scope here.

---

## Evaluation Criteria

- [ ] `approvals.persona` exists and is populated on every new gate type and on the Tech Lead
      escalation path; `resolved_by` behavior is unchanged
- [ ] Opening a dossier against a real PR on a connected repo produces, over time, all five sections'
      status moving from unstarted → drafted → pending-review → ratified as agents complete and
      personas approve
- [ ] A user who has not claimed a persona slot gets `403` attempting to approve/reject that gate;
      after claiming, the same call succeeds
- [ ] Two different users can claim two different persona slots on the same dossier; the same user can
      claim more than one (solo-onboarding case, per spec-plan.md Risks)
- [ ] A dossier opened against a repo/PR with no prior PRs still opens, with sections 11/10 visibly
      "waiting for a PR" rather than erroring
- [ ] The Business Stakeholder go/no-go is the last gate resolved before the dossier's `status` flips
      to closed
- [ ] A push to a connected, onboarded repo triggers a reindex job without manual action; `POST
      /api/orgs/{id}/repos/{repo_id}/reindex` triggers the same job manually
- [ ] The staleness indicator changes state when a reindex is overdue (simulate by holding back a
      webhook delivery in a test)
- [ ] No route or UI outside `/api/dossiers/*` and the three new gate types checks `persona` — grep
      confirms the check is confined to what this task built (R3 holds everywhere else)
- [ ] `uv run pytest` passes at task 01's close-out count or higher
- [ ] `docs/status/backend-ui.md`, `docs/product/approval-model.md` § *Gate types* / *What the schema
      does not have*, `docs/product/personas.md` summary table, and any `map/` rows are reconciled
      (A3/A4) — this is the change that finally moves `persona`/`decided_by` off approval-model.md's
      "missing" list
