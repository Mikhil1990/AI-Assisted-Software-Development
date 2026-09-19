# tasks/01 — extend the reads, the hosted §07 run on the Product tab, and the eligibility helper

**Stream `deployment`. No migration.** Backend: `agent_core/integrations/pipeline_query*.py`
(additive fields), `agent_core/cli/pipeline.py` (trigger in the findings), `agent_core/cli/infra.py`
(hosted-usable bindings), `agent_monitoring/api/_app.py` / `_helpers.py` (the run route + enqueue
site), the hosted job's worker path. Frontend: the Product tab's **Read the cloud** button and the
§07 summary.

## ⚠️ Before you start

- Read [ADR 0173](../../../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)
  in full (it supersedes ADR 0172 §1–§3), plus the spec's §Verified Decisions and §Review Notes.
  **Closed, not choices:** reuse `infra-audit`, no ontology change, no migration (VD1, VD5); the
  binding comes from the stored grant, never CLI args (VD4); the `sre_ops` ratification is the only
  confirm (VD3); the trigger proposal is an LLM-free mapping (VD2).
- Read the current paths first: `_cmd_infra_audit_inventory` and `_report_infra_audit_baseline`
  (`agent_core/cli/infra.py`), `cmd_pipeline_audit` (`agent_core/cli/pipeline.py`),
  `run_live_inventory` (`agent_core/infra_audit.py`), `enqueue_audit_job`
  (`agent_monitoring/api/_helpers.py:2890`) and how its job invokes the CLI helper,
  `org_cloud_grants` / `CLOUD_GRANT_FEATURE_SCOPES` (`_helpers.py:1725`), and the baseline post
  path `POST /api/baseline/sections` (what it accepts today, ADR 0092 product scoping).
- `uv sync --extra dev --extra monitoring && uv run pytest` — record the count before the first edit
  (expected 691 passed, 12 skipped); do not add tests (K7). Do not commit (K8).
- Do not touch the ontology files — dropping v4 is a closed decision.

## Steps

1. **Trigger proposal in the pipeline findings.** Extend `cmd_pipeline_audit`'s findings with a
   per-pipeline `trigger` (`merge_to_main | tag | manual | schedule`) mapped LLM-free from what the
   read's source shows (GitHub: the workflow's `on:` from the mirrored/checked-out definition;
   AWS: the pipeline definition's trigger settings; Azure: the YAML trigger — where a system cannot
   show it, propose nothing and leave it for sign-off). It must not change the narrative path or the
   report kind.
2. **Additive `PipelineRun.branch`.** An optional field on the frozen dataclass (the R16 `region`
   precedent) filled by each adapter: GitHub `head_branch`, Azure `sourceBranch` without
   `refs/heads/`, AWS `None`. No existing field's meaning changes; tasks/02's fallback consumes it.
3. **Hosted run route + job.** `POST …/read-cloud` (org/product-scoped, admin or `sre_ops` gated —
   the §07 accountable-persona check): enqueues one hosted job shaped like `enqueue_audit_job`,
   never in `ALLOWED_HTTP_JOB_ACTIONS`. The worker resolves the cloud binding from the org's stored
   grant (`org_cloud_grants`) and the repo binding from the stored repo connection — never CLI args
   — through the `cloud_credentials` seam (ADR 0079), then runs both reads (infra inventory +
   extended pipeline read) and posts **one product-scoped §07** through the existing post path:
   `input_digest` hashed over the **combined findings**, `produced_by="track-c:infrastructure"`,
   `repo_connection_id` as provenance only. No narrative → no post, with a warning (the existing
   behaviour). Nothing automatic; no timer, no webhook.
4. **Product-tab button and summary.** The **Read the cloud** button (admin or `sre_ops`; members
   see state in words, ADR 0166 §2 pattern) starts the hosted run and links to the resulting run in
   Activity. The §07 summary (or its "not yet read" state) renders read-only on the Product tab.
5. **Eligibility helper (server-side).** One shared function deciding whether a run row gets the
   Check deployment button: succeeded Feature Build run + opened a PR (native `runs.pr_number` or
   the hosted `feature_build_pr` approval's `pr_url`) + §07's confirmed findings list ≥ 1
   `merge_to_main`/`tag` pipeline. Both the enqueue check (tasks/02) and the Activity page will call
   it — no SPA-side re-derivation.

## Evaluation Criteria

Verify with real signals, not self-report:

- `uv run pytest` passes with no new tests added; before/after counts recorded in the log.
- The trigger mapping is exercised with stubbed read results: a workflow triggered on `push` to
  main proposes `merge_to_main`; a `workflow_dispatch`-only one proposes `manual`; one with no
  evidence proposes nothing. No LLM call occurs in the proposal path (code inspection + the stub
  asserts no LLM client is constructed).
- `PipelineRun`'s new field is additive: constructing one without `branch` still works; the three
  adapters fill it as VD6 specifies (unit-level check with stubbed responses).
- The hosted run route, called by a member without the `sre_ops` slot and not admin, is refused
  (403); called by the admin, it creates exactly one job, `ALLOWED_HTTP_JOB_ACTIONS` is unchanged
  (import check), and the worker binds from the stored grant (a stubbed read asserting the binding
  came from `org_cloud_grants`, with no CLI args involved).
- On a seeded product: the §07 post lands product-scoped with `input_digest` equal to the hash of
  the combined findings (recompute and compare); re-running with unchanged findings posts a §07
  whose version is **unchanged**; changing a finding bumps it and stales the `sre_ops` signature.
- The eligibility helper returns true only for a succeeded build-with-PR row of a product whose
  confirmed findings include a merge/tag-triggered pipeline — and false for: failed runs, runs
  without a PR, products with only manual/schedule pipelines. Both call sites (route, Activity
  page) use it; no duplicated logic in the SPA.
