# Spec Plan: Onboarding & First-Run Experience

**Phase:** D — Product Surfaces
**Sequence:** D2
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md), [02-agent-registry-and-capability-card](../02-agent-registry-and-capability-card/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md)
**Status:** ❌ Not built — forward spec

---

## Problem

Getting a repository to the point where an agent can say anything useful about it requires a
terminal and knowledge of this repo's conventions. The steps exist and are automated
individually — `agent-cli deploy` onboards a repo from a GitHub URL, a `codebase-map.json` has
to be generated, `constitution/product/product-rules.md` has to exist because four agents read
it on every run, and `agent-cli index-docs` builds the Phase C docs↔code bridge — but nothing
sequences them for a person who has just signed in.

The result: [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) delivers a login that
lands the user in an empty org with no path forward, and every capability the rest of Phase D
builds is unreachable for anyone who is not already a contributor to this repo.

This spec is the path from "signed in" to "read something an agent produced about my code."

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Connect a repo from the web, no terminal | ❌ Not built | `agent-cli deploy` does the work; nothing exposes it |
| 2 | Visible indexing progress | ❌ Not built | Graph/map generation is the slow step and is currently silent |
| 3 | Product rules bootstrapped or requested | 🟡 Partial | [phase-0/03](../../phase-0/03-product-constitution/spec-plan.md) built the file and its read path; nothing helps a new org author one |
| 4 | Docs bridge built as part of onboarding | 🟡 Partial | `agent-cli index-docs` exists; it is a separate manual step |
| 5 | A guided first run producing a real artifact | ❌ Not built | The moment the product justifies itself |
| 6 | A checklist showing what is done and what is missing | ❌ Not built | Onboarding fails partially and silently today |
| 7 | Re-onboarding / re-indexing a stale repo | ❌ Not built | The map goes stale; nothing surfaces that |
| 8 | Sample/demo repo for evaluation without connecting code | 🟡 Partial | The `dotnet/eShop` fork exists as a demo fixture ([phase-0/01](../../phase-0/01-guinea-pig-repo/spec-plan.md)) — not offered in-product |
| 9 | Installing the VS Code extension as part of onboarding | ❌ Not built | Handoff into [07](../07-vscode-surface-parity/spec-plan.md) |
| 10 | Marketplace/plugin publication | — | Out of scope — tracked in [status/plugin-packaging.md](../../../../status/plugin-packaging.md) |

---

## Existing System Fit

Every step is built. None of them is sequenced or observable.

| Step | Existing mechanism | Gap |
|---|---|---|
| Onboard a repo from a URL | `agent-cli deploy` (`agent_core/cli.py:855`) | CLI only; no progress, no org association |
| Codebase map | `codebase-memory-mcp` → `scripts/codebase_memory_to_codebase_map.py` → `codebase-map.json` ([ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)) | The input every deterministic score uses; generating it is a developer-machine activity |
| Product rules | `agent_core/context/codebase_map.py:154` `ProductRules(rules_path)`, `extract_rules_for_files()` | Read on every run by four agents; no authoring path |
| Docs bridge | `agent-cli index-docs` (`agent_core/cli.py:1054`), `agent_core/context/docs_bridge.py:195` `build_index()` | Separate step; `docs_relevant_to_files()` falls back to unfiltered when absent, so skipping it degrades quality invisibly |
| Doc sync from Confluence/Notion | `agent-cli sync-docs` (`agent_core/cli.py:1038`) | Optional, manual |
| First run | `agent-cli impact` / `review` (`cli.py:862,848`) | CLI only |
| Background execution | `agent_core/orchestrator.py` `JobWorkerPool`, `POST /api/jobs` | Available — onboarding steps are long-running jobs and should use it |
| Demo repo | [phase-0/01](../../phase-0/01-guinea-pig-repo/spec-plan.md) — `dotnet/eShop` fork | Fixture, not a product affordance |

**The honest constraint:** the graph is produced by `codebase-memory-mcp`, and CLAUDE.md records
that `auto_index` must stay false because several MCP servers share one single-writer SQLite DB.
Server-side indexing for many orgs is therefore not simply "call the same thing in a loop." That
is Decision 2, and it is the hard part of this spec.

---

## Functional Behavior (proposed)

```
Sign in → empty org
  → "Connect a repository" (or "Explore the demo repo")
  → repo connected; onboarding runs as a job, with visible progress:
       ☑ repository reachable
       ☑ codebase map built            (N files, M symbols)
       ☐ product rules                 → "none found — start from a template, or skip"
       ☑ docs bridge indexed           (N sections, M links)
  → "Run your first analysis" → pick a recent PR or a working diff
  → the report renders in the run detail view
  → next steps: invite a teammate · install the VS Code extension · connect Slack
```

Partial success stays visible on the checklist. Missing product rules degrades quality without
blocking — matching how `docs_relevant_to_files()` already falls back — but the user is told.

---

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/orgs/{id}/repos` | Connect (from [01](../01-accounts-orgs-and-repo-connections/spec-plan.md)); returns the onboarding job |
| `GET` | `/api/orgs/{id}/repos/{repo_id}/onboarding` | Checklist state + per-step progress and errors |
| `POST` | `/api/orgs/{id}/repos/{repo_id}/reindex` | Re-run map + docs bridge |
| `POST` | `/api/jobs` | Existing — onboarding steps run as jobs, not inline HTTP work |

---

## Data Changes

`repo_connections` (from [01](../01-accounts-orgs-and-repo-connections/spec-plan.md)) gains
onboarding state: per-step status, timestamps, counts, last error, and map/index freshness. No
new table if that state fits the connection row.

---

## Contracts (proposed)

- **Onboarding runs through the job queue**, not inline in a request. Indexing a real repo
  exceeds any sane HTTP timeout, and `JobWorkerPool` already handles timeouts and cancellation.
- **Partial onboarding is a visible state, not a failure or a silent success.** The checklist
  is the contract.
- **No second onboarding path.** Whatever `agent-cli deploy` does is what the web triggers.
- **Degrade, don't block.** Missing product rules or a missing docs bridge reduces quality and
  says so — the existing fallback behaviour, surfaced.

---

## Risks & Open Questions

- **Server-side indexing is the real cost of this spec**, and CLAUDE.md's single-writer
  constraint means it cannot be naively parallelized across orgs.
- Connecting a repo means holding a credential that can read it — the same question as
  [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) Decision 2, arriving here first
  in user-visible form.
- Product rules are the highest-leverage input and the one a new user cannot write on day one.
  Onboarding that demands them stalls; onboarding that skips them produces a weak first run —
  which is the impression that decides whether anyone comes back.
- Maps go stale. Nothing detects that today, so a quietly-stale map degrades every score.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | Onboarding as a job action | `agent_core/orchestrator.py` consumers, `agent_core/cli.py` | `agent-cli deploy` runs as an enqueued job |
| 2 | Per-step progress persisted | `agent_monitoring/db_*.py` | Each step's status/count/error is readable |
| 3 | Checklist endpoint | `agent_monitoring/api.py` | The table above responds |
| 4 | Connect + checklist UI | `frontend/src/pages/` | A user connects a repo without a terminal |
| 5 | Product-rules bootstrap or template | `agent_core/context/codebase_map.py` consumers, UI | A new org gets a starting rules file or an explicit skip |
| 6 | Guided first run | `frontend/src/pages/` | Ends on a rendered report |
| 7 | Re-index and staleness indicator | `api.py`, UI | A stale map is visible before it silently degrades a score |
| 8 | Next-steps handoffs (invite / extension / Slack) | UI | Links into [01](../01-accounts-orgs-and-repo-connections/spec-plan.md), [07](../07-vscode-surface-parity/spec-plan.md), [08](../08-notification-and-async-approval/spec-plan.md) |

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**Where does the code live during onboarding?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Server-side clone; index on the user's machine and upload the map; connect-only with no server copy | The central hosting question in user-visible form. Determines whether the product ever holds customer source |
| 2 | **How is the map generated server-side?** *(informed, not fully resolved — see Verified Decisions)* | Run `codebase-memory-mcp` per org with isolated storage; keep the map a client-side artifact the user uploads | CLAUDE.md's single-writer constraint (`auto_index` false, one shared SQLite DB) means the current setup does not multi-tenant as-is |
| 3 | **Are product rules required to finish onboarding?** | Required; template-seeded; optional with a visible quality warning | Required stalls new users; optional produces a weak first run. Both are defensible; the choice is a product call |
| 4 | **Is there an in-product demo repo?** | Yes — the existing `dotnet/eShop` fork; or no | A demo lets someone evaluate before granting repo access, and doubles as the fixture that keeps onboarding tested |
| 5 | **What is the guided first run?** | Change Impact on a recent PR; Product Understanding on the repo; user's choice | Determines the first impression, and which agent must be reliable first |
| 6 | **Staleness policy** | Re-index on a schedule; on webhook push; manual only | Automatic re-indexing is the first recurring server-side cost per org |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **Connect-only, no durable server copy.** Code is never durably cloned server-side; the codebase map is generated against the ephemeral, per-run, evicted-after cache defined in [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | User | 2026-08-23 |
| D2 | *Partially informed by D1*: map generation happens against the ephemeral per-run cache, not a persistent per-org `codebase-memory-mcp` instance — ruling out "keep the map a client-side artifact the user uploads" as the only path, since the cache model needs server-side generation too. The exact mechanism (isolated per-org run vs. shared-with-locking) is still open when this spec is scheduled | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Sequences existing CLI capabilities; adds no second onboarding implementation |
| **Orchestrator** | Long work runs as jobs, reusing `JobWorkerPool`'s timeout and cancellation |
| **Graph seam** | [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) — one map engine, not two |

---

## Success Criteria

- [ ] A new user goes from sign-up to a rendered agent report without opening a terminal
- [ ] Every onboarding step's success, failure, or skip is visible on the checklist
- [ ] Skipping product rules is allowed and its quality cost is stated
- [ ] A stale codebase map is visible before it degrades a score
- [ ] The web path calls the same onboarding code as `agent-cli deploy`

---

## Review Notes

When picked up: check that no second onboarding implementation appeared. The web flow must
drive `agent-cli deploy`'s code path — a parallel "web onboarding" module is the regression, and
it will drift within one phase.
