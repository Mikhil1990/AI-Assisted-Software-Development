# 0016. The local, no-login path stays fully independent of the hosted account model

**Status:** **Superseded** — primacy by [0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md), the anonymous-local rules by [0032](0032-all-surfaces-authenticate-through-the-hosted-app.md). Its engineering rules (no agent logic assumes a Claude Code caller) survive
**Date:** 2026-08-23

## Context

[ADR 0014](0014-product-surfaces-as-one-platform-three-surfaces.md) makes the web app "a product you
sign into." [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md) already committed to
local-first distribution via the Claude Code plugin — the *currently shipping* product. Nothing said
how these relate once Phase D's accounts/orgs model exists: does the CLI/plugin start requiring an
account, degrade without one, or stay untouched? This is root question R2 in
[phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md), asked from four
specs ([01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D5,
[02](../constitution/specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md) D3,
[03](../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md) D1 and D5,
[07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D3), and at the vision layer
([vision/open-questions.md](../vision/open-questions.md) #18).

## Decision

**The local, no-login CLI/plugin keeps working exactly as it ships today. It never becomes dependent
on an account, an org, or the hosted web app.** The hosted app is an optional layer on top for teams
that want the fleet view, cross-device approvals, or notifications — not a requirement for the product
to function. Every Phase D identity field must be designed to tolerate an anonymous/local actor rather
than assuming a signed-in `user` row exists.

Concretely, this closes four of the per-spec decisions it was asked as:

- **[01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D5** — yes,
  local mode keeps working with no login (the option that spec already recommended).
- **[02](../constitution/specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md) D3** —
  agent enable/disable is hosted-only enforcement; `agent-cli` does not consult org settings, because
  requiring it to would make local runs depend on reaching the hosted API.
- **[03](../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md) D1** — the actor
  for a local CLI run is git `user.email` when available, falling back to the literal `unknown` —
  informative without requiring an account.
- **[03](../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md) D5** —
  `initiated_by` is a nullable FK to `users` when the run is hosted/signed-in, and a free-text label
  (the D1 value) for local/anonymous runs. A hard FK-only model is ruled out by this ADR — it would
  make every local run either un-attributable or force a fake account.
- **[07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D3** — the CLI stays a
  hard prerequisite for *running* agents (per [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md),
  the hosted app never executes). Signed-in-only features (shared approvals state, fleet view) may
  work without a local install; executing an agent still requires the CLI either way.

### Rejected alternatives

- **Local path becomes the free tier, nudged toward login.** Doesn't break anything immediately but
  starts coupling local usage to hosted-product growth metrics, and is a slow slide toward the
  rejected "local path is being retired" option below. Rejected because nothing about the current
  wedge needs that coupling yet.
- **Local path is being retired in favor of hosted.** Would require explicitly superseding
  [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md), not just amending it, and
  contradicts the currently-shipping product. Not considered seriously.

## Consequences

- Every Phase D schema that carries an actor or initiator (accounts/orgs, actor chain, agent registry)
  must have a defined behavior for the anonymous/local case, not just the signed-in case — this is now
  a required design check for those specs, not an edge case to patch in later.
- [02 Agent Registry](../constitution/specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md)'s
  "disable an agent" feature has no effect on local CLI usage — a hosted admin disabling an agent
  stops it from being invoked through the hosted platform (webhooks, hosted-triggered runs) only.
- [07 VS Code Parity](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md)'s
  "signed-out on-demand check behaves exactly as it does today" success criterion is now a hard
  constraint, not just a nice-to-have.
- Does not decide whether the Claude Code plugin becomes a *fourth* surface alongside web/IDE/notify —
  that remains [07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D5, still open.
- [vision/open-questions.md](../vision/open-questions.md) #18 is resolved by this ADR (the "stays fully
  independent" half); the fourth-surface question inside it stays open.
