# Spec Plan: Guinea Pig Repository Setup

**Status:** `built` · `dotnet/eShop` fork setup via `scripts/bootstrap_repo.py` (dev sandbox); connected-org onboarding is `agent-cli onboard-repo` ([ADR 0056](../../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md))

**Phase:** 0 — Bootstrapping  
**itemList:** #1 (Guinea Pig Repository Selection)  
**Depends on:** None  
**Blocks:** Specs 02, 03, 04, 05, 06

---

## Implementation Status (reviewed 2026-08-23)

**✅ Delivered as planned.** The eShop fork is the guinea pig and every later spec builds on it.

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Fork a real OSS repo (D-01: `dotnet/eShop`) | ✅ Built | Decision holds; nothing since has needed a second guinea pig |
| 2 | Clone locally, verify the build | ✅ Built | |
| 3 | Agent scripts live in the fork, not merged into this meta-repo | ✅ Built | Still true — `scripts/bootstrap_repo.py` writes into the fork |
| 4 | Scan scope limited to `src/` service projects | ✅ Built | The graph is still scoped this way |
| 5 | Live CI validation on the fork | ❌ Not done | The one Phase 0 checkpoint never closed — see [phase-1/03-pr-impact-report](../../phase-1/03-pr-impact-report/spec-plan.md) |

**Note:** the guinea-pig sandbox setup — fork, map generation, constitution, CI workflow and
victim branch — is `python scripts/bootstrap_repo.py <repo-url>`, run directly by a developer.
The `agent-cli deploy` subcommand that once wrapped it was retired ([ADR 0056](../../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)); connected-org
onboarding is `agent-cli onboard-repo`.

---

## Problem

Phase 0 validates the PR → Product Understanding → Change Impact → PR comment workflow against a **real** open-source codebase. We need a forked, locally cloned repository with authentic file trees, imports, schemas, and API layers — not a synthetic stub.

---

## Existing System Fit

This repo (`AI-Assisted-Software-Development`) holds constitution, specs, and agent logic. The guinea pig lives in a **separate fork** on GitHub, cloned locally. Agent scripts and CI workflows are added **into the fork**, not into this meta-repo.

Reuse:

- Candidate list and rationale from [`phase-0-bootstrapping.md`](../../../../archive/roadmap/phase-0-bootstrapping-flows.md) §1
- Phase 0 scope from [`implementation-plan.md`](../../../../archive/roadmap/implementation-plan.md)

Do **not** create a monorepo merge unless explicitly decided later.

---

## Functional Behavior

1. Fork [`dotnet/eShop`](https://github.com/dotnet/eShop) to the team's GitHub org/profile.
2. Clone the fork locally to a known path (document in team notes, not committed secrets).
3. Verify build of `src/` service projects (.NET 9 SDK; full Aspire run optional).
4. Record fork URL and scan scope in **Verified Decisions** before proceeding to Spec 02.

### Candidate evaluation criteria

| Criterion | Weight |
|-----------|--------|
| Familiarity for implementers | High |
| Rich dependency graph (models → routers → services) | High |
| Active maintenance / realistic structure | Medium |
| Fast local setup | Medium |

### Selected (verified)

**Option D — .NET:** [`dotnet/eShop`](https://github.com/dotnet/eShop) — reference e-commerce on .NET 9 / Aspire, services-based architecture.

Phase 0 scan scope: `src/` API/service projects (Catalog, Ordering, Basket, etc.). Full AppHost + Docker optional for graph/constitution work.

---

## Open Decisions — VERIFY BEFORE IMPLEMENTATION

| ID | Question | Options | Recommended |
|----|----------|---------|-------------|
| D-01 | Which guinea pig? | A: FastAPI backend, B: Node RealWorld, C: Next.js Taxonomy, D: Other | **D — dotnet/eShop** ✓ |
| D-02 | Fork owner | Personal GitHub vs org account | Team choice |
| D-03 | Local clone path convention | e.g. `~/guinea-pigs/<repo-name>` | Document once, stay consistent |

**Checkpoint:** Implementation must not start until D-01 is confirmed by a human.

---

## Infra/Operational Requirements

- GitHub account with fork permissions
- Local: `git`, .NET 9 SDK, Docker Desktop (for full eShop run — optional for graph/constitution work)
- No cloud resources required for this spec

---

## Risks

- eShop is multi-service + Aspire — Phase 0 graph/constitution work targets `src/` APIs; full `dotnet run` on AppHost requires Docker.
- Microservice breadth may produce large graphs — scope Graphify indexing to `src/**/*.csproj` service folders initially.

---

## Implementation Plan

See task files:

1. [`tasks/01-select-and-fork.md`](tasks/01-select-and-fork.md)
2. [`tasks/02-clone-and-verify.md`](tasks/02-clone-and-verify.md)

---

## Constitutional Alignment

| Constitution | Alignment |
|--------------|-----------|
| **Simplicity** (`01-simplicity-guardrails.md`) | One fork, one stack — no multi-repo matrix in Phase 0 |
| **Repo Fit** (`05-repo-fit.md`) | Use existing OSS patterns; do not redesign the guinea pig |
| **Execution Enforcement** (`99-execution-enforcement.md`) | Verify D-01 explicitly; no silent assumption of Python |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D-01 | **dotnet/eShop** — https://github.com/dotnet/eShop | User | 2026-06-13 |
| D-02 | _pending_ | | |
| D-03 | _pending_ | | |

---

## Success Criteria

- [ ] Fork exists on GitHub and is accessible to CI (later specs)
- [ ] Local clone succeeds; backend/API layer starts or tests pass per upstream README
- [ ] D-01 recorded in Verified Decisions table above
- [ ] Chosen repo path documented for team (outside this repo if it contains machine-specific paths)
