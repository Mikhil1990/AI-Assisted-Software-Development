# Task 01: Registry Module, org_agent_settings, Routes, Enforcement & Agents Screen

**Spec:** [Agent Registry & Capability Card](../spec-plan.md) — Implementation Plan steps 1–6
**Depends on:** [phase-d/01](../../01-accounts-orgs-and-repo-connections/spec-plan.md), complete —
the auth dependency, `Identity`, org scoping, and the Alembic migration chain
(`agent_monitoring/migrations/versions/0001`–`0003`) all exist and this task builds on them.
All decisions answered: D1 (derived, not authored), D2 (org-wide enable/disable only, no per-repo
scoping), D3 (hosted-only enforcement — `agent-cli` never consults org settings), D4 (all 8 modules
in `agent_core/agents/` appear), D5 (model/provider visible, read-only).

---

## ⚠️ Before you start — address these first

**1. This is one task file for a whole spec's implementation plan — size the session honestly.**
Six steps (registry module, model resolution, migration + accessors in both backends, three routes,
enforcement at job creation, and a new SPA screen) is more than phase-d/01's task 02 alone. If you
cannot implement *and verify* all of it in one sitting, stop after step 4 (the registry is readable
via `GET /api/agents`) and say so — do not start step 5 (enforcement) or step 6 (UI) without room to
verify them.

**2. "Derived, not curated" (D1) is the one property that must be checked mechanically, not by
reading the diff.** The verification for this task is not "does the registry module list eight
agents" — it is "if an agent module is added or removed from `agent_core/agents/`, does the registry
change with **zero** edits anywhere else." Prove this before calling step 1 done: temporarily add
(then remove) a throwaway module, or write the inventory function to walk the package and check its
output changes with no code touched. A hand-written list of eight names in a new module — even one
that matches today's inventory exactly — is the regression this spec's own § Review Notes exists to
prevent.

**3. Enforcement (step 5) belongs at job/run creation, not only in the UI.** `POST /api/jobs`
(`agent_monitoring/api.py:643-644`, `api_create_job`) is the one place today that starts a run for a
given `action` (agent name) and `org_id` (via `Identity`, per phase-d/01). A disabled agent's job
must be rejected there with a 4xx before a job row is ever created — a UI that merely hides a
disabled agent's card while the API still accepts the job is not the enforcement the spec's Success
Criteria describe ("Disabling an agent prevents its runs from starting, not just from being
displayed").

**4. Hosted-only means exactly that (D3).** Nothing in `agent_core/` (the CLI, `agent-cli`, any
agent's `run()`) may import or query `org_agent_settings` or call into `agent_monitoring/db.py` for
this feature. The enforcement in step 5 lives entirely in `agent_monitoring/api.py`'s job-creation
path. If you find yourself adding an org-settings check inside `agent_core/agents/`, stop — that is
D3 being silently re-opened.

**5. Migration, not raw DDL.** Per [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md),
the new `org_agent_settings` table is a new Alembic revision (`agent_monitoring/migrations/versions/0004_...py`),
chained after `0003_tenant_scoping_backfill.py` — not a hand-written `CREATE TABLE` in
`db_sqlite.py`/`db_postgres.py` init code.

**6. Re-check the baseline.** `uv sync --extra dev --extra monitoring && uv run pytest` before your
first edit. Record the count. Do not add tests unless asked (K7) — but do run the suite and report
the real result (A10).

---

## Steps

1. **Registry module as a derived inventory.** Add `agent_core/agents/registry.py` (or extend
   `agent_core/agents/__init__.py` if it is already the natural single import point — check first)
   exposing a function that walks `agent_core/agents/` and returns every agent module (D4: all 8 —
   `product_understanding`, `change_impact`, `incident_learning`, `code_correction`,
   `feature_planning`, `feature_build`, `pr_review`, `deployment`), each with: name, its skill
   counterpart path under `claude_plugin/skills/<name>/` (if one exists — `pr_review` and
   `deployment` may not have one; record that as null/absent, not an error), a link to its
   `architecture/blocks/` narrative page, and a link to the relevant row(s) of
   [hitl-decision-model.md](../../../../../product/hitl-decision-model.md). No prose description is
   stored — D1.
2. **Resolve model/provider per agent for display (D5).** Call
   `agent_core/cli_config.py::load_config(repo_root, agent=<name>)` for each agent in the inventory
   and surface the resolved provider/model as a read-only field. No new resolution logic — reuse the
   existing per-agent override path (`llm.agents.<agent>` / `AGENT_LLM_PROVIDER_<AGENT>`) exactly as
   the CLI does.
3. **`org_agent_settings` migration and accessors, both backends.**
   New revision `agent_monitoring/migrations/versions/0004_org_agent_settings.py`:
   `org_agent_settings (org_id, agent_name, enabled, updated_by, updated_at)`, primary key
   `(org_id, agent_name)`, `enabled` boolean. **No `repo_scope_json` column** — D2 resolved to
   org-wide only; the spec plan's "Data Changes" section predates that answer and should not be
   followed literally on this point (the field's absence goes in the spec's Review Notes once built).
   Add matching functions to `db.py` + `db_sqlite.py` + `db_postgres.py` together (A7):
   `get_org_agent_setting(conn, org_id, agent_name) -> Optional[dict]`,
   `list_org_agent_settings(conn, org_id) -> List[dict]`,
   `set_org_agent_setting(conn, org_id, agent_name, enabled, updated_by) -> dict` (upsert — a missing
   row means default-enabled, per the spec's Data Changes note).
4. **Registry routes**, org-scoped through the existing `Identity`/`require_csrf_header` pattern
   (`agent_monitoring/api.py`, alongside the other `/api/orgs/{org_id}/...` routes):
   - `GET /api/agents` — every card from step 1+2, joined with this org's `org_agent_settings` (missing
     row = `enabled: true`).
   - `GET /api/agents/{name}` — one card, plus a recent-run summary. Use the run history already
     scoped by `org_id` (`agent_monitoring/db.py::list_runs`, filtered by `action == name`) — do not
     add a second query path; there is no per-action breakdown in `get_stats` today and this task does
     not need to add one, a filtered `list_runs` call is enough for "recent runs."
   - `PATCH /api/orgs/{org_id}/agents/{name}` — body `{enabled: bool}` only (no `repo_scope`, per D2).
     The only writable state, per the spec's API Contract and Contracts sections.
5. **Enforce at job creation.** In `api_create_job` (`agent_monitoring/api.py:643-644`), before a job
   row is created, look up `get_org_agent_setting(conn, identity.org_id, job.action)`. If it exists
   and `enabled` is `False`, reject with 4xx (403, matching the permission-denied-vs-not-found
   distinction phase-d/01 task 02 already established) rather than silently accepting or creating a
   job that never runs. A missing row is enabled — do not reject on absence.
6. **Agents screen in the SPA** (`agent_monitoring/frontend/src/pages/Agents.tsx`, new file, plus the
   matching `api.ts`/`types.ts` additions and a `Nav.tsx` link): six-or-eight cards (D4) — name, what
   it reads/writes (from the architecture-blocks link, rendered as a link not restated prose per D1),
   its HITL-gate link, its model/provider (D5), an enable/disable toggle (D2 — org-wide, calling the
   `PATCH` route), and a "recent runs" link that deep-links into the existing run list filtered by
   `action`. Deep-linkable per the spec's Implementation Plan (`/app/agents/:name` or equivalent).

---

## Evaluation Criteria

- [ ] `GET /api/agents` returns all 8 modules in `agent_core/agents/` (D4), each with name, skill-path
      (or null), architecture-blocks link, HITL-gate link, and resolved model/provider
- [ ] Adding a throwaway 9th module to `agent_core/agents/` and calling `GET /api/agents` again shows
      9 entries with **no code changed outside the new module file** — removing it drops back to 8
- [ ] `GET /api/agents/{name}` includes a recent-run summary scoped to the caller's org
- [ ] `PATCH /api/orgs/{org_id}/agents/{name}` with `{enabled: false}` persists, and a repeat
      `GET /api/agents` for that org reflects it; a different org's `GET /api/agents` is unaffected
- [ ] With an agent disabled for org A, `POST /api/jobs` with that `action` and org A's credential is
      rejected (4xx) before any job row exists; the same call for org B (or for a different, enabled
      action) succeeds
- [ ] `agent-cli` invoked locally for a disabled-in-hosted agent still runs — no `agent_core/` code
      path queries `org_agent_settings` (D3)
- [ ] No `repo_scope` field exists anywhere in the schema, accessors, routes, or SPA (D2)
- [ ] The Agents screen renders one card per registry entry, shows the model/provider, and the
      enable/disable toggle round-trips through the PATCH route
- [ ] `uv run pytest` passes at the pre-change baseline count or higher
