# Spec Plan — Onboarding is Job A Only; Retire the `deploy` Demo Scaffolding

**Unit:** [R4](../../../../roadmap/unit-catalog.md#r4--onboarding-is-job-a-only-retire-the-deploy-demo-scaffolding) · **Track R — Runtime & reach** · **Stream:** `deployment`
**Status:** `built` · 2026-08-30 · unit R4 · tests 152 · Mode B complete (`tasks/01`–`03`), decisions [ADR 0056](../../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md). `agent-cli deploy` / `cmd_deploy` / `DeploymentAgent` deleted; the codebase-map projector relocated to `agent_core/context/codebase_map_project.py` (in-process `generate_map_file`, `scripts/` shim retained); `bootstrap_repo.py` relabelled dev-sandbox-only; ~15 stale `deploy` references repointed to `agent-cli onboard-repo`. `tasks/03` verified the whole runtime **green on a clean no-checkout `python:3.12-slim-trixie` container** against the published locked pair **`v0.6.1`** (commit `2fc98fe`, tag pushed, marketplace `source.ref`/`sha` repointed): marketplace add/install (→ `0.6.1`), `pip install @v0.6.1` (no `deploy`), `agent-cli doctor` all-OK, **`agent-cli onboard-repo` no-checkout → exit 0 + map summary JSON** (`files 6, edges 3, entities 23`) — the criterion unit R2 could not meet — and one `change-impact` run reaching `GET /api/runs` with `initiated_by`. This also flipped **[phase-b/16](../16-publish-runtime-distribution/spec-plan.md) (unit R2)** to `built`. No migration; `agent_core` gained one relocated module and lost `agent_core/agents/deployment.py`.

---

## Start here

**What this spec does.** Removes the Phase-0 eShop **demo scaffolding** from every
customer-reachable surface, and makes first-run onboarding runnable from the published
runtime:

1. deletes `agent-cli deploy` + `cmd_deploy` + `DeploymentAgent`, relabels
   `scripts/bootstrap_repo.py` as a dev-sandbox-only script, and relocates the
   codebase-map projector out of `scripts/` into `agent_core/` so `agent-cli onboard-repo`
   runs from a no-checkout install (`tasks/01`);
2. rewrites every stale `agent-cli deploy --repo-url …` reference across SKILL.md, READMEs,
   the `map/`, the roadmap and the vision docs to `agent-cli onboard-repo` (or
   `POST /api/orgs/{id}/repos/{repo_id}/onboard`) (`tasks/02`);
3. verifies the whole runtime end to end on a clean container — marketplace install →
   `pip install …@<tag>` → `onboard-repo` on a throwaway public repo → one `change-impact`
   run → the run in `GET /api/runs` — and cuts the locked-pair release (`tasks/03`).

**Why it exists.** [ADR 0056](../../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md).
Unit R2's `tasks/03` found `agent-cli deploy` cannot run from a no-checkout install (shells
to `scripts/bootstrap_repo.py`, not in the wheel) and still runs the guinea-pig pipeline
(fork `dotnet/eShop`, synthetic breaking change, CI-file injection). That pipeline is
demo-only. The connected-org onboarding surface is already `agent-cli onboard-repo` /
`POST …/onboard` — Job A: plain clone, isolated `codebase-memory-mcp` index,
`product-rules.md`, no fork, no mutation ([phase-d/06](../../phase-d/06-onboarding-and-first-run/spec-plan.md) D1/D2).

**The decisions are all closed** (§ Verified Decisions + ADR 0056). Do not re-open them.
In particular: **`agent-cli deploy` is deleted, not kept as a checkout-only tool**; the
demo scaffolding is **not** re-exposed by packaging `scripts/` into the wheel (only the one
projector module is relocated); the **composite GitHub Action is kept** and its
workflow-file provisioning is a **named follow-on**, out of scope here.

| Task | Session ends with | Stream |
|---|---|---|
| [01 — delete `deploy`, relocate the projector, relabel the sandbox](tasks/01-delete-deploy-relocate-projector.md) | `agent-cli deploy` gone (`agent-cli --help` has no `deploy`); `DeploymentAgent` + `agent_core/agents/deployment.py` deleted; the codebase-map projector importable from `agent_core/` and called in-process by `RepoOnboarder`; `agent-cli onboard-repo` runs on a fresh venv with no checkout; `cli.py` hints/epilog fixed; `bootstrap_repo.py` relabelled dev-sandbox-only. `uv run pytest` at or above baseline. | `deployment` |
| [02 — repoint every stale `deploy` reference](tasks/02-repoint-deploy-references.md) | No `agent-cli deploy` reference remains in the 6 SKILL.md, `claude_plugin/README.md`, `github_action/README.md`, root `README.md`, `vscode_extension/README.md`, `cloud_deployment/README.md`, the `map/` (F7 / `05-surface-map.md` / `02-module-graph.md`), `docs/roadmap/phase-0-*`, `docs/vision/objective.md`, `docs/constitution/product/*` — each names `agent-cli onboard-repo` or the onboard endpoint. `map/` rows reconciled. `uv run pytest` unchanged (docs + no-logic). | `deployment` |
| [03 — clean-container end-to-end + locked-pair release](tasks/03-clean-container-verification-and-release.md) | On a clean container with only the documented prerequisites, no checkout: marketplace add → plugin install → `pip install "agent-platform @ git+…@<tag>"` → `agent-cli onboard-repo --repo-url <throwaway public repo>` → one `change-impact` run produces its impact report → the run reaches `GET /api/runs` with `initiated_by` (or spools per [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)). Locked-pair release tag cut; marketplace + SKILL refs repointed; **unit R2 + R4 Status lines flipped**; `unit-catalog.md` R4 entry + R2 "Done" reconciled. | `deployment` |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before
the first edit. Runbook / R2 close-out recorded **152 passed** (2026-08-30). `tasks/01`
deletes `DeploymentAgent`; if a test references it directly, that test moves or is deleted
with it (K7 — surface the count change, do not absorb it silently). `tasks/02` and
`tasks/03` expect no Python-logic change.

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **Deleting `deploy` is not deleting an execution mode.** ADR 0056's four-shapes table is
   binding: Model A on-demand (`review --pr-url`), the Model A composite Action, Model B
   (webhook gate), and `onboard-repo` all survive. A task that removes, disables, or
   "simplifies away" `agent-cli review`, the `github_action/` composite, or the
   `cloud_deployment/agent_serverless` adapters has misread the unit.
2. **The projector is *relocated*, not *copied*.** `scripts/codebase_memory_to_codebase_map.py`
   moves into `agent_core/` (e.g. `agent_core/context/codebase_map_project.py`). A thin
   `scripts/` shim that imports the new module is fine; a second copy of the logic is not.
   `RepoOnboarder` calls it **in-process** — the win is that no `scripts/` path is needed
   at runtime. Do not `pip`-package `scripts/`.
3. **`bootstrap_repo.py` is not refactored.** It stays byte-for-byte as it is (ADR 0056 §2),
   except that if the projector relocation changes its import of that one script, update
   that call site only. Its fork / breaking-change / `setup_ci_workflow` halves are
   deliberately left intact for the dev sandbox.
4. **`onboard-repo` already exists and works** (`cmd_onboard_repo`, `RepoOnboarder`,
   phase-d/06). This spec does not rebuild it. `tasks/01` only removes its dependency on a
   `scripts/` path; `tasks/03` only *exercises* it in the container.
5. **No new CLI surface.** No `onboard-repo --with-ci`, no `agent-cli provision-workflow`.
   CI-workflow provisioning for the composite Action is a follow-on unit (ADR 0056 §4).
6. **No `agent_monitoring` change, no migration.** If deleting `deploy` appears to need an
   API or DB change, stop — it does not. The onboard endpoint is untouched.
7. **The locked pair moves together** (ADR 0052 §3). `tasks/03` bumps `plugin.json`,
   `pyproject.toml`, and `agent_core.__version__` in one commit, one tag; repoints the
   marketplace `source.ref`/`source.sha` and the SKILL `git+…@` refs. Do not bump one.
8. **R2 closes here.** `tasks/03`'s container run is the exact run R2's done-condition
   ("installs *and runs* from published source on a machine with no local checkout") was
   waiting on. `tasks/03` flips **both** spec Status lines and reconciles `unit-catalog.md`.

---

## Problem

`agent_core/cli.py` exposes `deploy` → `cmd_deploy` → `DeploymentAgent`
(`agent_core/agents/deployment.py`) → `scripts/bootstrap_repo.py`. That pipeline:

- **forks** the target repo into the operator's own GitHub account (`gh repo fork`);
- uses an LLM to **pick and apply a synthetic breaking change** on a `test/breaking-change`
  branch;
- **writes** `.github/workflows/change-impact.yml` into the clone;
- **commits** all of it to the fork.

It was built to have something to demo the six agents against (Phase 0 specs 01/04/05/06).
It cannot run from a `pip install` with no checkout (`scripts/` is not in the wheel), and it
is not what a connected org wants run against its code. Meanwhile `agent-cli onboard-repo`
— the real connected-org path — has an adjacent packaging gap: `RepoOnboarder._generate_map`
also shells to a `scripts/` path.

Roughly 15 doc / help-text references still tell a user to run `agent-cli deploy --repo-url`
to onboard.

---

## Planned Scope

| # | Requirement | Status | Note |
|---|---|---|---|
| 1 | `deploy` subparser + `cmd_deploy` + `agent_core/agents/deployment.py` (`DeploymentAgent`) + its import deleted; `agent-cli --help` shows no `deploy` | ❌ Not built | Task 01 |
| 2 | Codebase-map projector relocated `scripts/…` → `agent_core/…` as an importable module; `RepoOnboarder` calls it in-process; thin `scripts/` shim retained | ❌ Not built | Task 01 — the seam ADR 0056 §5 names |
| 3 | `agent-cli onboard-repo --repo-url <url>` runs to completion in a fresh venv with **no repo checkout** | ❌ Not built | Task 01 (local proof) → Task 03 (container proof) |
| 4 | `cli.py` epilog + the two `agent-cli deploy` error hints (`cmd_review` fallback, `cmd_doctor`) repointed to `onboard-repo` | ❌ Not built | Task 01 |
| 5 | `scripts/bootstrap_repo.py` header + `docs/roadmap/phase-0-dev-sandbox.md` relabel it "internal dev sandbox only — not an onboarding path, not packaged" | ❌ Not built | Task 01 — no behaviour change |
| 6 | Every stale `agent-cli deploy` onboarding reference (SKILL.md ×3+, READMEs ×5, `map/` ×3, roadmap ×2, vision ×1, product docs ×2) rewritten to `onboard-repo` / the onboard endpoint | ❌ Not built | Task 02 |
| 7 | `map/` reconciled: F7 in `01-feature-map.md`, the `deploy` row + deviations D1/D2 in `05-surface-map.md`, the `bootstrap_repo.py` row in `02-module-graph.md` | ❌ Not built | Task 02 |
| 8 | Clean-container end-to-end: marketplace add → plugin install → package install (pinned ref) → `onboard-repo` on a throwaway public repo → one `change-impact` run → run in `GET /api/runs` | ❌ Not built | Task 03 — closes unit R2 |
| 9 | Locked-pair release tag; marketplace `source` + SKILL refs repointed; R2 + R4 Status lines flipped; `unit-catalog.md` R4 + R2 reconciled; `plugin-packaging.md` / `deployment.md` / impl-log entries | ❌ Not built | Task 03 |
| 10 | A CI-workflow provisioning command / `onboard-repo --with-ci` flag / GitHub-App workflow commit | ❌ Out of scope | ADR 0056 §4 — named follow-on unit |
| 11 | Refactoring `bootstrap_repo.py`; removing its fork / breaking-change / CI halves | ❌ Out of scope | ADR 0056 §2 — kept as-is for the sandbox |
| 12 | Any replacement for the eShop guinea-pig / eval "victim branch" | ❌ Out of scope | ADR 0056 §3 — eval is fixture-only; nothing to replace |
| 13 | Retiring the `github_action/` composite Action or any Model A/B execution path | ❌ Out of scope | ADR 0056 four-shapes table |

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `agent-cli onboard-repo` | `agent_core/cli.py::cmd_onboard_repo`, `agent_core/agents/onboarding.py::RepoOnboarder` | The surviving onboarding path — dependency on a `scripts/` path removed, nothing else |
| Codebase-map projector | `scripts/codebase_memory_to_codebase_map.py` | Relocated into `agent_core/`; the one module both `RepoOnboarder` and `bootstrap_repo.py` call |
| `agent-cli doctor` | `agent_core/cli.py::cmd_doctor` (unit R2) | Its `agent-cli deploy` hint string repointed to `onboard-repo` |
| `agent-cli review` | `agent_core/cli.py::cmd_review` | Unchanged behaviour; its "run `agent-cli deploy` first" fallback string repointed |
| Clean-container harness | `scratchpad/Dockerfile.r2` (unit R2 `tasks/03`) | Reused for the `tasks/03` run — add `onboard-repo` + a `change-impact` run to the existing script |
| Marketplace repo | `github.com/Mikhil1990/sdlc-agent-loop-marketplace` (private) | `source.ref` / `source.sha` repointed to the new locked-pair tag |
| Locked-pair release process | ADR 0052 §3, R2 `tasks/03` | Same shape — one tag over `plugin.json` + `pyproject.toml` + `__version__` |

---

## Infra / Operational Requirements

- **A clean verification container** with only the documented prerequisites (Python + `uv`,
  `codebase-memory-mcp`, Claude Code, `AGENT_PLATFORM_*`), no checkout — the R2
  `Dockerfile.r2` image.
- **A throwaway public repo** for the `onboard-repo` target in the container (small, has a
  scannable `src/`-style root). Named in `tasks/03` Before-you-start.
- **A reachable backend** for the run to land in `GET /api/runs` — a host-side
  `agent-cli serve` + a minted PAT, as in R2 `tasks/03`. The spool path (ADR 0044) is the
  accepted fallback if the backend is unreachable.
- **No new hosted infrastructure.** No migration. No `agent_monitoring` change.

---

## Risks

| Risk | Mitigation |
|---|---|
| A coding model reads "delete `deploy`" as "delete Model A / the composite Action / Model B" | Review Note 1 + ADR 0056's four-shapes table; `tasks/01` scope is explicitly the three named symbols |
| The projector relocation is done as a copy, leaving two implementations to drift | Review Note 2; `tasks/01` eval criterion greps for a single definition and a shim-only `scripts/` file |
| Packaging `scripts/` "to be safe" re-ships `bootstrap_repo.py` | Review Note 2 + ADR 0056 rejected-alternatives; `pyproject.toml` `packages.find` stays `agent_core*`/`agent_monitoring*`/`agent_human*` |
| A test imports `DeploymentAgent` and breaks on deletion | `tasks/01` Before-you-start greps for it first; the count change is surfaced in the log, not absorbed |
| `onboard-repo` in the container fails for a *different* reason than `deploy` did (Claude Code auth, `codebase-memory-mcp` provisioning) | `tasks/03` inherits R2's solved container setup; a new failure is diagnosed and fixed, not worked around by falling back to a checkout |
| The locked-pair bump collides with another in-flight release | `tasks/03` confirms the current tag + `pyproject` version first; one tag, both files |

---

## Implementation Plan

| # | Step | Task file |
|---|---|---|
| 1 | Grep for `DeploymentAgent` / `cmd_deploy` / `bootstrap_repo` importers; record what deleting them touches | 01 |
| 2 | Relocate `scripts/codebase_memory_to_codebase_map.py` → `agent_core/` importable module; leave a thin `scripts/` shim; repoint `RepoOnboarder._generate_map` to call it in-process; repoint `bootstrap_repo.py`'s call site | 01 |
| 3 | Delete the `deploy` subparser, `cmd_deploy`, `from agent_core.agents.deployment import DeploymentAgent`, and `agent_core/agents/deployment.py` | 01 |
| 4 | Fix `cli.py`: epilog `deploy` line, `cmd_review` fallback hint (~L120), `cmd_doctor` hint (~L2463, ~L2486) → `agent-cli onboard-repo` | 01 |
| 5 | Relabel `scripts/bootstrap_repo.py` docstring/header + `docs/roadmap/phase-0-dev-sandbox.md` as dev-sandbox-only, unpackaged | 01 |
| 6 | Local proof: fresh venv, `pip install .` (built wheel), no source dir on `sys.path` — `agent-cli onboard-repo --repo-url <small public repo>` runs to a `codebase-map.json`; `uv run pytest` | 01 |
| 7 | Rewrite the SKILL.md prerequisite lines (`product-understanding` ×3, `change-impact`, `feature-planning`) → `onboard-repo` | 02 |
| 8 | Rewrite `claude_plugin/README.md`, `github_action/README.md`, root `README.md`, `vscode_extension/README.md`, `cloud_deployment/README.md` | 02 |
| 9 | Rewrite `docs/roadmap/phase-0-bootstrapping-flows.md`, `docs/vision/objective.md`, `docs/constitution/product/README.md` + `product-rules.md` P-01 + `scripts/` row, `docs/constitution/product/skills-handbook.md` | 02 |
| 10 | Reconcile `map/01-feature-map.md` F7, `map/05-surface-map.md` (`deploy` row + §7 deviations D1/D2), `map/02-module-graph.md` (`bootstrap_repo.py` row + new projector module edge) | 02 |
| 11 | `uv run pytest` — confirm unchanged; grep confirms zero `agent-cli deploy` onboarding references remain | 02 |
| 12 | Clean container (R2 `Dockerfile.r2`): marketplace add + plugin install + `pip install` pinned ref + `onboard-repo` on the throwaway repo + one `change-impact` run + confirm `GET /api/runs` | 03 |
| 13 | Locked-pair version bump + tag; marketplace `source.ref`/`source.sha` + SKILL `git+…@` refs repointed | 03 |
| 14 | Close-out: flip **both** R2 + R4 Status lines; `unit-catalog.md` R4 entry ("decisions this needs" → done) + R2 "Done" (`deploy` → `onboard-repo`); `specs/README.md` rows 16 + 18; `plugin-packaging.md`; `docs/status/deployment.md` + `docs/status/phase-b-implementation-log.md` dated entries; `map/` diffs from steps 10 | 03 |

---

## Decisions Required Before Implementation

**All decisions this spec owned are answered** (2026-08-30 decision session — see
[direction-wedge.md](../../../../status/direction-wedge.md) and
[ADR 0056](../../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)).
Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Is `agent-cli deploy` deleted, or kept as a checkout-only tool that fails loudly on a wheel install?~~ | **RESOLVED** — deleted, with `DeploymentAgent` (ADR 0056 §1, VD1) |
| 2 | ~~What replaces the eShop guinea-pig / eval "victim branch" dependency?~~ | **RESOLVED** — nothing; `eval_harness.py` is fixture-only, `test/breaking-change` is `bootstrap_repo.py`-only and stays for the sandbox (ADR 0056 §3, VD2) |
| 3 | ~~Does CI-workflow injection survive anywhere?~~ | **RESOLVED** — only inside `bootstrap_repo.py` for the dev sandbox; it is not a customer onboarding step; composite-Action workflow provisioning is a follow-on unit (ADR 0056 §4, VD3) |
| 4 | ~~Is the customer onboarding path only `onboard-repo`, and do the SKILL/README prerequisites get rewritten?~~ | **RESOLVED** — yes; `onboard-repo` / `POST …/onboard` only, ~15 references rewritten (ADR 0056, VD4) |
| 5 | ~~How is `agent-cli onboard-repo` made runnable from a no-checkout install, given `RepoOnboarder` shells to a `scripts/` path?~~ | **RESOLVED** — relocate the one projector script into `agent_core/` as an importable module, call it in-process; do not package `scripts/` (ADR 0056 §5, VD5) |
| 6 | ~~Is the `github_action/` composite Action retired with Job B?~~ | **RESOLVED** — kept; it is Model A's default-on, org-toggleable "post the review as a PR comment" path (ADR 0056 four-shapes table, VD6) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **`agent-cli deploy`, `cmd_deploy`, and `DeploymentAgent` (`agent_core/agents/deployment.py`) are deleted.** Keeping `deploy` as a checkout-only tool that fails loudly was rejected — it keeps a fork / synthetic-breaking-change / CI-injection surface in every install's `--help` for no user purpose. The dev sandbox is reached by `python scripts/bootstrap_repo.py` directly. | User | 2026-08-30 |
| VD2 | **No replacement for the eShop guinea-pig / eval "victim branch".** `agent_core/eval_harness.py` replays self-contained fixtures (`tests/fixtures/eval_cases/<case>/`); phase-0/04 §4 already records fixtures superseded the victim branch's test role; `test/breaking-change` is created only by `bootstrap_repo.py` and stays there for the sandbox. Task-note (not a decision): the eval corpus is one case (`payment-retry`) — expanding `eval_cases/` is the sanctioned way to add regression coverage. | Derived (repo evidence) | 2026-08-30 |
| VD3 | **CI-workflow injection is not a customer onboarding step.** `agent-cli onboard-repo` never writes to the customer repo. `setup_ci_workflow` survives only inside `bootstrap_repo.py` for the dev sandbox. Getting the composite Action's `.github/workflows/change-impact.yml` (corrected to the pinned ref + hosted PAT, not `FIREWORKS_API_KEY`) into a connected org's repo is a **named follow-on unit** — via the GitHub App or a documented paste — not built here. | User | 2026-08-30 |
| VD4 | **The customer onboarding path is `agent-cli onboard-repo` / `POST /api/orgs/{id}/repos/{repo_id}/onboard` only.** Every `agent-cli deploy --repo-url …` reference in SKILL.md, the READMEs, the `map/`, the roadmap, the vision and the product docs is rewritten to it (or to the onboard endpoint where a doc describes the web path). | User | 2026-08-30 |
| VD5 | **`scripts/codebase_memory_to_codebase_map.py` is relocated into `agent_core/` as an importable module and called in-process by `RepoOnboarder`.** A thin `scripts/` shim that imports the module is kept for human/CI use. `pyproject.toml` `packages.find` is unchanged — `scripts/` is **not** packaged, because that re-ships `bootstrap_repo.py` (the cheap branch R2 Review Notes 1–2 rule out). This is a module-boundary change (seam) recorded in ADR 0056 §5. | User | 2026-08-30 |
| VD6 | **The `github_action/` composite Action is kept.** It is a real Model A delivery shape: default-on, org-toggleable, posts the change-impact review as a PR comment on every PR. Only the *bundling of its workflow-file write inside the guinea-pig pipeline* was the problem. `agent-cli review --pr-url` (on-demand) and `cloud_deployment/agent_serverless` (Model B gate) are likewise untouched. | User | 2026-08-30 |
| VD7 | **`tasks/03`'s clean-container run closes unit R2.** The run — marketplace install → `pip install "agent-platform @ git+…@<tag>"` → `agent-cli onboard-repo` on a throwaway public repo → one `change-impact` run → the run in `GET /api/runs` (or spooled, ADR 0044) — is exactly what R2's done-condition ("installs *and runs* from published source on a machine with no local checkout") was waiting on. `tasks/03` flips both the R2 and R4 Status lines and reconciles `unit-catalog.md`. | Derived (R2 spec + ADR 0056) | 2026-08-30 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** ([99-execution-enforcement.md](../../../99-execution-enforcement.md)) | Net **removal**: a subcommand, an agent class, a file. One module relocated. No new datastore, queue, service, CLI surface, or framework. |
| **[ADR 0031](../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)** | Closes the last "the runtime needs this monorepo's `scripts/`" gap — after this, `onboard-repo` runs from the provisioned runtime alone. |
| **[ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)** | Same locked-pair release discipline; `scripts/` stays out of the wheel so platform source is not re-exposed. |
| **[ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)** | `onboard-repo`'s ephemeral clone / isolated index / no-durable-copy shape is the one that survives; the fork-and-mutate `deploy` shape is removed. |
| **[ADR 0026](../../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)** | Model B (webhook → enqueue) is untouched — verified zero dependency on `DeploymentAgent` / `cmd_deploy`. |
| **K1 (a seam requires an ADR)** | The projector relocation is a module-boundary change; recorded in ADR 0056 §5 and VD5 before any code. |
| **Verification** | Done-condition is command-checkable: `agent-cli --help` has no `deploy`; a fresh-venv `onboard-repo` run; a clean-container end-to-end `change-impact` run landing in `GET /api/runs`. |

---

## Success Criteria

- [ ] `uv run pytest` baseline recorded before the first edit and reported after each task
- [ ] `agent-cli --help` (from the installed wheel) lists no `deploy` subcommand; `grep -rn "cmd_deploy\|DeploymentAgent" agent_core/` returns nothing; `agent_core/agents/deployment.py` does not exist
- [ ] `scripts/codebase_memory_to_codebase_map.py` is a thin shim importing an `agent_core/` module; the projection logic has exactly one definition (under `agent_core/`)
- [ ] In a fresh virtualenv with **no repo checkout**: `agent-cli onboard-repo --repo-url <small public repo>` exits 0 and produces a `codebase-map.json`
- [ ] `grep -rn "agent-cli deploy" --include=*.md --include=*.py .` returns only historical `docs/status/` ledger lines and `docs/decisions/` — no live instruction anywhere in SKILL.md, READMEs, `map/`, `roadmap/`, `vision/`, `product/`
- [ ] `map/01-feature-map.md` F7, `map/05-surface-map.md` (`deploy` row + §7 D1/D2), `map/02-module-graph.md` (`bootstrap_repo.py`) reconciled to the new reality
- [ ] `scripts/bootstrap_repo.py` header and `docs/roadmap/phase-0-dev-sandbox.md` state it is an internal dev-sandbox script, not an onboarding path, not packaged
- [ ] On a clean container with only the documented prerequisites, no checkout: marketplace add → plugin install → `pip install` from the pinned ref → `agent-cli onboard-repo` on a throwaway public repo → one `change-impact` run produces its impact report
- [ ] That run appears in `GET /api/runs` with `initiated_by` populated — or is written to `~/.agent-platform/spool/runs.jsonl` (ADR 0044)
- [ ] The release is one git tag; `plugin.json` `version`, the `agent-platform` version, `marketplace.json` `source`, and the SKILL `git+…@` refs all point at it
- [ ] **Unit R2's** `phase-b/16` Status line flipped from `partial` to `built`; **unit R4's** `phase-b/18` Status line flipped to `built`
- [ ] `docs/roadmap/unit-catalog.md` R4 entry's "decisions this needs" list marked resolved (ADR 0056); R2 entry's "Done" condition repointed `deploy` → `onboard-repo`
- [ ] `docs/status/deployment.md` and `docs/status/phase-b-implementation-log.md` have dated entries; `specs/README.md` rows 16 + 18 updated
