# Spec Plan: Agent Registry & Capability Card



**Status:** `built` · 2026-08-23 · task 01 complete, all Evaluation Criteria verified; see [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)

---

## Start here

The Agent Registry & Capability Card adds an in‑product view of every agent available to an organization. It shows each agent’s purpose, inputs/outputs, required human approvals, and the model/provider it runs on. Users can enable or disable agents at the org level, and the registry is derived automatically from the codebase to avoid drift. This solves the current lack of visibility into which agents can act on a repo and what they are authorized to do.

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

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D1 | **Derived, not authored.** The card is a projection: agent identity from `agent_core/agents/` plus its skill counterpart in `claude_plugin/skills/`, narrative from a link to `architecture/blocks/` (not copied), human gates from a link to [hitl-decision-model.md](../../../../product/hitl-decision-model.md) rows 1–6, model/provider from `load_config()`. Only per‑org `enabled` state is stored data (D2 — no `repo_scope`). Chosen to avoid the hand‑maintained‑list drift the spec's own Risks section names as the likely regression | User | 2026-08-23 |
| D2 | **Org-wide enable/disable only** — per‑repo scoping needs roles to be meaningful, and [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 decided no roles in v1 | User | 2026-08-23 |
| D4 | **All 8 modules in `agent_core/agents/` appear**, including `pr_review` and `deployment`, not only the six named in [ADR 0002](../../../../decisions/0002-six-agent-loop-as-current-architecture.md). Consistent with D1: the registry reflects what code can actually run against a repo, not what one narrative doc names. ADR 0002 describes arc42's narrative scope, not the module inventory, so this does not amend it | User | 2026-08-23 |

## Success Criteria

- [ ] A new user can answer "what will this thing do to my repo?" without reading the repo
- [ ] Adding an agent module makes it appear in the registry with no second edit
- [ ] Disabling an agent prevents its runs from starting, not just from being displayed
- [ ] The card's stated human gates match the gates the code actually enforces

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
