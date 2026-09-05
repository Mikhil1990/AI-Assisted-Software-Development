---
name: devops
description: "Use when the user wants an org's CI/CD pipelines (GitHub Actions, Azure Pipelines, AWS CodePipeline) read and narrated, a failed pipeline run re-run, or a new pipeline authored for a repo. Read + propose only: it reads pipeline state, and for a re-run or a new pipeline it emits a reviewable ChangeProposal + a draft PR for a human to apply — it never triggers a pipeline or deploys one. The re-run/author gate is the org's SRE/Ops approver."
disable-model-invocation: false
---

# DevOps Agent (pipeline read + re-run proposal + pipeline authoring)

One of Track C's two solution-proposers ([ADR 0061](../../../docs/decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §1,
specs phase-b/23 unit R8 + phase-b/24 unit R9). It **reads** an org's CI pipelines and
recent runs and **proposes** a re-run or a new pipeline file. It never triggers a run,
never deploys, issues no mutating call ([ADR 0057](../../../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).

**Repo profile:** if `.sdlc-agent*/AGENTS.md` exists at the repo root, read it first — it is the authoritative execution contract for this repository (build/test commands, local conventions) and, where it conflicts with anything else in this tree, this file wins.

## Prerequisites

- `agent-cli` installed from the pinned release ref (see [the plugin README § Prerequisites](../../README.md#prerequisites)).
- A **read** credential the customer has granted, resolved through the same paths the rest
  of the platform uses — never a broader credential:
  - GitHub Actions: the GitHub App installation token already used for PR comments
    (`GITHUB_APP_ID` / `GITHUB_APP_PRIVATE_KEY` / `GITHUB_APP_INSTALLATION_ID`), or
    `GITHUB_TOKEN` with `actions:read`.
  - Azure Pipelines: the tenant's ADO PAT with **Build (read)** scope (`ADO_PAT`,
    `ADO_ORG_URL`, `ADO_PROJECT`).
  - AWS CodePipeline: R6's `AGENT_AWS_*` read credential (`ReadOnlyAccess` covers it);
    `uv sync --extra aws-mgmt`.

## Step 1 — read the pipelines

```bash
uv run agent-cli pipeline-audit --system github --repo-path /path/to/repo
uv run agent-cli pipeline-audit --system github --question "which deploy pipelines failed this week" --repo-path /path/to/repo
```

`--dry-run` prints the narration without writing a run or an Activity report. Without
`--dry-run` the digest persists via `create_audit_report(kind="pipeline")` and shows in
**Activity** (a run type, not an approval).

## Step 2 — propose a re-run (never trigger one)

```bash
uv run agent-cli pipeline-rerun-proposal --system github --run <run id> --repo-path /path/to/repo
```

This prints a `ChangeProposal` whose **Commands** section is the literal re-run invocation
(`gh run rerun <id>`) for **you** to run in your terminal, plus a read-only
`expected_check` the platform runs afterward to confirm your re-run started. Without
`--dry-run` it opens one `cloud_change` approval assigned to the org's **SRE/Ops** approver
([ADR 0063](../../../docs/decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)).
There is no `--trigger` / `--now` flag — the platform never calls the re-run API.

## Step 3 — author a new pipeline (spec phase-b/24 unit R9)

```bash
uv run agent-cli pipeline-author --system github --repo-path /path/to/repo --open-pr
```

Inspects the repo's real build (its test command, language, Dockerfile) and drafts a
pipeline file grounded in it — never a template. `--open-pr` opens a **draft** PR of the
file; a human reviews and a human deploys. No `--deploy` flag exists.

## Step 4 — report the run

```bash
uv run agent-cli report-run \
  --action pipeline-audit --repo <repo dir name> --repo-path /path/to/repo \
  --status succeeded --started-at <ISO time you started Step 1> \
  --report-file <the digest you saved>
```

Best-effort by construction — `report-run` always exits `0`; it spools and retries if the
backend is unreachable.
