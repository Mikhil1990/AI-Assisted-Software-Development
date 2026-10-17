# 0030. The hosted web app is the product; the local plugin is a support surface

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) ended the no-login local path this ADR keeps. Everything else stands.
**Date:** 2026-08-27
**Supersedes:** [0016](0016-local-first-path-stays-independent-of-hosted-accounts.md) on the question of
which surface is *the product*. Amends the framing of
[0008](0008-local-first-distribution-via-claude-code-plugin.md).

## Context

Three earlier decisions each answered a piece of this and, taken together, stopped agreeing:

- [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md) (2026-08-22) made the Claude Code
  plugin plus `agent-cli` the distribution surface, because for a solo build with no users, an install
  beats a deployment. That was a decision about **time-to-first-feedback**, taken when there was no
  hosted product to compare against.
- [ADR 0014](0014-product-surfaces-as-one-platform-three-surfaces.md) then made the web app "a product
  you sign into."
- [ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md) (2026-08-23) resolved the
  collision by declaring the local path **the product** and the hosted app "an optional layer on top."

Since then the hosted app is where the product actually accumulated. Phase D shipped hosted auth, orgs,
repo connections, the agent registry, actor-chain attribution, the four-location shell, onboarding, and
— decisively — the **Feature Dossier with blocking persona ratification**
([ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)), which is the
first built slice of the thesis in [vision/product-vision.md](../vision/product-vision.md): a graph of
persona-owned decisions. None of that exists locally, and none of it *can*: personas, org membership,
shared approval state, and cross-person routing are meaningless in a single-operator CLI.

The 2026-08-27 vision review named the contradiction directly — the vision says the platform is the
connective substrate for a stakeholder decision graph, while ADR 0016 says the product is a local
single-user plugin. Both cannot be the centre of gravity.

## Decision

**The hosted web app is the product. The local plugin and `agent-cli` are a support surface for it.**

- **Primacy and investment.** Where a capability could live in either place, it is built for the hosted
  app first. Product decisions, roadmap sequencing, and the "what is this thing" answer are all resolved
  in favour of the hosted app.
- **The plugin's job is execution and reach, not identity.** Per
  [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) the hosted app **never executes
  agents on its own compute against a durable clone**. So the local CLI/plugin is not a lesser copy of
  the product — it is the **runtime the product orchestrates**, and the surface that reaches a developer
  inside the editor. That role is permanent, not transitional.
- **The plugin is positioned as team tooling, not as a standalone product.** It is offered to an
  organization alongside the hosted app, as the local half of one platform.
- **This does not retire the no-login local path.** `agent-cli` and the plugin continue to work without
  an account today. What changes is which one the product *is* — not the immediate removal of a working
  path. See *Deliberately not decided* below.

### What survives from ADR 0016

ADR 0016's **engineering** consequences are unaffected and remain binding, because they follow from
ADR 0015 rather than from local primacy:

- Every schema carrying an actor or initiator still has a defined behaviour for the anonymous/local
  case (`initiated_by` nullable FK for hosted, free-text git email for local).
- Agent enable/disable stays hosted-only enforcement; `agent-cli` does not phone home to run.
- Executing an agent still requires the CLI, signed in or not.

What is superseded is only ADR 0016's positioning: *"the local, no-login CLI/plugin ... never becomes
dependent on ... the hosted web app"* framed as the product's defining property, and its characterisation
of the hosted app as "an optional layer on top."

### What changes about ADR 0008

ADR 0008's reasoning was explicitly about time-to-first-feedback for a pre-user build. That reasoning
has expired on its own terms — the hosted app exists and is deployed. ADR 0008's *technical* content
(the deterministic-context + native-reasoning split, `agent_core` never depending on Claude Code being
the caller) is untouched and still binding.

## Rejected alternatives

- **Keep ADR 0016 as written — local is the product, hosted is optional.** Rejected: the thesis the
  product exists to prove is a multi-persona decision graph, and a single-operator local tool cannot
  express one. Continuing to call the local path the product would mean the roadmap's stated centre and
  the vision's stated centre stay permanently misaligned, which is what the 2026-08-27 review found.
- **Retire the local path outright, hosted-only.** Rejected: ADR 0015 forbids the hosted app from
  executing, so removing the local runtime would leave nothing to run agents at all. The plugin is
  load-bearing, not legacy.
- **Local path becomes an explicit free tier of the hosted product.** Rejected *for now* — that is a
  packaging and pricing decision, and pricing is still open
  ([open question #1](../vision/open-questions.md)). Naming a free tier before there is a paid one
  decides monetisation by accident. This ADR settles primacy only.

## Deliberately not decided

Flagged so a later session does not read them as settled by this ADR:

1. **Whether the no-login local path is eventually retired, gated behind an org, or kept indefinitely.**
   This ADR keeps it working. Changing that has a real migration cost and needs its own decision.
2. **Packaging and licensing.** Under consideration, not decided: offering an **organization team
   plugin bundled with a Claude team licence** as the local half of a hosted subscription — i.e. the
   customer's local execution capability is provisioned as part of buying the platform. This is
   recorded as a candidate shape under [open question #1](../vision/open-questions.md) (monetisation),
   not as a commitment; it depends on licence terms this project has not verified.
3. **Whether the plugin becomes a fourth surface** in ADR 0014's model. It does not — ADR 0014's
   2026-08-24 amendment already settled that it stays a separate distribution, and this ADR does not
   reopen it.

## Consequences

- [vision/open-questions.md](../vision/open-questions.md) **#18 is re-answered.** Its 2026-08-23
  resolution ("the local-first plugin remains the product") no longer holds; the entry now points here.
- [vision/product-vision.md](../vision/product-vision.md) §8's "what the platform is" is unchanged in
  substance — it always described a substrate, not a coding tool — but the near-term wedge described in
  §9 is now explicitly a *hosted* wedge with a local runtime, not a local wedge with an optional
  dashboard.
- **Monetisation is now shaped, though still undecided.** The paid thing, if there is one, is the hosted
  platform. [Open question #1](../vision/open-questions.md) narrows accordingly: the GrapeRoot-style
  "open launcher, closed engine" split is a poorer fit than it was, because the engine that matters
  (personas, the decision graph, shared state) is inherently hosted.
- **The "native skill runs are invisible to the dashboard" gap gets worse, and matters more.**
  [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md) already flagged it and
  [open question #9](../vision/open-questions.md) tracks it. If the hosted app is the product and the
  plugin is its runtime, a runtime whose work never reaches the product is a defect, not an accepted
  gap. This ADR does not fix it; it raises its priority.
- **Onboarding is now the front door**, not a convenience — a user's first experience is signing in,
  not installing. [phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)
  is more load-bearing than its phase position suggests.
- Phase sequencing is **not** changed by this ADR. The phases are being re-arranged separately
  (2026-08-27, user); this decision is an input to that, not a substitute for it.
