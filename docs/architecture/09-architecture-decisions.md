# 9. Architecture Decisions

*arc42 section 9. This section indexes the ADRs in [../decisions/](../decisions/) — decisions are
written there, not inline here.*

| ADR | Decision | Status |
|---|---|---|
| [0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md) | Dashboard is the primary HITL decision surface; PR stays synced as secondary | Accepted |
| [0002](../decisions/0002-six-agent-loop-as-current-architecture.md) | arc42 describes the six-agent wedge as current architecture, not the long-term vision | Accepted (one consequence amended by 0004) |
| [0003](../decisions/0003-persona-based-approval-routing.md) | Route dashboard decisions to eight named personas, not one generic "human" | Accepted |
| [0004](../decisions/0004-docs-layered-by-volatility-and-audience.md) | Docs are layered by volatility and audience; nothing at the root | Accepted |
| [0005](../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md) | `LLMClient` protocol is the model-agnostic seam; no agent knows its provider | Accepted (retrofitted) |
| [0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) | Scores are deterministic and never blended into LLM prose | Accepted (retrofitted) |
| [0007](../decisions/0007-storage-backend-router.md) | Storage is a backend router: SQLite by default, Postgres by config | Accepted (retrofitted) |
| [0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md) | Local-first distribution via Claude Code plugin; cloud is a target, not a prerequisite | Accepted (retrofitted) |
| [0009](../decisions/0009-jsonl-as-source-of-truth-audit-log.md) | The JSONL log is the audit source of truth; the database is an index over it | Accepted (retrofitted) |
| [0010](../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) | `codebase-memory-mcp` replaces graphify as the `codebase-map.json` generator | Accepted |
| [0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) | Distribution is multi-tool plugins (Claude Code, Cursor, Codex, ...); MCP is scoped to individual agents, not the ecosystem surface | Accepted |
| [0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) | The hosted webhook path gates on the same dashboard approval as the local path | Accepted (decision recorded; not yet built) |
| [0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) | Rejecting an approval pushes a blocking comment back to the PR | Accepted (decision recorded; not yet built) |
| [0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) | The human-facing surfaces are one platform — hosted web, VS Code, notifications — specified once as Phase D and sequenced ahead of Phases 2–4 | Accepted — six of its nine specs are now built |
| [0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | The hosted app never executes against a durable clone of customer code; a read-only, per-run/evicted cache stands in | Accepted |
| [0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | The local-first plugin stays the product and stays independent — it never becomes a free tier gated by hosted accounts | **Fully superseded** — primacy by [0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md), the anonymous-local rules by [0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) |
| [0017](../decisions/0017-platform-admin-boundary-reserved-not-built.md) | The Platform Admin boundary is reserved in the model but not built in v1 | Accepted |
| [0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) | Phase D's four-location nav (Inbox / Activity / Agents / Settings) supersedes `dashboard-spec.md`'s per-persona rendering | Accepted (supersedes a consequence of 0003) |
| [0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) | Alembic owns the schema for both SQLite and Postgres; `init_db` stops authoring DDL | Accepted |
| [0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) | The web session is an HttpOnly cookie; the IDE uses a revocable bearer PAT | Accepted |
| [0021](../decisions/0021-retire-server-rendered-ui-spa-only.md) | The server-rendered Jinja2 UI is retired; the SPA is the only frontend | Accepted |
| [0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) | Feature Dossier ratification is persona-gated, narrowing "no roles in v1" for that one flow — the first built slice of the [vision's](../vision/spec-ontology.md) document layer | Accepted |
| [0023](../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md) | The notification digest scheduler is a daemon thread in the existing API process, not a new service | Accepted |
| [0024](../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) | Ticketing webhook intake is the job queue's first automatic submitter | Accepted |
| [0025](../decisions/0025-init-db-serializes-alembic-with-a-process-lock.md) | `init_db` serializes Alembic with an in-process lock, not a boot-time migration step | Accepted |
| [0026](../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md) | The GitHub PR webhook enqueues a job instead of running Change Impact inline | Accepted |
| [0027](../decisions/0027-azure-monitor-opentelemetry-for-hosted-request-telemetry.md) | Azure Monitor OpenTelemetry provides request telemetry for the hosted dashboard | Accepted |
| [0028](../decisions/0028-migrations-run-once-per-process-not-per-connection.md) | Migrations run once per process per database, not on every `get_connection` | Accepted |
| [0029](../decisions/0029-app-sessions-restricted-to-docs-lane.md) | Desktop-app and mobile-app sessions are restricted to the docs lane; the code lane stays local | Accepted |
| [0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) | The hosted web app is the product; the local plugin/CLI is its execution runtime and in-editor reach, offered as team tooling | Accepted (supersedes 0016 on primacy) |
| [0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) | The organization connection is the unit of the product; plugins are org-provisioned and tool-agnostic means, never the product | Accepted |
| [0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) | Every surface — plugin and native skills included — authenticates through the hosted web app; no anonymous local path; all runs report to the hosted backend | Accepted; monitoring API + `app.vyomgrid.com` match as of phase-b/12 (2026-08-29). Native-skill mid-run reporting still tracked as unit P2 |
| [0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) | "The wedge has proven itself" = one org other than the author, connected and running | Accepted (closes #8); **amended same day — a marker, not a brake: sign an org, then build what it needs** |
| [0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) | The Product Architecture Baseline is derived current state maintained by agents, never an authored ideal reference | Accepted (vision-layer; nothing built) |
| [0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) | Only human decisions ratify (agent output is `observed`, never signed); each stakeholder holds a to-decide/decided queue and stays engaged for the feature's lifetime | Accepted (closes #21) |
| [0036](../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md) | Azure, GCP and AWS are all first-class customer deployment targets; the packaging gap closes for all three | Accepted (packaging unbuilt) |
| [0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) | Persona slots are admin-assigned per feature; display open to all; anyone may recommend, one person decides, the decider is recorded | Accepted (**supersedes R3 — RBAC now required**) |
| [0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) | An uncovered persona slot falls back to a paid consultant, then to admin-enabled auto with a SOTA-model recommendation; the admin's delegation is the ratifying human act | Accepted |
| [0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md) | Persona slots are assigned by an org admin (`POST /api/dossiers/{id}/assignments`, reuses `claims_json`, no migration); the self-service claim route is deleted; an org admin may act as tier-1b substitute decider on any dossier gate, unenforced, flagged by inference (`resolved_by` ≠ `assigned_to`) | Accepted; **built** as unit S3 / `phase-b/15` (2026-08-30) |

> ADRs 0039–0049, 0051–0054 are accepted and in `docs/decisions/` but not yet folded into this index table (pre-existing drift). 0052: runtime distribution is a private, org-scoped plugin marketplace + a pinned-Git-ref `agent-platform` install (unit R2). 0053: admin-enabled persona auto-coverage is a standing delegation (ADR 0038 tier 3). 0054: a connected org is granted read access to the platform monorepo so the R2 install resolves (amends 0052 §1).

## How these group

- **0001, 0003, 0012, 0013, 0018, 0022** — the HITL model: dashboard-first, persona-routed, extended to
  the hosted path and to rejection. Operationalized in
  [../product/hitl-decision-model.md](../product/hitl-decision-model.md). 0018 retires
  `dashboard-spec.md`'s per-persona *rendering* (that document is **superseded** — do not implement a
  screen from it) while leaving 0003's routing decision standing; 0022 is the first place the code
  actually enforces a persona.
- **0005, 0006, 0007** — the three seams that keep the system decomposable: provider, determinism,
  storage. 0005 and 0007 are deliberately the same shape.
- **0008, 0011, 0030, 0031, 0032** — how it reaches users, and the arc that inverted. 0008 chose a local
  plugin over a deployment for time-to-first-feedback; 0011 widened that to multi-tool plugins; **0030
  flipped which surface is the product** (hosted web app; plugin is its runtime); **0031 made the
  *organization connection* the unit**, with plugins as tool-agnostic means the product never attaches
  to; **0032 routed all authentication through the hosted app** and ended the anonymous local path.
  Read as one story: coding tools are interchangeable executors, the org account is what is won, and
  every run reports back. 0008's technical content (the deterministic-context split, `agent_core` never
  assuming a Claude Code caller) is untouched — and 0031 makes that last rule load-bearing.
- **0009, 0010** — how it proves what it did and how the codebase graph is generated.
- **0014, 0015, 0016, 0017, 0018, 0020, 0021** — what the human-facing product *is* and where it runs:
  one platform, three surfaces ([Phase D](../roadmap/phase-d-product-surfaces.md), ahead of Phases 2–4),
  hosted but never holding a durable copy of customer code (0015), with the local-first path staying
  independent (0016). 0014 is the delivery vehicle for 0001/0003's HITL model and owned the "no auth on
  the dashboard" debt in [11-risks-and-technical-debt.md](11-risks-and-technical-debt.md) — now closed
  by phase-d/01 and 0020. **0030 makes this group the product**, and 0016 the odd one out: its
  engineering rules survive, its "local is the product" positioning does not.
- **0022, 0034, 0035, 0037, 0038** — the document layer, and who signs it. 0022 is the one slice that is
  built (persona-gated dossier ratification); 0034 says what a baseline is (derived current state, never
  an ideal); **0035 supplies the missing anchor** — only a human decision ratifies, agent output is
  `observed`, each stakeholder holds a lifetime queue. **0037** replaces 0022's self-service claiming with
  admin assignment from the org's people, keeps display open to everyone, and lets anyone recommend while
  one person decides — **built as unit S3 ([0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md), 2026-08-30)**, which also builds the tier-1b admin-substitute-decider path ([0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5). **0038** covers the slot nobody fills — paid consultant, then admin-enabled auto,
  with the admin's up-front delegation as the ratifying human act so 0035 still holds. Read together they
  make staleness definable *and* survivable.
- **0033** — the gate on long-term work: one external org, connected and running. Overriding it needs
  its own ADR, which is the point of having it.
- **0019, 0025, 0028** — how the schema changes and when migrations run.
- **0023, 0024, 0026, 0027** — how work reaches the job queue, and how the hosted process is observed.
- **0002, 0004, 0029** — how this documentation set is organized, and which sessions may write to which
  part of it.

## Retrofitted ADRs

0005–0009 record decisions made before the 2026-08-22 restructure. They were previously narrated
only as dated "decided" banners inside
[../status/current-implementation.md](../status/current-implementation.md) — which meant the
reasoning was real but unfindable, mixed into a status ledger that changes weekly. They are
retrofitted because each one is load-bearing: a future contributor who doesn't know *why* the
`LLMClient` protocol or the deterministic split exists is likely to break it.

The banners in `status/current-implementation.md` remain as the dated build record; the ADRs carry
the reasoning.

## Smaller decisions

Narrower calls that don't warrant a standalone record stay as dated inline banners in
[../status/current-implementation.md](../status/current-implementation.md) and
[../vision/objective.md](../vision/objective.md). A new decision of comparable weight to those above
gets an ADR here using [0000-template.md](../decisions/0000-template.md).

## Decisions still owed

Open questions that will need an ADR once resolved — tracked so their absence is visible:

| Question | Where discussed |
|---|---|
| Do sequential persona gates run in series or parallel? | [../product/approval-model.md](../product/approval-model.md) Q6 |
| Should rejection regenerate a revised artifact? | [../product/approval-model.md](../product/approval-model.md) Q3 |
| Pricing / monetization model | [../vision/open-questions.md](../vision/open-questions.md) #1 |
| Is the Feature Dossier the primary work object, or an onboarding fixture? | [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) scopes it to one flow; nothing says what it becomes |
| Blocking-edge budget and deadlock rule | [../vision/open-questions.md](../vision/open-questions.md) #16 = [../product/approval-model.md](../product/approval-model.md) Q4/Q5 — one answer, not two |
| Is Phase D one phase or a program, and where is the cut line? | [../vision/open-questions.md](../vision/open-questions.md) #20 — its own revisit condition (D1 built) has now passed |
| Does the after-the-code half get a scheduled home? | [../vision/product-vision.md](../vision/product-vision.md) §6.4; nothing on the roadmap owns it |
| Blocking-edge **budget** (how many blocking edges may one section carry?) — **the highest-priority open question**. The *deadlock* half is answered by [ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) | [../vision/open-questions.md](../vision/open-questions.md) #16 = [../product/approval-model.md](../product/approval-model.md) Q4/Q5 |
| Who are the paid consultants, how are they qualified, and how much context must they see? | [ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) § Consequences — interacts with [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) |
| Is the Feature Dossier the primary work object or an onboarding fixture? | [../vision/open-questions.md](../vision/open-questions.md) #22 |
| What does a *development* checkout of this repo run, once `local` auth mode is retired? | [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) § Consequences |
| What does a plugin do when the hosted app is unreachable mid-run (offline / degraded)? | [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) § Consequences — most likely source of a bad first experience |
| Pricing and tiering for an org connection | [../vision/open-questions.md](../vision/open-questions.md) #1 — *what* is sold is settled by [ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md); the price is not |
| Open-source licensing | [../status/current-implementation.md](../status/current-implementation.md) § gap review |
| Which individual agents (if any) get an MCP wrapper | [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) — narrower than "should agents ship as MCP tools," which 0011 already resolved |
