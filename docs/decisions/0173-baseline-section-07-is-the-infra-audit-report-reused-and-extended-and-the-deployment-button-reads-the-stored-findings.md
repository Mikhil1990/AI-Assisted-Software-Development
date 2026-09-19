# 0173. Baseline §07 is the infra-audit report, reused and extended; the deployment button reads the stored findings

**Status:** Accepted
**Date:** 2026-09-19
**Stream:** `deployment`
**Supersedes:** [ADR 0172](0172-baseline-section-07-is-a-cloud-read-human-confirmed-write-up-rendered-by-code-and-deployment-checking-is-view-only.md)
**§1–§3** (the ontology-v4 questionnaire, the code renderer, the Settings → Cloud panel) **and §5's
migration sentence** — those are withdrawn; a Mode B session (2026-09-19) found
`agent-cli infra-audit --report-baseline` already reads the cloud and posts §07, and the owner chose
reuse over a parallel questionnaire. ADR 0172's **§4 survives**: the Check deployment button stays
view-only, on the Activity row of a succeeded build-with-PR, one line per applicable pipeline, any
org member presses, nothing triggered, no poller (ADR 0068) — refined here, not reopened.
**Builds on:** [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the `cloud_credentials` seam), [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md),
[ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(§07 is product-scoped), [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §2
(input-digest churn control, version bump), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md) §1
(the propose-and-confirm pattern, applied to findings instead of questionnaire answers),
[ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) /
[ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md),
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md),
[ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) (the hosted-job shape).

## Context

ADR 0172 specified a new ontology-v4 questionnaire (`pipelines`, `cloud_pieces`) as §07's structured
source. While implementing it, the Mode B session found that **`agent-cli infra-audit
--report-baseline` already does most of this**: `run_live_inventory` (`agent_core/infra_audit.py:128`)
reads the cloud through the federated `infra_read` grant, an LLM narrates, and the narrative is
posted as §07 via `POST /api/baseline/sections` with `input_digest` hashed over the **findings** (not
the narrative), so an unchanged cloud does not churn the section's version. What it lacks: it never
reads **pipelines or their triggers** (the separate `pipeline-audit` lists pipelines and runs but not
triggers), it has **no hosted path** (CLI-only, from a developer's machine, taking `--repo-connection-id`
and tenant args), and §07's post predates ADR 0092's product scoping. The owner decided on reuse:
**extend infra-audit, build nothing parallel to it.** Re-decided 2026-09-19 in the Mode A session.

## Decision

### 1. §07's source is the audit reports — no ontology v4, no questionnaire

The structured record behind §07 is the **findings JSON the audit reads already store** in
`audit_reports` (kind `infra` and kind `pipeline`; `cmd_pipeline_audit` already persists
`pipelines` + `runs` as structured findings beside the narrative). The proposed ontology v4
(`pipelines` / `cloud_pieces` record_list fields) is **dropped**: nothing consumes profile answers
for this anymore, so `CURRENT_ONTOLOGY_VERSION` stays 3, **no migration runs**, and profile
completeness is untouched. A §07 rendered by code from a questionnaire is likewise dropped —
the narrative stays LLM-drafted, but the **button never reads prose** (see §4).

### 2. The hosted run: one press on the Product tab reads the cloud and posts §07

A **"Read the cloud" button on the Product tab**, pressed by the org admin or the `sre_ops` holder
(enqueues like `enqueue_audit_job`, `agent_monitoring/api/_helpers.py:2890` — never through
`ALLOWED_HTTP_JOB_ACTIONS`), starts one hosted job that:

- resolves the cloud binding from the **org's stored grant** (`org_cloud_grants`: subscription,
  resource group, regions) — never from CLI args — through the `cloud_credentials` seam (ADR 0079),
  and the repo binding from the stored repo connection;
- runs **both reads**: the infra inventory and the pipeline read (`pipeline_query`), the latter
  **extended** to propose each pipeline's **trigger** (`merge_to_main | tag | manual | schedule`)
  from what its API or definition can show, added to the structured findings;
- posts **one** §07 for the **product** (ADR 0092 scoping; `repo_connection_id` rides along as the
  read's provenance only) whose narrative covers the inventory and the pipelines, with the
  `input_digest` hashed over the combined findings — unchanged cloud, unchanged §07 version;
- nothing is automatic during setup, no timer, no webhook, no poller (ADR 0068).

Placement: the **Product tab** (owner, 2026-09-19 — it feeds the setup flow), not Settings → Cloud.

### 3. The person's confirm is the §07 ratification

There is **no second confirm step** beside the write-up: §07's ratification gate — owned by the
`sre_ops` persona (`SECTION_ACCOUNTABLE_PERSONA["07"]`, `_require_section_ratification_approver`) —
**is** the confirm, including of the trigger facts riding the findings the section was posted from
(ADR 0140's propose-and-confirm, one gate). Anything the read cannot see (manual steps, resources in
other subscriptions) enters as an **authored §07 correction** through the existing
authored-section post, which re-stales the signature exactly as any change does (ADR 0035/0047).

### 4. The Check deployment button reads the stored findings

Unchanged from ADR 0172 §4 in posture: view-only, Activity row of a succeeded build-with-PR, one
line per applicable pipeline, any org member presses, nothing triggered. Refined on two points the
implementation exposed:

- **Which run to find:** the job reads the PR from GitHub (read only). **Merged → the run of its
  `merge_commit_sha`** (a build run stores no commit SHA, and after a merge the pipeline runs on the
  merge commit, not the PR's last commit). **Not merged → "no run found yet — the PR isn't merged
  yet"**, a success path. The earlier head-SHA-of-the-PR-head match is replaced by this.
- **Branch fallback:** the newest run on the pipeline's branch — `PipelineRun` gains an additive
  optional `branch` field filled by the adapters (GitHub `head_branch`; Azure `sourceBranch` without
  `refs/heads/`; AWS has no branch → newest run overall), always **labelled as the pipeline's newest
  run, never as this commit's run**.

The job is a `pipeline-status` CLI action (the hosted worker runs `agent-cli <action> <argv>`
subprocesses, `orchestrator.py::_run_job`), enqueued server-side from the eligibility check, storing
its result as **`audit_reports` kind=`pipeline_status`** carrying the run's `run_id` (the jobs table
has no result column; no DDL). Button eligibility is computed **server-side by one helper** both the
enqueue check and the Activity page use — a build's PR lives in `runs.pr_number` on native runs and
in the `feature_build_pr` approval's `pr_url` on hosted runs, and `ActivityItem` carries no PR field.
Trigger facts for "which pipelines apply" come from the latest §07-source findings (§2), confirmed by
the §07 signature.

## Consequences

- No ontology version bump, no migration — **any future migration id must stay ≤ 32 characters**
  (Postgres `alembic_version` is `VARCHAR(32)`; `0055_product_profiles_ontology_v3` is already 33
  and is the defect's precedent).
- §07 stops being empty once the read runs and `sre_ops` signs; the narrative's wording may vary
  run to run without churning the version (findings-hashed digest), and the button is immune to
  that wording because it reads findings, not prose.
- `pipeline_query` grows a `trigger` proposal and an additive `branch` field; both are additive on
  frozen dataclasses (R16's `region` precedent).
- The first hosted use of customer-cloud read credentials on a user action still cannot be verified
  without a real cloud — the spec records what a live check can and cannot prove; workflow test A8
  remains the live acceptance.

## Unit

**R20** — spec [phase-b/47](../constitution/specs/phase-b/47-deployment-write-up-and-check-button/spec-plan.md).
Two tasks, **no migration**: tasks/01 = the reads' extension + the hosted §07 run (route, job,
Product-tab button, product-scoped post, eligibility helper); tasks/02 = the `pipeline-status` job +
result storage + the Activity button and card. The owner may run both in one sitting.
