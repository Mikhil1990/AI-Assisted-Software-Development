# Spec Plan: "How it is deployed" write-up (§07) and the Check deployment button

**Status:** `built` · 2026-09-19 · unit R20 · tasks/01 + tasks/02 built and stub-verified (ADR 0173; no ontology change, no migration) · not verified: a live cloud / GitHub App read (workflow test A8), a Postgres run, a real-browser pass
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** R20 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `deployment`
**Depends on:** `infra-audit` (`agent_core/cli/infra.py`, `agent_core/infra_audit.py::run_live_inventory`),
the pipeline read (`agent_core/integrations/pipeline_query*.py`), the R12 federated grants and the
`cloud_credentials` seam (ADR 0078/0079), the stored grants (`org_cloud_grants`) and repo
connections, the audit-report store (`audit_reports`), the hosted-job pattern
(`enqueue_audit_job`, `orchestrator.py::_run_job`), the baseline-section post path
(`POST /api/baseline/sections`), and the Activity page (`Activity.tsx` / `WorkRow.tsx`).
**Governing ADR:** [0173](../../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)
(read in full before any task; it supersedes
[0172](../../../../decisions/0172-baseline-section-07-is-a-cloud-read-human-confirmed-write-up-rendered-by-code-and-deployment-checking-is-view-only.md)
§1–§3 and keeps §4). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
[0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md),
[0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md),
[0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md),
[0149](../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md),
[0163](../../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md),
[0166](../../../../decisions/0166-turning-an-agent-on-or-off-is-org-configuration-so-it-is-admin-only.md).

---

## Why this spec exists

The owner wants the deployment story captured **once per product** and every deployment check to
read it. The first design (ADR 0172) built a new ontology-v4 questionnaire; implementing it
surfaced that **`agent-cli infra-audit --report-baseline` already reads the cloud and posts §07**
— so the owner chose **reuse and extend** (ADR 0173). This spec wires the existing reads into one
hosted, product-scoped §07 run behind a Product-tab button, extends the pipeline read with the
trigger facts the button needs, and adds the view-only **Check deployment** button on the Activity
page. **No agent deploys, nothing is triggered, no poller** — pressing only reads.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| 1 | ~~§07's shape: reuse `infra-audit` + extend, vs the ADR 0172 questionnaire~~ | closed — ADR 0173 §1 (user, 2026-09-19: **reuse**); VD1 |
| 2 | ~~Where the trigger facts come from~~ | closed — ADR 0173 §2; user 2026-09-19: read proposes, sign-off confirms (VD2) |
| 3 | ~~Structured facts vs AI prose for the button~~ | closed — ADR 0173 §1/§4: the button reads the stored findings JSON; §07 stays LLM-narrated, digest-hashed over findings (VD1) |
| 4 | ~~The person's confirm: second step vs the ratification gate~~ | closed — ADR 0173 §3: the `sre_ops` ratification **is** the confirm; additions via authored §07 (VD3) |
| 5 | ~~Hosted trigger, placement, automatic vs pressed~~ | closed — ADR 0173 §2; user 2026-09-19: **Product tab, a button**, binding from the stored grant (VD4) |
| 6 | ~~§07's scope key~~ | closed — ADR 0173 §2: product-scoped per ADR 0092; `repo_connection_id` is provenance only (VD4) |
| 7 | ~~Is ontology v4 still needed; the migration~~ | closed — ADR 0173 §1: **no** — version stays 3, no migration; VD5 |
| 8 | ~~Which run the job looks for; the branch fallback~~ | closed — ADR 0172 §4 kept, refined by ADR 0173 §4; user 2026-09-19: merged → `merge_commit_sha` via a read-only PR read, else "not merged yet"; additive `PipelineRun.branch` (VD6) |
| 9 | ~~Sizing and session split~~ | closed — VD7 (two tasks, no migration; the owner may combine them in one sitting) |

**No open rows.**

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **§07's structured source is the audit findings, not a questionnaire.** The proposed ontology v4 is dropped: `CURRENT_ONTOLOGY_VERSION` stays 3, **no migration**, profile completeness untouched. `audit_reports` stays the store — kinds `infra` (inventory), `pipeline` (pipelines + runs JSON, already persisted by `cmd_pipeline_audit`), and the new `pipeline_status` (VD6). §07's text stays LLM-narrated (the existing `infra-audit` pass); the button reads findings, never prose. The `input_digest` is hashed over the findings, so narrative rewording never churns §07's version — this already works and is preserved. |
| **VD2** | **Triggers ride the pipeline read's findings, proposed and confirmed.** `cmd_pipeline_audit`'s findings gain a per-pipeline `trigger` (`merge_to_main｜tag｜manual｜schedule`), proposed by the read where its API or definition shows it (GitHub's workflow file, the AWS pipeline definition; an LLM-free mapping), left for sign-off to confirm where it can't. The proposal is structured data in the findings JSON — the §07 narrative may describe it, but the facts live in the findings. |
| **VD3** | **One gate: the `sre_ops` ratification of §07.** Confirming trigger facts, signing, and correcting are all the existing §07 ratification (`SECTION_ACCOUNTABLE_PERSONA["07"]="sre_ops"`, `_require_section_ratification_approver`) — no second confirm step. What the read cannot see (manual steps, other subscriptions) enters as an authored §07 correction through the existing authored-section post, re-staling the signature (ADR 0035/0047). |
| **VD4** | **The hosted §07 run.** A **"Read the cloud" button on the Product tab** (admin or `sre_ops`; members see state in words, ADR 0166 §2) enqueues one hosted job shaped like `enqueue_audit_job` (`_helpers.py:2890`) — never through `ALLOWED_HTTP_JOB_ACTIONS`. The worker resolves the cloud binding from the **org's stored grant** (`org_cloud_grants`) and the repo binding from the stored repo connection — never CLI args — through the `cloud_credentials` seam (ADR 0079), runs **both reads** (infra inventory + the extended pipeline read), and posts **one product-scoped §07** via the existing post path, `input_digest` over the combined findings, `produced_by="track-c:infrastructure"`, `repo_connection_id` as provenance only. Nothing automatic during setup; no timer, no webhook (ADR 0068). |
| **VD5** | **No migration.** `audit_reports` and `baseline_sections` already hold everything. **Any future migration id must stay ≤ 32 characters** (Postgres `alembic_version` is `VARCHAR(32)`; `0055_product_profiles_ontology_v3` is already 33 — the defect's standing precedent). |
| **VD6** | **The `pipeline-status` job and its result.** Enqueued server-side (like `enqueue_audit_job`), run as an `agent-cli` subprocess (`orchestrator.py::_run_job`), so it needs a CLI subcommand. It reads the run row's PR from GitHub read-only: **merged → the run of its `merge_commit_sha`**; **not merged → "no run found yet — the PR isn't merged yet"** (a success path, owner 2026-09-19). Branch fallback: newest run on the pipeline's branch — `PipelineRun` gains an additive optional `branch` (GitHub `head_branch`; Azure `sourceBranch` minus `refs/heads/`; AWS none → newest overall), **always labelled as the pipeline's newest run, never as this commit's**. State mapping unchanged: `queued`/`in_progress` → still running; `completed`+success → passed; `completed`+failure → failed. The result is stored as **`audit_reports` kind=`pipeline_status`** with the run's `run_id` (the jobs table has no result column; no DDL). One result line per applicable pipeline, each with its URL; suggested next steps are plain text only. |
| **VD7** | **Eligibility is one server-side helper.** A build's PR lives in `runs.pr_number` (native) or the `feature_build_pr` approval's `pr_url` (hosted, `plan_build.py`); `ActivityItem` has no PR field. One shared helper — used by both the enqueue check and the Activity page — decides: succeeded Feature Build run + opened a PR + §07's confirmed findings list ≥ 1 `merge_to_main`/`tag` pipeline. Press = any org member who can see the dossier (read-only). No timer, no webhook (ADR 0068); independent of the `cloud_change` gate removal. |
| **VD8** | **Two tasks, `tasks/01` → `tasks/02`, no migration.** tasks/01 = the reads' extension (trigger proposal, additive `branch`) + the hosted §07 run (route, job, Product-tab button, product-scoped post) + the eligibility helper. tasks/02 = the `pipeline-status` CLI action + `pipeline_status` storage + the Activity button and card. Each task's Evaluation Criteria are verified in full before the next starts; the owner may run both in one sitting (the unit catalog's R20 prompt). |

## Out of scope — stop and say so if a diff reaches these

- Anything that deploys, merges, re-runs, approves or queues a change in the customer's cloud or repo (ADR 0149/0152).
- The `cloud_change` gate removal (backlog item 1) — this spec must not read or depend on it.
- Automatic merge detection, webhooks, schedules, pollers (ADR 0068); an automatic read during setup.
- Re-checking cloud pieces on a button press (owner, 2026-09-19: the button answers the pipeline run only).
- The ontology (any version bump, any new field, any questionnaire) — dropped by ADR 0173 §1.
- Any migration.

## Review Notes — the regressions a naive reading passes

1. **The button never reads the §07 narrative.** If a diff parses prose for pipeline/trigger facts, it contradicts ADR 0173 §1/§4; the facts come from the stored findings JSON.
2. **The hosted §07 run binds from the stored grant, never CLI args.** A worker that requires `--subscription`/`--repo-connection-id` to be passed in is the CLI-only defect reappearing hosted.
3. **The digest stays findings-hashed, never narrative-hashed** — a narrative-hashed digest churns §07's version on every run and re-stales the signature for no reason.
4. **One gate, not two.** A second "confirm the findings" step beside the `sre_ops` ratification contradicts ADR 0173 §3.
5. **"No run found — the PR isn't merged yet" is a success path, not an error.** The job must read the PR's merged state first; showing the PR-head commit's run as if it were the merge commit's run is the defect.
6. **The branch-fallback result is visibly labelled** as the pipeline's newest run, not as this commit's run.
7. **Eligibility is the shared server-side helper** — the SPA deciding eligibility from `ActivityItem` alone (no PR field) is the defect; hosted runs keep their PR only in the `feature_build_pr` approval.
8. **The trigger proposal is an LLM-free mapping** of what the read returned; an LLM call inside the proposal path contradicts VD2.
9. **Both DB backends** — only `monitoring_db` store functions; no backend-specific SQL; no migration.
10. **No tests added** (K7) — verification is via the existing suite plus the named commands in the task files.

## Start here

**One session at a time: `tasks/01` → `tasks/02`** (no migration, so the one-migration limit holds trivially). The owner may combine both into one sitting — the paste-ready prompt is in the unit catalog's [R20 entry](../../../../roadmap/unit-catalog.md); the per-task verification order does not change.

| Session | Task | Stream | Delivers |
|---|---|---|---|
| 1 | [tasks/01](tasks/01-extend-reads-hosted-section-07-run-and-eligibility.md) | `deployment` | trigger proposal + additive `branch` + hosted §07 run (route, job, Product-tab button, product-scoped post) + eligibility helper |
| 2 | [tasks/02](tasks/02-pipeline-status-job-and-activity-button.md) | `deployment` | `pipeline-status` CLI action + `pipeline_status` report + Activity button and card |
