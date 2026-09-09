# 0032. Every surface authenticates through the hosted web app; there is no anonymous local path

**Status:** Accepted — **the code matches it now** (phase-b/12 cut the hosted app over to Auth0 + the cookie/PAT pair on 2026-08-29; the anonymous local path is retired). The *Consequences* "does not match it yet" discussion and the local-auth-mode notes below are historical.
**Date:** 2026-08-27
**Supersedes:** the remaining half of [0016](0016-local-first-path-stays-independent-of-hosted-accounts.md)
(the anonymous/no-login local path). Resolves ADR
[0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) § *Deliberately not decided*
item 1. Amends [0008](0008-local-first-distribution-via-claude-code-plugin.md) and
[0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md).

## Context

[ADR 0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) made the hosted app the
product but deliberately left the no-login local path alive, flagging its fate as undecided.
[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) then made the
**organization connection** the unit of the product. Those two together make the remaining anonymous path
incoherent: a surface that belongs to an org, executing on that org's behalf, cannot be anonymous.

There was also a long-standing hole this closes.
[Open question #9](../vision/open-questions.md) has tracked since 2026-08-12 that **native plugin skill
runs never reach the run history or approval inbox** — only the `agent-cli` subprocess path does. ADR
0008 named it and accepted it while usage was low; ADR 0030 raised it from an accepted gap to a defect,
because a runtime whose work never reaches the product it serves is broken. It was never fixed because
there was no identity on the native path to attribute a run to.

## Decision

**Authentication happens in the hosted web app, and only there. Every other surface signs in through it.**

- **One identity source.** The hosted web app is the sole login surface. There is no separate plugin
  login, no local-only credential, and no per-tool account.
- **The plugin requires a web-app login.** Installing a plugin or the CLI does not, by itself, grant use.
  The surface obtains its session from the hosted app, and that session carries the org
  ([ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)) — which is how
  access, org scoping, and attribution are all managed with one mechanism instead of three.
- **Native skill runs sign in the same way.** The native, in-session execution path is not exempt. It
  authenticates through the same web session and **reports its runs to the hosted backend**, so every
  run — native, subprocess, CI, or webhook — lands in the same run history and the same approval inbox.
- **Run data always flows to our hosted backend** (Azure — [07-deployment-view.md](../architecture/07-deployment-view.md)).
  There is no local-only mode whose activity stays invisible to the platform.
- **This does not change what we hold.** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
  is untouched and remains binding: execution stays on the customer's machine or CI, and the hosted
  platform still **never keeps a durable at-rest copy of customer source code**. What flows is run
  records, decisions, and the attribution/approval state the product is made of — not the repository.
  Keeping that line sharp is what lets an enterprise security review answer "what leaves our
  boundary?" with a short, true answer.

## Rejected alternatives

- **Keep the no-login local path working alongside a hosted account.** ADR 0016's original position, and
  ADR 0030 kept it alive on purpose. Rejected now: it means maintaining two identity models, two
  attribution stories, and a permanently-invisible execution path — and it directly contradicts making
  the org the unit. It also guarantees open question #9 never closes.
- **Plugin gets its own login / its own credential.** Rejected: a second identity surface to build,
  revoke, audit and support, for no gain — the org already exists in the hosted app, and
  [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) already established the
  revocable-token pattern for a non-browser client.
- **Native runs stay unattributed but still report telemetry.** Rejected: an unattributed run cannot be
  routed to a persona, which is the entire mechanism of
  [ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) and of the
  decision graph the product exists to be.

## Consequences

**The built system does not currently match this decision, and this ADR does not change code.**
`AGENT_MONITORING_AUTH_MODE=local` is the shipped default: no login, every request resolves a
pre-existing default org, dashboard bound to `127.0.0.1`
([02-constraints.md](../architecture/02-constraints.md),
[phase-d/01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)). That
mode is what this ADR retires. Closing the gap needs a code-lane session and, realistically, its own
spec — at minimum:

1. Retire or re-scope `local` auth mode, and decide what a *development* checkout does instead (a
   developer working on this repo still needs to run it; that is a different question from a customer
   running anonymously, and it is not answered here).
2. Give the native skill path a session and a run-reporting call — the concrete fix for
   [open question #9](../vision/open-questions.md), which this ADR **decides** but does not build.
3. Decide the offline/degraded story: what a plugin does when the hosted app is unreachable mid-run.
   **Not answered here** and it is the most likely source of a bad first experience — a developer whose
   editor stops working because a network call failed will not forgive it twice.

Other consequences:

- [ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md) is now fully superseded —
  ADR 0030 took its positioning, this takes its remaining engineering rules. Its "every actor field must
  tolerate an anonymous local run" requirement is retired with it, though nullable/optional actor columns
  already in the schema are harmless and need not be migrated away.
- [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md)'s premise that time-to-first-feedback
  is "an install, not a deployment" no longer holds: it is now an install **and** a sign-in. Its technical
  content (the deterministic-context / native-reasoning split) is unaffected.
- [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) becomes the mechanism for *every*
  non-browser surface, not just the IDE — cookie for the web, revocable token for everything else.
- [Open question #9](../vision/open-questions.md) is **decided** (native runs report to the platform) and
  moves from "open judgment call" to "unbuilt work."
- Onboarding ([phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)) is
  now the only front door, for every surface.
