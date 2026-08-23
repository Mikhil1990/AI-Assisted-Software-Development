# Phase D — Blocking Decisions Register

**Written 2026-08-23. Roots answered 2026-08-23** (same day, later session). Every
[Phase D](../../../roadmap/phase-d-product-surfaces.md) spec ends at a **Decisions Required Before
Implementation** section, per [`99-execution-enforcement.md`](../../99-execution-enforcement.md):
*"For ambiguous requests: respond with questions. Not code."* There were **53** such decisions across
nine specs.

This page exists because **they are not 53 independent questions.** Roughly a third are the same
question asked from different specs, and answering the nine *root* questions below collapses about
half the register. It is a worksheet, not a spec — the authoritative wording of each decision stays
in its own spec plan, and this page never overrides one.

**All nine root decisions (R1–R9) are now answered** — see the table below for what was decided and
where it's recorded. Of the 53 original decisions: **20 are resolved** (recorded as Verified Decisions
in their spec plans, or as ADRs 0015–0020), and the remaining ~33 are genuinely local to a spec
(session-as-entity, live transport, mid-run feedback, etc.) and get answered when that spec is
scheduled.

**Spec 01 has no open decisions left.** A follow-up pass on 2026-08-23 closed its last register item
(D3, org creation model) *and* the five implementation gaps the answered roots had left underspecified
— the Alembic adoption plan, the OIDC session/token form, the hosted-vs-local mode switch, the
default-deny mechanism, and the `repo_connections` / `platform_roles` schema. Two of those became
[ADR 0019](../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) and
[ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md); the rest are
Verified Decisions D9–D11 in [01](01-accounts-orgs-and-repo-connections/spec-plan.md). Its three
`tasks/` files were rewritten against the resolved text. **Spec 01 is buildable; 02–09 are not.**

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
| **R3** | **Are roles in v1, or does "anyone in the org" stand?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D6 · [02](02-agent-registry-and-capability-card/spec-plan.md) D2 · [04](04-workspace-shell-and-navigation/spec-plan.md) D2 · [05](05-command-center-fleet-view/spec-plan.md) D5 · [08](08-notification-and-async-approval/spec-plan.md) D5 | **No roles in v1** — anyone in the org has full access. Recorded per-spec as Verified Decisions (see each spec's D2/D5/D6 as applicable) |
| **R4** | **Which identity provider?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D1 · [07](07-vscode-surface-parity/spec-plan.md) D1 · [08](08-notification-and-async-approval/spec-plan.md) D3 | **Generic OIDC** from day one (authorization code + PKCE). Repo connection (GitHub/GitLab/Bitbucket OAuth) is a separate flow layered on top. Recorded as [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D1. **[ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) then decided the *session* half** — HttpOnly cookie for the browser, revocable bearer PAT for non-browser clients — which closes [07](07-vscode-surface-parity/spec-plan.md) D1 and gives [08](08-notification-and-async-approval/spec-plan.md) D3 its precondition |
| **R5** | **Is an org the same thing as a `tenant_id`?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D8 | **Yes — `orgs.id` is `tenant_id`**, one identifier everywhere |
| **R6** | **Does a migration framework arrive now?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D4 | **Yes — Alembic**, one revision history for both backends, `init_db` retired as a DDL author, existing databases stamped at a baseline revision. [ADR 0019](../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) |
| **R7** | **Is the Platform Admin boundary built or deferred?** | [01](01-accounts-orgs-and-repo-connections/spec-plan.md) D7 | **Deferred, but reserved** — no `/platform/*` built now; schema must model platform access separately from org membership so it's additive later. [ADR 0017](../../../decisions/0017-platform-admin-boundary-reserved-not-built.md) |
| **R8** | **Which navigation model wins?** | [04](04-workspace-shell-and-navigation/spec-plan.md) D5, D6, D7 · [05](05-command-center-fleet-view/spec-plan.md) D4 | **Phase D's four-location model wins.** [dashboard-spec.md](../../../product/dashboard-spec.md)'s routes and per-persona rendering are superseded; [ADR 0003](../../../decisions/0003-persona-based-approval-routing.md)'s approval-*routing* decision stands, its rendering consequence doesn't. [ADR 0018](../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) |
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
| [02 — Agent Registry](02-agent-registry-and-capability-card/spec-plan.md) | D1 derived vs. authored card · D4 which agents appear (`agent_core/agents/` vs. the six in [ADR 0002](../../../decisions/0002-six-agent-loop-as-current-architecture.md)) · D5 is model/provider user-visible |
| [03 — Actor Chain](03-actor-chain-and-attribution/spec-plan.md) | D2 attribution in public PR comments · D3 chain depth (run→agent vs. run→agent→tool) · D4 re-attribution on resume |
| [04 — Workspace Shell](04-workspace-shell-and-navigation/spec-plan.md) | D3 is `session` a first-class entity now · D4 org switcher vs. org-per-URL |
| [05 — Command Center](05-command-center-fleet-view/spec-plan.md) | D2 live transport (SSE / WebSocket / polling) · D3 mid-run feedback in v1 |
| [06 — Onboarding](06-onboarding-and-first-run/spec-plan.md) | D2 exact server-side map-generation mechanism (informed by D1, not fully closed) · D3 are product rules required to finish · D4 in-product demo repo · D5 what the guided first run is · D6 staleness/re-index policy |
| [07 — VS Code Parity](07-vscode-surface-parity/spec-plan.md) | D1 **resolved** — the IDE holds a revocable bearer PAT ([ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)); only the *acquisition ergonomics* (paste vs. device code vs. VS Code auth provider) stay open, and they block nothing · D4 tree view vs. webview for the inbox · D5 does the Claude Code plugin become a fourth surface ([ADR 0014](../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) leaves this open; [vision #18](../../../vision/open-questions.md)) |
| [08 — Notifications](08-notification-and-async-approval/spec-plan.md) | D1 approve-from-notification in v1 · D2 which channels ship first · D3 exact per-channel identity-linking flow (its precondition is now settled — a channel can be linked to a server-issued PAT, [ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md); which channels and which flow stay open) · D4 default frequency · D6 action links in PR comments |
| [09 — Session Memory](09-session-and-org-context-memory/spec-plan.md) | D1 session boundary · D2 where a digest lives · D3 is human review required before a digest feeds later runs · D4 source of ownership context · D5 which agents consume digests · D6 retention |

---

## Sequencing note

D1 (specs 01–03) is the only group where every root is a hard prerequisite. D2 and D3 can be
re-scoped or cut without invalidating D1 — see [vision open question #20](../../../vision/open-questions.md)
("is Phase D one phase or a program?"), which is unanswered and is the reason no cut line is drawn
here.

Only [01](01-accounts-orgs-and-repo-connections/tasks/) has `tasks/` files, and they were rewritten
on 2026-08-23 against the resolved decisions. The other eight get theirs when they are scheduled, and
**not before their own decisions are answered** — the roots no longer block them, but task files
written over open spec-local decisions still encode guesses.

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
