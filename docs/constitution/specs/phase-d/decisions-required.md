# Phase D — Blocking Decisions Register

**Written 2026-08-23. Roots answered 2026-08-23** (same day, later session). Every
[Phase D](../../../archive/roadmap/phase-d-product-surfaces.md) spec ends at a **Decisions Required Before
Implementation** section, per [`99-execution-enforcement.md`](../../99-execution-enforcement.md):
*"For ambiguous requests: respond with questions. Not code."* There were **53** such decisions across
nine specs.

This page exists because **they are not 53 independent questions.** Roughly a third are the same
question asked from different specs, and answering the nine *root* questions below collapses about
half the register. It is a worksheet, not a spec — the authoritative wording of each decision stays
in its own spec plan, and this page never overrides one.

**Spec 03's remaining decisions were closed 2026-08-23** (D2, D3, D4, plus the D6 naming collision
against `dashboard-spec.md`) — see [status/direction-wedge.md](../../../status/direction-wedge.md)
2026-08-23 for what this unblocks. **Spec 04's remaining decisions were closed the same day** (D1, D3,
D4 — see [ADR 0021](../../../decisions/0021-retire-server-rendered-ui-spa-only.md) for D1). **Specs
01, 02, 03, and 04 are decision-complete; 05–09 are not.**

**All nine root decisions (R1–R9) are now answered** — see the table below for what was decided and
where it's recorded. Of the 53 original decisions: **31 are resolved** (recorded as Verified Decisions
in their spec plans, or as ADRs 0015–0021), and the remaining ~22 are genuinely local to a spec
(live transport, mid-run feedback, session boundary, etc.) and get answered when that spec is
scheduled.

**Spec 06's decisions were closed 2026-08-23** (D2–D6; D1 was already resolved). D5 required a new
ADR — [0022](../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
— narrowing root decision **R3** ("no roles in v1") for the Feature Dossier ratification flow
specifically; R3's answer stands unchanged everywhere else. **Specs 01, 02, 03, 04, and 06 are now
decision-complete; 05, 07, 08, 09 are not.**

**Spec 07's remaining decisions were closed 2026-08-24** (D1's acquisition ergonomics, D4, D5 — D5
required an amendment to [ADR 0014](../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md),
closing [vision open-question #18](../../../vision/open-questions.md)). D2, D3 were already resolved.
One `tasks/01` file written covering Implementation Plan steps 1–3; steps 4–9 (inbox, actioning,
deep links, entry points) are a second task file, written when that session starts. **Specs 01, 02,
03, 04, 06, and 07 are now decision-complete; 05, 08, 09 are not.**

**Spec 08's decisions were closed 2026-08-24** (D1, D2, D3, D4, D6; D5 was already resolved
2026-08-23). D1 resolved to *notify-and-link only for v1* — no actionable Slack app or signed
callbacks — which simplified D3 down to "the account's OIDC-verified email is the authenticated
link," since D2 resolved to email shipping first with real per-user routing while Slack stays its
existing unrouted single-webhook broadcast. **Specs 01, 02, 03, 04, 06, 07, and 08 are now
decision-complete; 05, 09 are not.**

**Spec 09's decisions were closed 2026-08-24** (D1–D6, all six). D1 resolved to *explicit
open/close by the user*, matching the `POST /api/sessions/{id}/close` already sketched in the
spec's own API Contract. D2 resolved to *platform-side storage, projected into a second doc root*
`build_index()` walks — not a commit into the customer's repo, which would need a write path this
system doesn't have and conflicts with [ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)'s
read-only, evicted cache. D3 resolved to *optional review with an unreviewed marker*, avoiding a
second mandatory gate on top of the existing pre-apply patch gate. D4 resolved to *drop scope item
7* (ownership/dependency context) — no CODEOWNERS or service-catalog integration exists anywhere
in this codebase to back it. D5 resolved to *Product Understanding only*, the established
context-loader seam. D6 resolved to *expire after N months*, since no conflict-detection mechanism
exists to support "supersede on conflict." No new ADR was needed — all six are spec-local,
recorded as Verified Decisions D1–D6 in the spec plan directly. `tasks/01` (session entity +
lifecycle, digest writer, bridge indexing) and `tasks/02` (retrieval into Product Understanding,
session/file-context UI, review/correct-digest flow) were written in the same session, and
**`tasks/01` was implemented and verified in the same session** — see
[phase-d-implementation-log.md](../../../status/phase-d-implementation-log.md)'s dated entry.
**Specs 01, 02, 03, 04, 06, 07, 08, and 09 are now decision-complete; only 05 is not.**

**Spec 05's remaining decisions were closed 2026-08-24** (D2, D3 — D1, D4, D5 were already resolved
2026-08-23). D2 resolved to **SSE** — no WebSocket infrastructure exists anywhere in this codebase
today (confirmed by search), and every write in this spec (enqueue/pause/resume/cancel) already goes
through a POST to the existing job endpoints, so a one-way server→client stream is the smallest real
answer, not a compromise. D3 resolved to **defer** mid-run feedback entirely — no agent in this
codebase polls for input mid-execution (every agent is a batch process over `ContextBus`), so
shipping it would mean changing every agent's execution loop, not adding a UI feature; the terminal
approve/reject gate stays the only feedback channel. Both are spec-local (implementation-shape), no
new ADR needed, recorded as Verified Decisions D2/D3 in the spec plan directly. `tasks/01` (unified
status vocabulary, `/api/activity` merged feed, SQL-side filters — Implementation Plan steps 1–3) is
written; steps 4–8 (SSE transport, the fleet view UI, row controls, persisted view state, command
palette) are frontend scope for a second task file, written once `tasks/01` is verified working.
**All nine Phase D specs (01–09) are now decision-complete.**

**Spec 01 has no open decisions left.** A follow-up pass on 2026-08-23 closed its last register item
(D3, org creation model) *and* the five implementation gaps the answered roots had left underspecified
— the Alembic adoption plan, the OIDC session/token form, the hosted-vs-local mode switch, the
default-deny mechanism, and the `repo_connections` / `platform_roles` schema. Two of those became
[ADR 0019](../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) and
[ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md); the rest are
Verified Decisions D9–D11 in [01](01-accounts-orgs-and-repo-connections/spec-plan.md). Its three
`tasks/` files were rewritten against the resolved text. **Spec 01 is buildable; 02–09 are not.**

**The document-layer specs (D2, D3) are outside this register.** [phase-d/11](11-correspondence-edges/spec-plan.md)
(unit D2) and [phase-d/12](12-staleness-propagation/spec-plan.md) (unit D3) were added 2026-08-30 with
their *Decisions Required* tables shipping resolved — no root question, no register row. D2 closed as
VD1–VD7, D3 as VD1–VD8, both with no new ADR (see each spec plan and
[status/direction-wedge.md](../../../status/direction-wedge.md) 2026-08-30). D3's Mode B is blocked on
D2's. This register's counts (31 of 53 across specs 01–09) are unchanged.

**The product-brain spec (D8) is outside this register.** [phase-d/17](17-product-brain-and-block-roster/spec-plan.md)
was added 2026-09-05 with its *Decisions Required* table shipping **empty** — no root question, no
register row. Its decisions are [ADRs 0092–0095](../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
plus VD1–VD23 in the spec plan itself, and it supersedes part of
[phase-d/11](11-correspondence-edges/spec-plan.md) (unit D2). This register's counts (31 of 53 across
specs 01–09) are unchanged.

**The repo-profile spec (D9) is outside this register too.** [phase-d/18](18-repo-profile/spec-plan.md)
was added 2026-09-05, also with an **empty** *Decisions Required* table. Its decisions are
[ADRs 0096–0098](../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
plus VD1–VD23 in the spec plan, on top of the eight user decisions of 2026-09-05. It **supersedes the
write path** of [phase-3/05](../phase-3/05-policy-guardrail-flow/spec-plan.md) `tasks/02` (branch →
commit → push → PR) and **consumes** [ADR 0095](../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)
without re-deciding it. This register's counts (31 of 53 across specs 01–09) are unchanged.

> **For a coding tool:** do not implement from this page. Answer the roots with the user, record the
> answers where the § *Recording answers* section below says, then open the spec plan and follow its
> `Existing System Fit` → `Implementation Plan`.

---

## The nine root decisions — answer these first

Each row is one question that several specs are independently waiting on. The **Asked as** column
lists every place it currently surfaces; answering the root answers all of them.

| R | Root question | Asked as | Answer (2026-08-23) |
|---|---|---|---|
| **R1** | **Does the platform ever hold customer source code?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D2 · [06](06-onboarding-and-first-run/spec-plan.md) D1, D2 · [07](07-vscode-surface-parity/spec-plan.md) D2, D3 · [05](05-command-center-fleet-view/spec-plan.md) D1 | **No.** Hosted UI/orchestration only, never durable server-side execution or a persistent clone. A read-only, per-run/evicted cache (customer-VPC by default, our pods opt-in; Azure/AWS/GCP only) stands in for one. [ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) |
| **R2** | **Does the local, no-login path keep working?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D5 · [02](02-agent-registry-and-capability-card/spec-plan.md) D3 · [03](03-actor-chain-and-attribution/spec-plan.md) D1, D5 · [07](07-vscode-surface-parity/spec-plan.md) D3 | **Yes, fully independent.** The CLI/plugin never depends on accounts/orgs; every identity field must tolerate an anonymous/local actor. [ADR 0016](../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) |
| **R3** | **Are roles in v1, or does "anyone in the org" stand?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D6 · [02](02-agent-registry-and-capability-card/spec-plan.md) D2 · [04](04-workspace-shell-and-navigation/spec-plan.md) D2 · [05](05-command-center-fleet-view/spec-plan.md) D5 · [06](06-onboarding-and-first-run/spec-plan.md) D5 · [08](08-notification-and-async-approval/spec-plan.md) D5 | **No roles in v1** — anyone in the org has full access. Recorded per-spec as Verified Decisions (see each spec's D2/D5/D6 as applicable). **Narrow exception:** [06](06-onboarding-and-first-run/spec-plan.md)'s Feature Dossier ratification flow is persona-gated, per [ADR 0022](../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) — R3 stands everywhere else |
| **R4** | **Which identity provider?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D1 · [07](07-vscode-surface-parity/spec-plan.md) D1 · [08](08-notification-and-async-approval/spec-plan.md) D3 | **Generic OIDC** from day one (authorization code + PKCE). Repo connection (GitHub/GitLab/Bitbucket OAuth) is a separate flow layered on top. Recorded as [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D1. **[ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) then decided the *session* half** — HttpOnly cookie for the browser, revocable bearer PAT for non-browser clients — which closes [07](07-vscode-surface-parity/spec-plan.md) D1 and gives [08](08-notification-and-async-approval/spec-plan.md) D3 its precondition |
| **R5** | **Is an org the same thing as a `tenant_id`?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D8 | **Yes — `orgs.id` is `tenant_id`**, one identifier everywhere |
| **R6** | **Does a migration framework arrive now?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D4 | **Yes — Alembic**, one revision history for both backends, `init_db` retired as a DDL author, existing databases stamped at a baseline revision. [ADR 0019](../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) |
| **R7** | **Is the Platform Admin boundary built or deferred?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D7 | **Deferred, but reserved** — no `/platform/*` built now; schema must model platform access separately from org membership so it's additive later. [ADR 0017](../../../decisions/0017-platform-admin-boundary-reserved-not-built.md) |
| **R8** | **Which navigation model wins?** | [04](04-workspace-shell-and-navigation/spec-plan.md) D5, D6, D7 · [05](05-command-center-fleet-view/spec-plan.md) D4 | **Phase D's four-location model wins.** [dashboard-spec.md](../../../archive/product/dashboard-spec.md)'s routes and per-persona rendering are superseded; [ADR 0003](../../../decisions/0003-persona-based-approval-routing.md)'s approval-*routing* decision stands, its rendering consequence doesn't. [ADR 0018](../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) |
| **R9** | **Does Phase D make runs flow through the job queue?** | [05](05-command-center-fleet-view/spec-plan.md) D1 | **Yes** — webhook/UI-initiated runs enqueue rather than running synchronously, executing against the R1 cache model |

R1, R2, R7, and R8 changed what the product *is* and each got a new ADR (0015–0018), with an
amendment note added to [ADR 0014](../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)
and, for R8, to [ADR 0003](../../../decisions/0003-persona-based-approval-routing.md) as well. R3, R5,
R6, and R9 are implementation-shape and are recorded as Verified Decisions in each affected spec plan
directly. R4 is mostly implementation-shape but is recorded once, in [01](01-accounts-orgs-and-repo-connections/spec-plan.md)
D1, since it's the spec that actually owns login.

[01](01-accounts-orgs-and-repo-connections/spec-plan.md) has **no open decisions left** — D3 was
closed in the follow-up pass described above. See
[status/direction-wedge.md](../../../status/direction-wedge.md) 2026-08-23 for what this unblocks.

---

## What remains per spec after the roots

These are genuinely local — they do not block another spec and can be answered when that spec is
scheduled.

| Spec | Decisions still open after the roots |
|---|---|
| [01 — Accounts & Orgs](01-accounts-orgs-and-repo-connections/spec-plan.md) | **None — decision-complete.** D3 resolved to *auto-create a personal org on first sign-in*; D9–D11 added and resolved in the same pass |
| [02 — Agent Registry](02-agent-registry-and-capability-card/spec-plan.md) | **None — decision-complete.** D1 resolved to *derived, not authored*; D4 resolved to *all 8 modules, not only ADR 0002's six*; D5 resolved to *model/provider visible, read-only* |
| [03 — Actor Chain](03-actor-chain-and-attribution/spec-plan.md) | **None — decision-complete.** D2 resolved to *internal-only, no PR-comment change*; D3 resolved to *run→agent depth only, tool-call level deferred*; D4 resolved to *original initiator kept on resume, resumer captured via `approvals.resolved_by`*; D6 (naming collision) resolved to `resolved_by`, no `persona` column |
| [04 — Workspace Shell](04-workspace-shell-and-navigation/spec-plan.md) | **None — decision-complete.** D1 resolved to *retire the server-rendered pages, SPA only* ([ADR 0021](../../../decisions/0021-retire-server-rendered-ui-spa-only.md)); D3 resolved to *reserve `session` as a first-class entity now*; D4 resolved to *org switcher in the shell*. D2, D5, D6, D7 were already resolved in an earlier pass |
| [05 — Command Center](05-command-center-fleet-view/spec-plan.md) | **None — decision-complete (2026-08-24).** D2 resolved to *SSE*, no WebSocket infrastructure exists anywhere in the codebase and every write in this spec stays a POST; D3 resolved to *defer* mid-run feedback entirely, no agent polls for input mid-execution today. `tasks/01` covers Implementation Plan steps 1–3 |
| [06 — Onboarding](06-onboarding-and-first-run/spec-plan.md) | **None — decision-complete (2026-08-23).** D2 resolved to *isolated per-run `codebase-memory-mcp` instance*; D3 resolved to *optional, visible quality warning*; D4 resolved to *no in-product demo repo*; D5 resolved to *opens a Feature Dossier and runs the six built agents against sections 01/03/12/11/10, closing on Business Stakeholder go/no-go* — this one narrows root decision R3 for the dossier flow only, recorded as [ADR 0022](../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md); D6 resolved to *webhook push + manual, no scheduled cron* |
| [07 — VS Code Parity](07-vscode-surface-parity/spec-plan.md) | **None — decision-complete (2026-08-24).** D1 resolved to *paste-only acquisition for v1* (device-code/auth-provider stay later upgrades); D4 resolved to *webview*, reusing `markdown.ts`; D5 resolved to *stays separate* — the Claude Code plugin does not become a fourth surface, recorded as an amendment to [ADR 0014](../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) and closing [vision #18](../../../vision/open-questions.md). D2, D3 were already resolved in an earlier pass. `tasks/01` covers Implementation Plan steps 1–3 |
| [08 — Notifications](08-notification-and-async-approval/spec-plan.md) | **None — decision-complete (2026-08-24).** D1 resolved to *notify-and-link only for v1*, no actions from the notification; D2 resolved to *email first, real per-user routing*, Slack stays an unchanged broadcast, PR comment gains the ADR 0013 rejection write-back; D3 resolved to *the account's OIDC-verified email is the authenticated link*, no per-channel linking flow needed since only email is routed per-user in v1; D4 resolved to *immediate for approvals, digest for everything else*; D6 resolved to *link to the app only*, no inline action links. D5 was already resolved 2026-08-23 |
| [09 — Session Memory](09-session-and-org-context-memory/spec-plan.md) | **None.** D1–D6 closed 2026-08-24 (D1 *explicit open/close*; D2 *platform-side, second doc root*; D3 *optional review + marker*; D4 *drop scope item 7*; D5 *Product Understanding only*; D6 *expire after N months*). **D7–D10 closed 2026-08-29** (unit P5 Mode A — [ADR 0049](../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)): the built machinery had no trigger, so a session now binds 1:1 to a Feature Dossier (D7, narrows D1), `session_runs` = the dossier's 1–2 runs (D8), the digest is a two-stage write — deterministic at close + input-gated LLM re-draft job (D9), and `AGENT_REPO_ROOT` stays the single-repo seam (D10). `tasks/03` written; Mode B |

---

## Sequencing note

D1 (specs 01–03) is the only group where every root is a hard prerequisite. D2 and D3 can be
re-scoped or cut without invalidating D1 — see [vision open question #20](../../../vision/open-questions.md)
("is Phase D one phase or a program?"), which is unanswered and is the reason no cut line is drawn
here.

All nine specs — [01](01-accounts-orgs-and-repo-connections/tasks/),
[02](02-agent-registry-and-capability-card/tasks/), [03](03-actor-chain-and-attribution/tasks/),
[04](04-workspace-shell-and-navigation/tasks/), [05](05-command-center-fleet-view/tasks/),
[06](06-onboarding-and-first-run/tasks/), [07](07-vscode-surface-parity/tasks/),
[08](08-notification-and-async-approval/tasks/), and [09](09-session-and-org-context-memory/tasks/)
— now have `tasks/` files.

**A note on how the first draft of 01's tasks failed, so the next eight don't repeat it:** they
restated resolved decisions as forks ("either introduce the migration tool that was chosen, or add
the backfill as a one-off script"). Offering a coding model the cheap branch of a decision that was
already made guarantees the cheap branch. A task file must state what was decided, not re-open it.

## Recording answers

An answer is a decision, so it goes where decisions go — not in this file:

- **Roots R1, R2, R7, R8** change what the product is → a new **ADR** in
  [`docs/decisions/`](../../../decisions/), and an amendment note on
  [ADR 0014](../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md).
- **Roots R3–R6, R9** are implementation-shape → strike the row from the spec's *Decisions Required*
  table and restate it as a line in that spec's **Verified Decisions** section (the pattern
  [phase-0/05](../phase-0/05-run-check/spec-plan.md) and [phase-0/06](../phase-0/06-ci-trigger/spec-plan.md)
  already use).
- **Per-spec leftovers** → same, in their own spec.
- Then update this page's counts, and add a dated line to
  [status/direction-wedge.md](../../../status/direction-wedge.md).
