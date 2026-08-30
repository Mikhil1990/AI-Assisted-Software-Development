# Block: SRE Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/sre.py`, `agent_core/sre_digest.py`.*

## Purpose

Assemble a **reliability-posture digest** for an org — what is at risk, what changed, what
to check before a release — from signals units R6, R8 and the architecture-compliance audit
already produce. Track C's one **problem-finder** ([ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §1,
spec phase-b/25 unit R10). Links §11 Risks of the Deployment View.

## Trigger

`agent-cli sre-digest [--cloud {azure,gcp,aws}] [--system {github,azure,aws}] [--repo-path .]`
and the `sre` Claude Code skill. No webhook path, no scheduler.

## Inputs — `agent_core/sre_digest.collect_signals(repo_root, tenant_env, ci_system, pipeline_ctx)`

A deterministic, no-LLM pass producing a `SignalBundle` of five `SubSignal`s, each tagged
`present` / `absent` (VD3 — a missing source is recorded, never an error):

| Sub-signal | Source | Read |
|---|---|---|
| `cloud_inventory` | unit R6 `infra_audit.run_live_inventory` | one `list` per cloud adapter |
| `cloud_drift` | unit R6 `run_live_drift_check` (Azure + Bicep only) | `list` + local template parse |
| `pipeline_runs` | unit R8 `pipeline_query.list_pipelines` / `recent_runs` | `GET` / `list_*` |
| `architecture_audit` | `phase-4/01` — latest `audit_reports` row `kind="compliance"` | one store read (**consumed, not re-run**) |
| `incidents` | `<repo>/incidents/*.md` via `incident_learning._parse_postmortem` | local file read |

The bundle lands on `ContextBus.sre_signal_bundle` (dict).

## Output — `ContextBus.audit_narrative`

A Markdown digest with fixed headings `## Reliability Posture`, `## Risks` (each risk names
its signal source and a `low|medium|high` severity), `## Check Before Release`. Persisted via
`create_audit_report(kind="reliability")` — an Activity run type.

## Boundary

Read-only everywhere. The SRE agent **proposes nothing** (VD1): no `commands[]`, no
`ChangeProposal`, no infrastructure-template patch, no approval gate. `_HITL_ROWS["sre"] = []`.
Where a fix is warranted it names which agent (Infrastructure / DevOps) could propose one.
Grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`.

## Seam — unit D4 (§11 Deployment-View sign-off)

The digest's `## Risks` section is the release-readiness content **D4**'s SRE/Ops sign-off
ratifies as §11 Risks. To consume it, D4 must: read the latest `audit_reports` row with
`kind="reliability"` for the repo/org; attach it to the §11 `Section` version; and have the
sign-off record `ratified_against_version` (the D1 `Section` mechanism, [ADR 0047](../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) /
[ADR 0035](../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)).
**R10 builds none of that** — it writes this seam and ships a standalone-useful Activity
digest. D4 is unbuilt.
