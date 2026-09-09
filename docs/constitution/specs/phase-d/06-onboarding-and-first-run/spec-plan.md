# Spec Plan: Onboarding & First-Run Experience

**Phase:** D — Product Surfaces
**Sequence:** D2
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md), [02-agent-registry-and-capability-card](../02-agent-registry-and-capability-card/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md)
**Status:** `built` · 2026-08-24 · task 01 (connect, ephemeral indexing, checklist, product-rules bootstrap) and task 02 (Feature Dossier schema, sequencing job, persona-gated ratification, dossier/ratification UI, webhook re-index, staleness indicator, next-steps handoffs) both built and verified

## Start here

- **This spec is done.** All ten Implementation Plan steps across `tasks/01` and `tasks/02` are
  built and verified (2026-08-24) — see the Success Criteria below and
  `docs/status/phase-d-implementation-log.md`'s dated entries for what was verified each session.
  A future session picking this back up is doing maintenance or a follow-on, not finishing the spec.
- **Read first if extending this flow:** this spec's Verified Decisions below, [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  (the cache model D1/D2 rest on), [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
  (the persona-gate exception D5 rests on), and [vision/spec-ontology.md](../../../../vision/spec-ontology.md)
  §*The model* for the Feature Dossier vocabulary this spec borrows a slice of. Also read `tasks/02`'s
  own text on section 11's ratification mechanism (confirmed with the user during the 2026-08-24
  session, not literally spelled out in the task's original Before-you-start block).
- **Test baseline:** `uv run pytest` → 77 passed (2026-08-24, unchanged through all ten steps).
- **Known gap, not this spec's seam to fix:** the `db_sqlite.py::init_db()` concurrency bug (two
  threads racing Alembic's `EnvironmentContext` via the real job queue) both task files' sessions
  flagged and worked around — see `tasks/02`'s closing note.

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
| 1 | Connect a repo from the web, no terminal | ✅ Built | `tasks/01` step 5 — the Settings screen's "Connect a repo" form (from spec 01) now pairs with an "Onboard" trigger; no `agent-cli deploy` involved (see Contracts) |
| 2 | Visible indexing progress | ✅ Built | `tasks/01` steps 2–5 — `GET .../onboarding` polled from the checklist UI while the job runs |
| 3 | Product rules bootstrapped or requested | ✅ Built | `tasks/01` step 6 — "start from a template" / "skip" actions, never blocking (D3) |
| 4 | Docs bridge built as part of onboarding | ✅ Built | `tasks/01` step 1 — `RepoOnboarder` runs `docs_bridge.build_index()` against the ephemeral clone automatically, no separate manual step |
| 5 | A guided first run producing a real artifact | ✅ Built 2026-08-24 | Opens a **Feature Dossier** (a slice of [vision/spec-ontology.md](../../../../vision/spec-ontology.md)) and runs the six built agents against it, ending on a Business Stakeholder go/no-go — see Verified Decision D5; `tasks/02` |
| 6 | A checklist showing what is done and what is missing | ✅ Built | `tasks/01` steps 3–5 — per-step ☑/☐/⚠️ with counts and errors, persisted in `repo_connections.onboarding_state` |
| 7 | Re-onboarding / re-indexing a stale repo | ✅ Built 2026-08-24 | Implementation Plan step 9 — a push event triggers re-index via `GitHubWebhookHandler`, `POST .../reindex` forces one, and a computed `stale` flag on `GET .../onboarding` surfaces in Settings (migration `0008`, D6). **This is codebase-map freshness, not document staleness** — the `Section`/correspondence/staleness graph of [spec-ontology.md](../../../../vision/spec-ontology.md) is out of scope per D5 |
| 8 | Sample/demo repo for evaluation without connecting code | **Out of scope** | D4: not offered in-product by this spec. The `dotnet/eShop` fork stays a phase-0 dev fixture only |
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
  → "Connect a repository"
  → repo connected; onboarding runs as a job, with visible progress:
       ☑ repository reachable
       ☑ codebase map built            (N files, M symbols, isolated per-run index — D2)
       ☐ product rules                 → "none found — start from a template, or skip" (D3)
       ☑ docs bridge indexed           (N sections, M links)
  → "Open your first Feature Dossier" → pick a recent PR (or, if none exists yet, the
    repo as a whole for the Product Understanding step only)
  → Feature Dossier opens, amending sections 01/03/12/11/10 of the arc42 baseline (D5):
       01, 03 drafted by Product Understanding      → ratified by Product Manager
       12    drafted by Product Understanding       → ratified by Domain Expert
       11    drafted/evidenced by Change Impact + Incident Learning → ratified by Tech Lead
       10    evidenced by Feature Build's test run  → ratified by QA / Test Owner
  → Business Stakeholder go/no-go closes the dossier
  → next steps: invite a teammate · install the VS Code extension · connect Slack
```

Partial success stays visible on the checklist. Missing product rules degrades quality without
blocking — matching how `docs_relevant_to_files()` already falls back — but the user is told.

**Persona ratification on the dossier is self-service, not admin-assigned** (per
[ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)):
any org member can claim an open persona slot on their own dossier. This is the one place in Phase D
where a gate is persona-checked rather than open to anyone in the org — everywhere else, R3 stands
unchanged.

---

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/orgs/{id}/repos` | Connect (from [01](../01-accounts-orgs-and-repo-connections/spec-plan.md)); returns the onboarding job |
| `GET` | `/api/orgs/{id}/repos/{repo_id}/onboarding` | Checklist state + per-step progress and errors |
| `POST` | `/api/orgs/{id}/repos/{repo_id}/reindex` | Re-run map + docs bridge; also triggered by webhook push (D6) |
| `POST` | `/api/jobs` | Existing — onboarding steps run as jobs, not inline HTTP work |
| `POST` | `/api/orgs/{id}/repos/{repo_id}/dossiers` | Open a Feature Dossier against a PR (or the repo, Product-Understanding-only) and enqueue the six-agent run (D5) |
| `GET` | `/api/dossiers/{id}` | Dossier state: which of sections 01/03/12/11/10 are drafted/ratified, and by which persona (D5) |
| `POST` | `/api/dossiers/{id}/claim` | Self-service: claim an open persona slot on this dossier (Product Manager / Domain Expert / Tech Lead / QA / Test Owner / Business Stakeholder) — [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) |
| existing | `POST /api/approvals/{id}/approve\|reject` | Reused for the three new gate types (`feature_scope`, `feature_spec`, `test_coverage`) and the now-persona-labeled Tech Lead escalation — no new approval endpoint |

---

## Data Changes

`repo_connections` (from [01](../01-accounts-orgs-and-repo-connections/spec-plan.md)) gains
onboarding state: per-step status, timestamps, counts, last error, and map/index freshness. No
new table if that state fits the connection row.

`approvals` gains `persona` and `decided_by` columns (D5, [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)) —
extending the existing table per A5/A7, not a new one. Three new `type` values (`feature_scope`,
`feature_spec`, `test_coverage`) join the existing `code_correction_patch` / `code_correction_pr`,
per [approval-model.md](../../../../product/approval-model.md) § *Gate types*.

A new `dossiers` table (or a `dossier_id` column on `runs`, if the six agent runs it wraps already
group cleanly under one `run_id` — an implementation-shape call for `tasks/`) holds: which PR/repo it
opened against, which of sections 01/03/12/11/10 are drafted, and their ratification status per
persona. **No `Section`/correspondence/staleness graph** — that is the fuller
[spec-ontology.md](../../../../vision/spec-ontology.md) mechanism and stays out of scope (D5).

---

## Contracts (proposed)

- **Onboarding runs through the job queue**, not inline in a request. Indexing a real repo
  exceeds any sane HTTP timeout, and `JobWorkerPool` already handles timeouts and cancellation.
- **Partial onboarding is a visible state, not a failure or a silent success.** The checklist
  is the contract.
- **No second implementation of map/product-rules generation.** `bootstrap_repo.py`'s
  `generate_codebase_map()` and `generate_product_constitution()` are already generic (they take a
  plain `clone_dir`, no fork-specific state) and the web path calls them directly. What the web path
  does **not** call is `cmd_deploy`/`DeploymentAgent`/`bootstrap_repo.py main()` end-to-end — that
  pipeline forks the target repo to the *operator's own* GitHub account, hardcodes a specific
  developer's git identity into every commit, and deliberately injects a synthetic breaking change on
  a `test/breaking-change` branch. That is Phase 0's guinea-pig test-fixture pipeline, not a general
  onboarding tool, and running it against a real customer's repo would be actively wrong (see
  `Implementation Plan` step 1's corrected notes). The web path's ephemeral clone is new, narrowly
  scoped code — not a duplicate of anything reusable that already existed.
- **Degrade, don't block.** Missing product rules or a missing docs bridge reduces quality and
  says so — the existing fallback behaviour, surfaced.
- **Persona ratification is scoped to the dossier flow only** ([ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)).
  No other Phase D surface becomes role-gated by this spec.
- **The dossier amends only sections a built agent drafts or evidences** — 01, 03, 12, 11, 10.
  Sections 02/04/05/06/08/09 and any correspondence/staleness graph are out of scope (D5).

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
- **A repo with no PRs yet has nothing for Change Impact / Incident Learning / Feature Build to
  amend section 11/10 against.** The dossier's Product Understanding step (01/03/12) still works
  against the repo as a whole; sections 11 and 10 stay unratified until a real PR exists. This is
  a visible partial state, not a blocker (same "degrade, don't block" contract as product rules).
- **Five personas now gate a real flow with no admin UI to assign them** — self-service claiming
  (D5/[ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
  means a solo user onboarding alone claims all five slots themselves. That's expected for v1, not
  a bug: it keeps the flow usable before any org has more than one member.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | ~~Resolve the decisions below~~ | — | Done — see Verified Decisions and [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) |
| 1 | ~~Onboarding as a job action~~ | `agent_core/agents/onboarding.py`, `agent_core/cli.py` | ✅ Done 2026-08-23 — a new ephemeral `RepoOnboarder`/`agent-cli onboard-repo` (not `agent-cli deploy` — see Contracts), map generation using an isolated per-run `codebase-memory-mcp` instance (D2) |
| 2 | ~~Per-step progress persisted~~ | `agent_monitoring/migrations/versions/0006_onboarding_state.py`, `agent_monitoring/db_*.py` | ✅ Done 2026-08-24 — `repo_connections.onboarding_state` (JSON), each step's status/count/error is readable |
| 3 | ~~Checklist endpoint~~ | `agent_monitoring/api.py` | ✅ Done 2026-08-24 — `GET /api/orgs/{id}/repos/{repo_id}/onboarding` |
| 4 | ~~Connect + checklist UI~~ | `agent_monitoring/frontend/src/pages/Settings.tsx` | ✅ Done 2026-08-24 — connect form (from spec 01) paired with a polling checklist panel per repo row |
| 5 | ~~Product-rules bootstrap or template, optional-with-warning~~ | `agent_monitoring/api.py`, `agent_core/agents/onboarding.py`, UI | ✅ Done 2026-08-24 — "start from a template" seeds `repo_connections.product_rules_override`, applied into the ephemeral clone on the next run; "skip" clears it; neither blocks (D3) |
| 6 | `approvals` schema extension | `agent_monitoring/db_*.py`, `agent_monitoring/migrations/versions/0007_dossier_persona_gates.py` | ✅ Done 2026-08-24 — `persona` column added (`decided_by` was **not**: the existing `resolved_by` already records who resolved a gate, so a second column would be redundant); `feature_scope`/`feature_spec`/`test_coverage` gate types added; Tech Lead escalation (`code_correction_pr`) gets its `persona` populated (D5, ADR 0022) |
| 7 | Dossier open + agent sequencing | `agent_core/cli.py::cmd_open_dossier`, `agent_monitoring/api.py`, `agent_monitoring/db_*.py` | ✅ Done 2026-08-24 — opening a dossier enqueues `agent-cli open-dossier`, which runs Product Understanding always and Change Impact/Incident Learning when a PR is given (the same sequence `cmd_impact` already runs); Feature Build is **looked up**, never re-invoked, from an existing successful `build` run for the PR |
| 8 | ~~Dossier + ratification UI~~ | `frontend/src/pages/Dossier.tsx` | ✅ Done 2026-08-24 — a user opens a dossier, sees section status, claims a persona slot, ratifies or rejects a gate, and reaches Business Stakeholder go/no-go |
| 9 | ~~Re-index on webhook push + manual, staleness indicator~~ | `api.py`, `GitHubWebhookHandler`, `migrations/versions/0008_reindex_staleness.py`, `Settings.tsx` | ✅ Done 2026-08-24 — a push event triggers reindex; a user can force one (`POST .../reindex`); a stale map is visible (`GET .../onboarding`'s `stale` flag) before it silently degrades a score (D6) |
| 10 | ~~Next-steps handoffs (invite / extension / Slack)~~ | `frontend/src/pages/Dossier.tsx` | ✅ Done 2026-08-24 — links into [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) (a working invite link); [07](../07-vscode-surface-parity/spec-plan.md)/[08](../08-notification-and-async-approval/spec-plan.md) stated as not yet available (both specs unbuilt) rather than linked |

---

## Decisions Required Before Implementation

**None — decision-complete.** All six decisions below are resolved; see Verified Decisions.

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **Connect-only, no durable server copy.** Code is never durably cloned server-side; the codebase map is generated against the ephemeral, per-run, evicted-after cache defined in [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | User | 2026-08-23 |
| D2 | **Isolated per-run `codebase-memory-mcp` instance, achieved via a `HOME` override.** `codebase-memory-mcp` resolves its entire storage root (`.codebase-memory/`, `.codebase-memory.json`) from `$HOME` — confirmed by inspecting the installed binary (`strings`) and its `config`/`cli` output, which errors "HOME not set" rather than falling back to a fixed path. Each onboarding/reindex job spawns the `index_repository` subprocess with `HOME` set to a fresh temp directory scoped to that job — this is the isolated storage, not a new flag on the tool itself (none exists: `index_repository --help` offers `--repo-path`/`--mode`/`--name`/`--persistence`/`--target-projects`, no DB-path override). The temp `HOME` and its `.codebase-memory/` contents are deleted after the job, win or fail — never the shared, single-writer dev-machine DB CLAUDE.md's `auto_index: false` rule protects, and never contending with a live `codebase-memory-mcp` MCP server using the real `$HOME`. The map is regenerated fresh each time the cache is populated; nothing persists past eviction except the projected `codebase-map.json` artifact, which `repo_connections` keeps a pointer to. "Keep the map a client-side artifact the user uploads" is not the *only* path (per D1/ADR 0015) but stays available as a fallback. **[Amended 2026-09-10 — [ADR 0111](../../../../decisions/0111-cbm-0-10-x-account-daemon-retires-onboarding-cache-isolation.md): cbm 0.10.x's exclusive account daemon refuses any isolated cache dir, so the `HOME`-override mechanism is dead. Onboarding now indexes the target repo into the ambient, daemon-coordinated store as its own project and deletes it on completion; `home_override` / `--home-override` are removed in a follow-up. D1's no-durable-copy guarantee is unaffected. Row kept for the record — decision text not rewritten.]** | User | 2026-08-23 |
| D3 | **Product rules are optional, with a visible quality warning.** Matches this spec's own "degrade, don't block" Contract and how `docs_relevant_to_files()` already falls back today. A template-seed option is offered but never required | User | 2026-08-23 |
| D4 | **No in-product demo repo in this spec.** The `dotnet/eShop` fork stays a phase-0 dev fixture; Planned Scope item 8 is out of scope | User | 2026-08-23 |
| D5 | **The guided first run opens a Feature Dossier** — the change-set-against-a-baseline object from [vision/spec-ontology.md](../../../../vision/spec-ontology.md) — and runs the six built agents against it, closing on a Business Stakeholder go/no-go. Scope is deliberately narrow: only the arc42 sections a built agent actually drafts or evidences participate — **01 & 03** (Product Understanding drafts; Product Manager ratifies), **12** (Product Understanding drafts; Domain Expert ratifies), **11** (Change Impact Analysis + Incident Learning draft/evidence; Tech Lead ratifies), **10** (Feature Build supplies the test-run evidence; QA / Test Owner ratifies). Section 05 stays out — Feature Planning only breaks tasks down against it, it doesn't draft it, and its accountable persona (Architect) isn't built. Code Correction's output feeds section 10/11's Realization edge, not a dossier section of its own. Business Stakeholder ratifies 01 at open and gives the go/no-go after QA, using the "bookending" pattern spec-ontology.md already describes — closing the "confirmation by business that this is what was needed" loop with only personas that already exist in [personas.md](../../../../product/personas.md). Persona ratification is enforced as a **blocking gate for this flow only** — narrowing root decision R3 ("no roles in v1") — recorded in [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md), which also authorizes the `approvals.persona`/`decided_by` schema extension and the three new gate types this needs. Everything else in spec-ontology.md (Architect / Security-Compliance / SRE-Ops / Customer-Success personas, sections 02/04/06/08/09, the `Section`/correspondence/staleness graph, the Architecture-&-Design / Business-validation / Go-to-market stages) is explicitly out of scope — vision-layer, not built here | User | 2026-08-23 |
| D6 | **Staleness policy: re-index on webhook push, plus manual.** Reuses the existing `GitHubWebhookHandler` infrastructure (no new mechanism) and avoids the recurring per-org scheduled-compute cost this spec's own Risks section flags. No cron/scheduled re-index | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Sequences existing CLI capabilities; adds no second onboarding implementation |
| **Orchestrator** | Long work runs as jobs, reusing `JobWorkerPool`'s timeout and cancellation |
| **Graph seam** | [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) — one map engine, not two |
| **Extend before create (A5/A7)** | The dossier's ratification gates extend the existing `approvals` table and its already-documented-but-unbuilt gate types ([approval-model.md](../../../../product/approval-model.md) § *Gate types*), rather than a new approval mechanism |
| **Seam / ADR discipline (K1)** | The one seam this spec touches — persona-gated access, narrowing root decision R3 — is recorded as [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) before any task file was written |

---

## Success Criteria

- [x] A new user goes from sign-up to a rendered agent report without opening a terminal —
      onboarding (connect → indexed → checklist) plus the Feature Dossier UI (`tasks/02`) close this
      loop end to end — **done 2026-08-24**
- [x] Every onboarding step's success, failure, or skip is visible on the checklist — **done, verified
      live 2026-08-24** (`tasks/01`)
- [x] Skipping product rules is allowed and its quality cost is stated — **done, verified live
      2026-08-24** (`tasks/01` step 6)
- [x] A stale codebase map is visible before it degrades a score — **done, verified live 2026-08-24**
      (`tasks/02` Steps 8–9): `repo_connections.last_push_seen_at`/`last_reindexed_at`
      (migration `0008`) drive a computed `stale` flag on `GET .../onboarding`, surfaced in Settings
- [x] ~~The web path calls the same onboarding code as `agent-cli deploy`~~ — **superseded by a
      corrected understanding recorded during `tasks/01` Step 1** (see Contracts § "No second
      implementation of map/product-rules generation"): `agent-cli deploy` is Phase 0's guinea-pig
      test-fixture pipeline (forks to the operator's account, injects a synthetic breaking change) and
      running it against a real org's repo would be wrong, not just non-compliant with D1/D2. The
      correct criterion, met: **the web path calls the same *reusable* functions `agent-cli deploy`
      calls** (`generate_codebase_map`, `generate_product_constitution`'s target path convention),
      via a new, narrowly-scoped ephemeral clone helper — not a second implementation of map/rules
      generation, and not a duplicate of `deploy`'s fork/commit/breaking-change machinery
- [x] A user can open a Feature Dossier, watch sections 01/03/12/11/10 fill in as the six agents
      run, claim a persona slot, and resolve every gate, ending on a Business Stakeholder go/no-go —
      **done and verified 2026-08-24** (`tasks/02` Steps 1–6 backend; Step 7 UI — `Dossier.tsx`,
      typechecked, built, and exercised live against the real API sequence, though not click-tested
      in a real browser — no way to drive one in this environment)
- [x] No user outside the dossier flow is ever blocked by a persona check — R3 holds everywhere else —
      **verified 2026-08-24** via grep (`tasks/02` Step 6)

---

## Review Notes

When picked up: check that no second onboarding implementation appeared. The web flow must
drive `agent-cli deploy`'s code path — a parallel "web onboarding" module is the regression, and
it will drift within one phase.

**On the dossier flow specifically:** check that persona gating stayed confined to the five new/
extended `approvals` gate types this spec names. If a task drifts toward checking `persona` on any
other route or Phase D screen, that is R3 being silently re-opened — stop and point back to
[ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md),
which authorizes this flow only. Also check that no `Section`/correspondence/staleness graph
appeared — that is the fuller [spec-ontology.md](../../../../vision/spec-ontology.md) mechanism,
explicitly deferred by D5, and building it here would be exactly the "speculative architecture"
the spec synthesizer forbids.
