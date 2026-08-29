# Spec Plan: Agent Registry & Capability Card

**Phase:** D — Product Surfaces
**Sequence:** D1
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md)
**Reference pattern:** Uber, *Solving the agent identity crisis* — a central registry as the source of truth for which agents exist and what they are authorized to do
**Status:** `built` · 2026-08-23 · task 01 complete, all Evaluation Criteria verified; see [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)

## Start here

- Task 01 covers all six implementation steps (registry module, model resolution, `org_agent_settings`
  table, registry routes, enforcement at run/job creation, Agents screen). It is not pre-split into
  more than one task file — see that file's own note on whether it should be worked in one sitting.
- Before starting: read [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md)'s
  `org_id`-scoping work (task 02) — this spec's routes and `org_agent_settings` table both hang off
  that org context.

---

## Problem

Six agents run in this product ([ADR 0002](../../../../decisions/0002-six-agent-loop-as-current-architecture.md)),
and a user of the web app cannot find out that fact. Agents exist as Python modules
(`agent_core/agents/`) and as plugin skills (`claude_plugin/skills/`); the dashboard renders
*runs*, never *agents*. There is no in-product answer to:

- Which agents can act on my repo?
- What is each one allowed to touch, and what will it always ask me before doing?
- Which model is this one running on? (It is configurable per agent and invisible.)
- Is this agent enabled for my org, and who turned it on?

Without a registry, the actor chain in [03](../03-actor-chain-and-attribution/spec-plan.md) has
nothing to name, the command center in [05](../05-command-center-fleet-view/spec-plan.md) has no
stable label to group runs under, and every downstream phase that adds an agent adds it as a
surprise.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | A registry listing every agent available to an org | ❌ Not built | The six agents are hard-coded module names today |
| 2 | A capability card per agent — purpose, inputs, outputs, what it writes | ❌ Not built | The narrative already exists in [architecture/blocks/](../../../../architecture/blocks/README.md); the registry should point at it, not restate it |
| 3 | "What it must ask a human before doing" shown per agent | ❌ Not built | Sourced from [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) — the gates already exist, they are just not visible in-product |
| 4 | Which model/provider each agent resolves to | ❌ Not built | Per-agent override already exists and is invisible: `agent_core/cli_config.py::load_config(repo_root, agent=...)` |
| 5 | Enable/disable an agent per org | ❌ Not built | Needs the org from [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) |
| 6 | Scope an agent to specific repos in the org | — | **Out of scope for v1 — D2.** Needs roles to be meaningful, and [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 decided no roles in v1 |
| 7 | Per-agent run history and success rate | 🟡 Partial | `runs.action` already records which action ran; `get_stats` aggregates globally, not per agent |
| 8 | Agent-to-agent authorization policy | — | **Out of scope.** The loop's agent sequence is fixed in code ([ADR 0002](../../../../decisions/0002-six-agent-loop-as-current-architecture.md)); a policy engine over it is speculative |
| 9 | Cryptographic agent credentials | — | **Out of scope.** Uber issues per-agent JWTs because agents call services across a fleet; here agents are in-process steps of one run |

---

## Existing System Fit

The facts a capability card needs are all present — scattered across code, docs, and config.
This spec assembles them; it must not restate them.

| Card field | Where the truth already lives |
|---|---|
| Agent exists, name, purpose | `agent_core/agents/` (`product_understanding`, `change_impact`, `incident_learning`, `code_correction`, `feature_planning`, `feature_build`, plus `pr_review`, `deployment`) |
| Narrative description | [architecture/blocks/](../../../../architecture/blocks/README.md) — one page per agent |
| Skill counterpart | `claude_plugin/skills/<name>/` |
| Model/provider resolved | `agent_core/cli_config.py::load_config(repo_root, agent=...)` — `llm.agents.<agent>` or `AGENT_LLM_PROVIDER_<AGENT>` |
| Client seam | `agent_core/models/client.py` — the `LLMClient` protocol ([ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) |
| Human gates | [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) rows 1–6 |
| Runs per agent | `runs.action` (`agent_monitoring/db_sqlite.py:26`), `list_runs` (`history.py:140`) |
| Aggregate stats | `agent_monitoring/db_sqlite.py:253` `get_stats(conn)` — global, no per-action breakdown |

**The registry must be derived, not hand-maintained.** A second hand-written list of agents
will drift from `agent_core/agents/` within one phase. The card is a projection of the sources
above; only the per-org enable/disable/scope state is new stored data.

---

## Functional Behavior (proposed)

```
Open "Agents" in the org
  → eight cards (D4 — all of agent_core/agents/, not only the six-agent loop), each: name,
    what it does, what it reads, what it writes, what it will ask you before doing, which
    model it runs on (D5), recent runs
  → toggle an agent off for this org        → no run of that type can be started, org-wide (D2 — no per-repo scoping)
  → click through to its runs               → filtered fleet view (spec 05)
  → click through to its architecture page  → the narrative doc, not a copy of it
```

---

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/agents` | The registry for the caller's org — cards plus enabled/scoped state |
| `GET` | `/api/agents/{name}` | One card, including resolved model and recent-run summary |
| `PATCH` | `/api/orgs/{id}/agents/{name}` | `{enabled}` — the only writable state (D2 — no `repo_scope`) |

---

## Data Changes

One new table in both backends: `org_agent_settings` — `(org_id, agent_name, enabled, updated_by,
updated_at)`. No `repo_scope_json` column — per D2, per-repo scoping is out of v1. Absence of a row
means default-enabled, so the registry works before anyone configures anything.

No change to `runs`; `runs.action` already identifies the agent.

---

## Contracts (proposed)

- **Derived, not duplicated.** Agent identity comes from the module/skill inventory; the card
  links to [architecture/blocks/](../../../../architecture/blocks/README.md) rather than copying it.
- **Disabled means the run cannot start**, enforced where runs and jobs are created
  (`agent_monitoring/api.py:258` `POST /api/jobs`, and the agent entry points), not merely
  hidden in the UI.
- **The `LLMClient` seam is untouched** ([ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) —
  the registry *reports* the resolved provider; it does not become a second place that
  chooses one.

---

## Risks & Open Questions

- A registry is exactly the kind of thing that becomes a hand-maintained list nobody updates.
  If it is not derived from the code, it will be wrong by Phase 2.
- Showing "what it will ask you before doing" makes a promise. If the HITL gates in code and
  the rows in [hitl-decision-model.md](../../../../product/hitl-decision-model.md) ever
  disagree, the card is the place a user notices — which is good, but only if someone owns it.
- Per-repo scoping is an authorization feature arriving before roles exist
  ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)). Scoping *what an agent may
  touch* is separable from *who may configure it*, but they will be confused.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | Define the card as a derived model | `agent_core/agents/__init__.py` or a small registry module | Adding an agent module makes it appear with no second edit |
| 2 | Resolve model/provider per agent for display | reuse `agent_core/cli_config.py::load_config` | Card shows the same provider the run would use |
| 3 | `org_agent_settings` in both backends | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | Missing row = enabled |
| 4 | Registry routes | `agent_monitoring/api.py` | Table above responds, org-scoped |
| 5 | Enforce disabled/scope at run and job creation | `agent_monitoring/api.py` | A disabled agent's job is rejected, not hidden |
| 6 | Agents screen in the SPA | `agent_monitoring/frontend/src/pages/` | Six cards, deep-linkable |

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
~~All five decisions below are resolved — see Verified Decisions.~~

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **Derived, not authored.** The card is a projection: agent identity from `agent_core/agents/` plus its skill counterpart in `claude_plugin/skills/`, narrative from a link to `architecture/blocks/` (not copied), human gates from a link to [hitl-decision-model.md](../../../../product/hitl-decision-model.md) rows 1–6, model/provider from `load_config()`. Only per-org `enabled` state is stored data (D2 — no `repo_scope`). Chosen to avoid the hand-maintained-list drift the spec's own Risks section names as the likely regression | User | 2026-08-23 |
| D2 | **Org-wide enable/disable only** — per-repo scoping needs roles to be meaningful, and [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 decided no roles in v1 | User | 2026-08-23 |
| D3 | **Hosted-only enforcement** — `agent-cli` never consults org settings; a hosted admin disabling an agent stops it being invoked through the hosted platform only. Local CLI usage stays fully independent per [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | User | 2026-08-23 |
| D4 | **All 8 modules in `agent_core/agents/` appear**, including `pr_review` and `deployment`, not only the six named in [ADR 0002](../../../../decisions/0002-six-agent-loop-as-current-architecture.md). Consistent with D1: the registry reflects what code can actually run against a repo, not what one narrative doc names. ADR 0002 describes arc42's narrative scope, not the module inventory, so this does not amend it | User | 2026-08-23 |
| D5 | **Model/provider is visible on the card**, read-only, sourced from `load_config(repo_root, agent=...)`. Answers the Problem section's "which model is this one running on?" without adding a way to change it in-product — the `LLMClient` seam ([ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) stays config-only | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | A projection over existing modules, docs, and config — one new small table |
| **Model-agnostic seam** | [ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md) — reports the provider, never selects it |
| **HITL model** | Renders [hitl-decision-model.md](../../../../product/hitl-decision-model.md) rather than defining a second gate list |

---

## Success Criteria

- [ ] A new user can answer "what will this thing do to my repo?" without reading the repo
- [ ] Adding an agent module makes it appear in the registry with no second edit
- [ ] Disabling an agent prevents its runs from starting, not just from being displayed
- [ ] The card's stated human gates match the gates the code actually enforces

---

## Review Notes

When picked up: check that the registry is derived. A hard-coded list of six agent names in a
new module is the regression this spec exists to prevent.

**Built 2026-08-23.** Verified mechanically (not by reading the diff): a throwaway 9th module
added to `agent_core/agents/` made `get_agent_registry()` return 9 entries with zero code changed
outside that one file; removing it dropped back to 8.

**`repo_scope_json` is absent by design**, not by omission — this spec's own Data Changes section
predates D2's resolution to org-wide-only; the migration (`0004_org_agent_settings.py`) and the
`PATCH` route's body (`{enabled: bool}` only) never carried it. Do not read the Data Changes
section above as still describing the shipped schema on that point.

**The HITL row mapping (`registry.py::_HITL_ROWS`) is curated, not derived** — linking an agent to
specific rows in `docs/product/hitl-decision-model.md` inherently requires judgment the module
walk can't produce. Only the agent-name inventory itself is mechanical (D1); an agent with no
entry in `_HITL_ROWS` gets an empty list, not an error.

**Module-graph exception recorded**, not silently taken: `agent_core/agents/registry.py` calls
`cli_config.load_config()` (D5), which the existing edge table forbids for `agent_core/agents/*.py`
generally — `docs/constitution/product/map/02-module-graph.md`'s Edge Table now carries an explicit
carve-out row explaining why (registry.py is a derived inventory, not an agent that executes).
