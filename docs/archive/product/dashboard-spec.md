# Dashboard Specification

The dashboard is the primary decision surface for all eight personas
([ADR 0001](../../decisions/0001-dashboard-first-hitl-with-pr-sync.md)). This document is its screen
inventory and information architecture: what exists, what each persona needs, and what has to be
built for the six unbuilt gates in [hitl-decision-model.md](../../product/hitl-decision-model.md).

**Legend:** ✅ built · ⚠️ partial · ⬜ not built.

> # ⛔ SUPERSEDED (2026-08-23) — not authoritative
>
> **[ADR 0018](../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) supersedes
> this document.** The product's navigation grammar is
> [phase-d/04](../../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s four
> locations — **Inbox / Activity / Agents / Settings** — rendered identically for every user in an
> org. This page stays in the tree as the prior information architecture (this repo's decision
> convention is append-only), but **do not implement a screen from it.**
>
> What specifically no longer holds:
>
> - **§ Per-persona view specification is retired.** Its "must show / must not show" rules are
>   superseded. Per-persona rendering needs a role system to gate it, and there are no roles in v1
>   ([R3](../../constitution/specs/phase-d/decisions-required.md); [phase-d/01](../../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D6).
>   [ADR 0003](../../decisions/0003-persona-based-approval-routing.md)'s decision to route *approval
>   decisions* to named personas **still stands** — only the rendering consequence is retired. Also
>   note design principle 2 below ("A Business Stakeholder and a Developer … must not see the same
>   page"), which is superseded along with it.
> - **The route list is superseded.** `/features/new` and `/features/{id}/questions` become states
>   within Inbox/Activity, not screens of their own.
> - **`/platform/*` is out of scope entirely** —
>   [ADR 0017](../../decisions/0017-platform-admin-boundary-reserved-not-built.md) defers the Platform
>   Admin boundary; [phase-d/01](../../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
>   only reserves a `platform_roles` table for it.
> - The auth prerequisite named in § Build order is owned by
>   [phase-d/01](../../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md),
>   which is decision-complete as of 2026-08-23.
>
> The ⚠️ banner that previously stood here said phase-d/04 Decision 7 was *unanswered* and that
> "only this document carries" the per-persona rules. Both statements were true when written and
> are false now; ADR 0018 answered that decision.

## Design principles

1. **One decision per screen.** A persona arrives to answer one question and leaves. The inbox is a
   queue of questions, not a browser of runs.
2. **Detail matches the persona, not the data.** A Business Stakeholder and a Developer looking at
   the same run must not see the same page. A diff shown to someone who cannot read it is not
   transparency, it's noise.
3. **Deterministic and generated content are visually distinct.** Scores are reproducible; narrative
   is not. A reader must be able to tell which they're trusting
   ([ADR 0006](../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)).
4. **Blind spots are first-class.** `confidence_notes` — what the system doesn't know — belongs next
   to the score, not in a footnote. A confident-looking score over an unmapped file is the most
   dangerous thing this product can render.
5. **Approving is an action with consequences.** A gate that resumes a pipeline must say what will
   happen, before it happens.
6. **The dashboard never shows a state the PR contradicts.** Sync is one-directional today; the UI
   must not imply otherwise.

## Information architecture

```
/                          Dashboard        ✅  stats, recent runs
/runs                      Run List         ✅  history, tenant text-filter
/runs/{id}                 Run Detail       ✅  ContextBus timeline, pipeline stages, report
/approvals                 Approvals        ⚠️  ONE undifferentiated queue for everyone
/jobs                      Jobs             ⬜  API exists (/api/jobs/*), no screen

        ── needed for the persona model ──
/inbox                     My Inbox         ⬜  filtered by persona; replaces the global queue
/approvals/{id}            Decision Detail  ⬜  one screen per gate type, per-persona rendering
/features/new              Scope Intake     ⬜  Business Stakeholder entry point, upstream of any run
/features/{id}/questions   Question Thread  ⬜  PM / Domain Expert clarification loop
/platform/*                Platform Ops     ⬜  Platform Admin — SEPARATE auth boundary
```

## Screens as built

| Screen | Code | Shows | Gap against the persona model |
|---|---|---|---|
| **Dashboard** | `pages/Dashboard.tsx` | `get_stats()` aggregates, recent runs | Aggregates across all personas; no "what needs *me*" |
| **Run List** | `pages/RunList.tsx` | Runs with a tenant **text filter** | A text box, not a tenant switcher — no `GET /api/tenants` exists |
| **Run Detail** | `pages/RunDetail.tsx`, `components/PipelineStages.tsx` | `derive_pipeline_stages()` reached/skipped/failed per agent, `ContextBus` snapshot, impact report | Stage derivation only covers `impact`/`correct` — a `plan`/`build` run shows **no stages at all** |
| **Approvals** | `pages/Approvals.tsx` | All pending items; approve/reject with a reason | One queue, no persona, no assignee, no per-type rendering |

Server-rendered fallbacks in `agent_monitoring/templates/` mirror these so the dashboard works with
no frontend build step.

## Per-persona view specification

The same run, rendered for whoever is deciding. "Must show" is the minimum for the decision to be
meaningful; "must not show" matters as much — it's what keeps a screen usable by a non-engineer.

### Developer ✅

- **Decides:** apply this patch / merge this PR.
- **Must show:** full diff with syntax highlighting; deterministic blast-radius score *and*
  `confidence_notes`; cited incidents with links to postmortems; sandbox test output; the full
  `ContextBus` timeline; for a patch gate, **an explicit statement that approving will apply, test,
  push, and open a PR**.
- **Built:** approve/reject with reason. Missing: the consequence statement, and syntax highlighting.

### Tech Lead ⚠️

- **Decides:** escalated high-blast-radius changes.
- **Must show:** everything the Developer sees, plus severity and keystones promoted to the top, and
  **why this escalated to them** — which threshold, which file.
- **Gap:** the escalation flag exists in the agent; the dashboard has no notion of "this is a Tech
  Lead item." Fixing this is one `persona` column plus a filter — see
  [approval-model.md](../../product/approval-model.md).

### Product Manager ⬜

- **Decides:** does the spec match intent (row 4); answers intent questions (row 2).
- **Must show:** the spec plan and task breakdown **as prose**; which product rules it invoked; the
  original request beside the interpretation so drift is visible.
- **Must not show:** diffs, graph edges, blast-radius numbers.
- **Data ready today:** `FeaturePlanResult.spec_plan` and `.task_file` in `ContextBus`. Needs a
  payload column and a screen — nothing agent-side is missing.

### Domain Expert ⬜

- **Decides:** is a business rule handled correctly (row 3).
- **Must show:** the single question, the relevant `constitution/` excerpt, and the assumption the
  agent made in the absence of an answer.
- **Must not show:** anything else. This persona is being interrupted for one question.
- **Gap:** `FeaturePlanResult.questions` is a flat list with no topic tag — nothing distinguishes an
  intent question from a domain question, so routing by topic has no input yet.

### QA / Test Owner ⬜

- **Decides:** is this adequately tested (row 5).
- **Must show:** generated tests as their own diff, separate from the implementation; sandbox
  pass/fail and full output; coverage delta; **which sandbox backend ran** — a subprocess-fallback
  pass is a weaker signal than a Docker pass and must not look identical.
- **Data ready today:** `tests_passed`, `test_output`. Coverage delta is not computed.

### Business Stakeholder ⬜

- **Decides:** is this worth building now (row 1).
- **Must show:** plain-language intent, and nothing else. Optionally: has this area caused incidents
  before.
- **Structurally different from every other gate:** it sits *upstream of any run*, so it has no
  `run_id` to attach to. This is the one gate that needs an intake path, not a pipeline pause — see
  [approval-model.md](../../product/approval-model.md) § Rules.

### UX Designer ⬜

- **Decides:** does this respect intended UI/UX (row 6).
- **Must show:** rendered UI or screenshot, not source.
- **Furthest from buildable:** nothing classifies a diff as UI-touching, and nothing renders a
  frontend diff visually. Needs a path-based classifier and a preview mechanism before a screen is
  even meaningful. Journey 3 in [journeys.md](../../product/journeys.md) is deliberately left incomplete for this
  reason.

### Platform Admin ⬜

- **Decides:** prompt/template/eval rollout across tenants.
- **Separate application boundary** — different auth, different data. Per
  [../architecture/02-constraints.md](../../architecture/02-constraints.md), this must **not** share an
  inbox with the other seven.

## Cross-cutting UI requirements

| # | Requirement | Why | Status |
|---|---|---|---|
| U1 | Deterministic scores visually distinguished from LLM narrative | Principle 3 | ⬜ report renders as one Markdown blob |
| U2 | `confidence_notes` rendered beside the score | Principle 4 | ⬜ present in data, not surfaced |
| U3 | Patch gates state what approving will execute | Principle 5 | ⬜ |
| U4 | Sync direction shown honestly (dashboard → PR only) | Principle 6 | ⬜ |
| U5 | Reject requires a reason | Feeds Feedback Intelligence | ✅ field exists, not enforced |
| U6 | Pipeline stages for `plan`/`build` runs | `derive_pipeline_stages()` returns `[]` for them | ⬜ |
| U7 | Tenant **switcher**, not a text filter | Needs `GET /api/tenants` | ⬜ |
| U8 | Jobs screen over the existing `/api/jobs/*` | Queue is invisible; a paused job looks like a hung one | ⬜ |
| U9 | Native Claude Code skill runs appear in history | Today they bypass instrumentation entirely | ⬜ |

## Build order

Ranked by value per unit of work — cheap items first only where they unblock something real.

| # | Item | Why here |
|---|---|---|
| 1 | `persona` + `decided_by` columns; `/inbox` filtered by persona | Additive columns, cheap now and expensive after real multi-user data. Unblocks every row below and makes ADR 0003 enforceable rather than aspirational. |
| 2 | Per-type decision rendering at `/approvals/{id}` | The frame every unbuilt gate slots into. Also lands U1–U3 on the two gates that already exist. |
| 3 | `feature_spec` gate (PM) | Highest-value single gate: data is ready, and it inserts a human between planning and code generation — currently the task file flows straight through unreviewed. |
| 4 | `planning_question` thread (PM / Domain Expert) | Needs a topic tag on `FeaturePlanResult.questions` first — small agent change, then a screen. |
| 5 | `test_coverage` gate (QA) | Data ready; must distinguish sandbox backends to be honest. |
| 6 | `feature_scope` intake (Business Stakeholder) | Needs a new upstream path, not a pause — larger than it looks. |
| 7 | `ui_review` (UX) | Needs classification + rendering before a screen means anything. |
| 8 | Platform Ops surface | Separate boundary; only matters with more than one tenant. |

**Auth gates all of this in practice.** Every screen above assumes a logged-in persona, and the
dashboard binds to `127.0.0.1` with no auth today
([../architecture/11-risks-and-technical-debt.md](../../architecture/11-risks-and-technical-debt.md)).
That gate is now owned by
[phase-d/01](../../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md), and
item 1's `decided_by` column is the same field
[phase-d/03](../../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md) § Data
Changes calls **`approvals.resolved_by`** — one column, two names across two specs. **Build it
once, from phase-d/03**, and settle the name there. Item 3 (`feature_spec` gate) is
[phase-2/04](../../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md).
Items 1–2 can be built and used single-operator; items 3 onward describe a multi-person workflow
that cannot ship without it.
