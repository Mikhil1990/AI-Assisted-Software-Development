# 0056. Onboarding is Job A only; the `deploy` demo scaffolding is retired

**Status:** Accepted
**Date:** 2026-08-30
**Builds on:** [0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
(local execution is *provisioned to an organization*), [0052](0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)
(the runtime installs from a private marketplace + pinned Git ref, with no checkout),
[0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (the hosted app never
executes; a run works from an ephemeral read-only clone), [0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
(the PR webhook enqueues; Model B is analysis-and-report, no mutation of the customer repo).
**Unblocks:** unit **R4** — spec [phase-b/18](../constitution/specs/phase-b/18-onboarding-is-job-a-only/spec-plan.md).
Its clean-container skill run also closes unit **R2**'s outstanding done-condition
([phase-b/16](../constitution/specs/phase-b/16-publish-runtime-distribution/spec-plan.md)).

## Context

Unit R2's `tasks/03` clean-machine verification (2026-08-30, `v0.6.0`) found that
`agent-cli deploy` **cannot run from a no-checkout `pip install`**: `cmd_deploy` →
`DeploymentAgent` → `scripts/bootstrap_repo.py`, and `scripts/` is not in the wheel
(`[tool.setuptools.packages.find]` packages `agent_core*` / `agent_monitoring*` /
`agent_human*` only). Separately, `deploy` still runs the **Phase 0 guinea-pig pipeline**:
fork `dotnet/eShop` into the operator's own GitHub account, use an LLM to pick and apply a
synthetic breaking change on a `test/breaking-change` branch, write a
`.github/workflows/change-impact.yml`, and commit all of it to the fork. That apparatus
exists solely to have something to demo the agents against. It is not what a connected
organization wants run against its own code.

An earlier pass at this decision conflated "retire the demo tool" with "retire an execution
mode" — reading the removal of `agent-cli deploy` as putting Model A or Model B in
question. That was wrong, and this ADR states the surviving shapes explicitly so the
mistake cannot recur.

### The execution shapes — what R4 does and does not touch

| Shape | What it is | Trigger | Touched by R4 |
|---|---|---|---|
| **Model A — on-demand PR review** | `agent-cli review --pr-url <link>` (or a connected repo). Clone-if-needed, read the PR diff, run Product Understanding → Change Impact → PR Review Agent, produce an advisory merge recommendation. Nothing installed in the customer repo. | A person runs the command | **No behaviour change** — only stale docs pointing at `deploy` are repointed |
| **Model A — composite GitHub Action** | `github_action/` composite action + a thin `.github/workflows/change-impact.yml` in the customer repo. On every PR it runs the analysis and **posts the review as a PR comment**. A default-on toggle the org can switch off. | GitHub `pull_request` event | **Kept.** How its workflow file reaches a connected org's repo is a **named follow-on** (own unit), not R4 |
| **Model B — pre-deploy gate** | Webhook → `cloud_deployment/agent_serverless/adapters/*` `GitHubWebhookHandler` → `enqueue_job` → orchestrator; can gate on a HITL approval before a PR is allowed to deploy. Code-complete, not live-deployed. | GitHub webhook on a PR | **No.** Zero dependency on `DeploymentAgent` / `cmd_deploy` (verified) |
| **First-run onboarding** | `agent-cli onboard-repo` / `POST /api/orgs/{id}/repos/{repo_id}/onboard`. Plain clone, isolated `codebase-memory-mcp` index, `product-rules.md` bootstrap. No fork, no mutation, no durable copy ([phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) D1/D2). | The CLI or the onboard endpoint | **This is the surviving onboarding path** — everything that pointed at `deploy` for onboarding is repointed here |
| **Plugin runtime** | Local Claude Code skills → `agent-cli` native helpers → `report-run` (unit R2 / `v0.6.0`, shipped). | A developer in their editor | **No** |

"Onboarding is Job A only" means the first-run connect-a-repo flow does **clone + index +
`product-rules.md` and nothing else**. Job B — fork, synthetic breaking change, CI file
injection — is demo-only and is removed from every customer-reachable surface.

## Decision

**A connected organization onboards a repository with Job A only — `agent-cli onboard-repo`
(clone, isolated index, `product-rules.md`) — and the `agent-cli deploy` demo scaffolding
is retired.** Concretely:

1. **`agent-cli deploy` is deleted.** The `deploy` subparser, `cmd_deploy`
   (`agent_core/cli.py`), the `DeploymentAgent` class (`agent_core/agents/deployment.py`),
   and its import are removed. The rejected alternative — keeping it as a checkout-only tool
   that fails loudly on a wheel install — is a dead surface carrying the fork /
   breaking-change / CI-injection pipeline into every install's `--help`; not worth it.
   (User steer, 2026-08-30, reaffirmed.)

2. **`scripts/bootstrap_repo.py` is kept, unchanged, as an internal dev-sandbox script.**
   It is not packaged into the wheel, is never presented as an onboarding path, and is
   invoked directly (`python scripts/bootstrap_repo.py <repo-url>`) by a developer who
   wants a throwaway guinea-pig repo. Its `setup_ci_workflow` /
   `select_and_apply_breaking_change` halves stay as-is — churn there buys nothing once it
   is sandbox-only. `docs/roadmap/phase-0-dev-sandbox.md` is where it is documented.

3. **The eval harness needs no replacement.** `agent_core/eval_harness.py` replays
   self-contained fixtures (`tests/fixtures/eval_cases/<case>/`); `test/breaking-change` is
   created **only** by `bootstrap_repo.py` and stays there for the sandbox. phase-0/04 §4
   already records that fixtures superseded the victim branch's test role. There is no
   guinea-pig dependency in any shipped path to sever.

4. **CI-workflow *injection* is not a customer onboarding step.** `onboard-repo` never
   writes to the customer repo. The composite Action (shape 2 above) still needs its
   workflow file in the repo to post PR-comment reviews, but **provisioning that file is a
   separate unit** — via the GitHub App, or a documented paste — on the pinned release ref
   and the hosted PAT (the current `setup_ci_workflow` template wires `FIREWORKS_API_KEY`
   and `{user}/{repo}/github_action@main`, both stale). R4 does not build it and does not
   block on it.

5. **`onboard-repo` is made runnable from the installed wheel.** `RepoOnboarder` today
   shells out to `scripts/codebase_memory_to_codebase_map.py`, which has the same
   not-in-the-wheel problem as `deploy`. That projector script is relocated into
   `agent_core/` as an importable module and called in-process; a thin `scripts/` shim is
   kept for human/CI use. This is a module-boundary change (a seam) and is the packaging
   fix R4 owns. Packaging `scripts/` wholesale instead is rejected — it re-ships
   `bootstrap_repo.py` source, the cheap branch R2 Review Notes 1–2 name.

## Consequences

- **Unit R4 is buildable (Mode A → Mode B).** Spec
  [phase-b/18](../constitution/specs/phase-b/18-onboarding-is-job-a-only/spec-plan.md),
  three task files: (01) delete `deploy` / `cmd_deploy` / `DeploymentAgent`, relocate the
  map projector into `agent_core/`, fix the `cli.py` hints + epilog, relabel
  `bootstrap_repo.py`; (02) rewrite every stale `agent-cli deploy` reference across the
  SKILL.md / README / map / roadmap / vision docs to `agent-cli onboard-repo` (or
  `POST …/onboard`); (03) the clean-container end-to-end run — marketplace install →
  `pip install …@<tag>` → `onboard-repo` on a throwaway public repo → one `change-impact`
  run → the run in `GET /api/runs` — which **closes unit R2's done-condition**.
- **`map/` updates:** `05-surface-map.md` (drop the `deploy` row + deviations D1/D2 tied to
  `bootstrap_repo.py` in the seam; note the relocated projector module),
  `01-feature-map.md` (F7 — retire or fold into F-onboarding), `02-module-graph.md`
  (`bootstrap_repo.py` row → dev-sandbox; new `agent_core` projector module edge),
  `03-runtime-flows.md` if the onboarding flow is tracked there.
- **No database migration.** No `agent_monitoring` change. `agent_core` gains one relocated
  module and loses `agent_core/agents/deployment.py`.
- **A locked-pair release** follows the Mode B work (ADR 0052 §3) — `plugin.json`,
  `pyproject.toml`, `agent_core.__version__` bumped together, one tag; the marketplace repo
  and the SKILL prerequisite refs repointed. Expected `agent_core` version-string-only bump
  beyond the code changes above.
- **Named follow-on (not scheduled):** connected-org CI-workflow provisioning for the
  composite Action — get `.github/workflows/change-impact.yml` (corrected to the pinned ref
  + hosted PAT) into a connected org's repo via the GitHub App or a documented paste. In
  the unit catalog so it is not rediscovered as a surprise.
- **Does not decide:** anything about Model B's HITL gate ([ADR 0026](0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
  leaves that open), the multi-tenant registry (unit P7), or open-sourcing (ADR 0033
  threshold unmet — unchanged).

## Rejected alternatives

- **Keep `agent-cli deploy` as a checkout-only tool that fails loudly on a wheel install.**
  Rejected — it keeps a fork / synthetic-breaking-change / CI-injection surface in every
  install's command list for no user-facing purpose; the dev sandbox is served by
  `python scripts/bootstrap_repo.py` directly.
- **Package `scripts/` into the wheel** to make `onboard-repo` (and the old `deploy`) run
  no-checkout. Rejected — re-ships `bootstrap_repo.py` and the other operator scripts as
  distributed source, the cheap branch R2 Review Notes 1–2 explicitly rule out. Only the
  one projector module is relocated.
- **Build CI-workflow provisioning into R4** so the composite Action is wired end-to-end.
  Rejected *for this unit* — it expands R4 past "retire the demo scaffolding, fix
  onboarding", touches the customer repo, and is not on the path that closes R2. Recorded
  as a follow-on.
- **Retire the composite Action along with Job B.** Rejected — it is a real Model A
  delivery shape (default-on, org-toggleable, posts the review as a PR comment); only the
  *bundling of its file-write inside the guinea-pig pipeline* is the problem.

## Amendment (2026-09-08) — the clone mechanics are superseded by ADR 0070

[ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
(unit X3, spec phase-b/29, built 2026-09-01) replaced the bare `git clone --depth 1` this ADR's
first-run row describes: one provider-agnostic git path, per-provider credential adapters
GIT_ASKPASS-injected and never persisted, URL allowlist + sandbox for hosted clones, and the customer's
own runtime as the default path. Job-A-only onboarding — the demo scaffolding's retirement — stands.
