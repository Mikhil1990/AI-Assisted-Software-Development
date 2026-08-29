# 0038. An uncovered persona slot falls back to a paid consultant, then to admin-enabled auto

**Status:** Accepted
**Date:** 2026-08-27
**Builds on:** [0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md).
**Partly answers:** [open question #16](../vision/open-questions.md) (deadlock), and adds a second
revenue line to [#1](../vision/open-questions.md).
**Amended by:** [0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) —
the tier order gains a step: assigned human → **admin substitute (1b)** → paid consultant → admin-enabled
auto. The consultant and auto tiers and their accountability reasoning are unchanged.
**Tier 3 implemented by:** [0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
(unit S6) — auto is a standing per-feature delegation in its own table, attributed to the enabling
admin; a background job produces the recommendation and resolves the gate, fail-closed. **Tier 2
(paid consultant) is deferred there with a record** — it is an operational commitment, not a coding
decision.

## Context

[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) keeps stakeholders
attached to a feature for its whole lifecycle and returns stale decisions to them. That is the correct
model and it has an obvious failure mode: **the person is not there.** They left, they are on leave, the
org never had a Security owner, or a decision has gone stale eleven times and nobody is looking.
[product-vision.md §7](../vision/product-vision.md) already names this — *"personas are aspirational;
most teams don't have a named Architect, Security owner, and SRE"* — as one of the five things that
would make the whole model fail.

## Decision

**A persona slot has three tiers of coverage, in order.**

| Tier | Who decides | When it applies |
|---|---|---|
| **1. Assigned human** | An org member the admin assigned ([ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)) | Default, always preferred |
| **2. Paid consultant** | A human **in our organisation**, engaged as a paid consultant, billed to the customer | The org subscribes to the consultant service and a slot is uncovered or a decision has gone stale with no one acting |
| **3. Admin-enabled auto** | A decision made from a SOTA model's recommendation, under a delegation the admin signed | The org has **not** subscribed to consultants, and the admin has explicitly turned that persona to auto for that feature |

- **Auto is opt-in, per persona, per feature.** It is never a default and never global. The admin turns it
  on where they judge that AI can carry that particular decision on that particular feature.
- **The recommendation comes first.** Auto mode produces a SOTA model's recommendation, and that
  recommendation is what the decision is made from — visible, recorded, and reviewable, not an opaque
  outcome.
- **Consultants are a charged service.** Providing a human decision-maker for an uncovered persona is
  billable to the customer organisation.

### The accountability line — how this stays consistent with ADR 0035

[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) says **only human
decisions ratify**, and [product-vision.md §6.3](../vision/product-vision.md) says agent evidence
*"never closes a human's decision. It informs one."* Auto mode appears to break both. It does not, and the
reason must be recorded precisely, because a loose reading would gut the model:

> **The ratifying human in auto mode is the admin, in advance.** Turning a persona to auto for a feature
> **is itself a human decision**, made by a named person, recorded, and revocable. Each auto-decision is
> attributed to that delegation and to the admin who signed it — not to the model. The model produced a
> recommendation; a human decided, ahead of time and in the open, that recommendations of this kind on
> this feature would stand.

Two consequences follow and are binding:

1. **An auto-decision is attributable to a person.** If the sign-off record cannot name the human who
   enabled it, auto mode is not implemented correctly.
2. **Auto-enabled slots are visibly different.** A decision made under delegation must never render as
   though a person considered it individually. Collapsing the two is how a stakeholder graph quietly
   becomes a rubber stamp — and the product's entire claim is that it is not one.

## Rejected alternatives

- **Let the AI ratify directly, as a persona in its own right.** Rejected. It reads as the same feature
  and is not: it removes the accountable human entirely, contradicts ADR 0035 and §6.3, and destroys the
  thing being sold — that a named person is answerable for each decision.
- **Auto on by default, admin opts out.** Rejected: defaults become the system. A model that ships with
  human ratification switched off by default is an automation tool wearing a governance model.
- **Silence becomes consent after N days** (the classic deadlock rule, and one of the shapes #16 names).
  Rejected as the *primary* answer: it converts inattention into approval, which is exactly the failure
  the platform claims to prevent. Consultants and explicit auto-delegation both keep a named human in the
  record; timeout-consent does not.
- **Escalate everything uncovered to the admin personally.** Rejected: it makes the admin the bottleneck
  for every persona no one filled, which is the deadlock in a different seat.

## Consequences

- **[Open question #1](../vision/open-questions.md) gains a second revenue line.** Alongside the org
  connection ([ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)), a
  **paid consultant service** is now part of the commercial model. Pricing, engagement model, and the
  operational question of who these consultants are and how they are qualified all remain open — this
  ADR establishes the line, not the business.
- **[Open question #16](../vision/open-questions.md) is partly answered.** The deadlock question had two
  halves. The *escape hatch* half is answered: an uncovered or stalled slot goes to a consultant or to
  admin-enabled auto, both keeping a named human accountable. The *budget* half — how many blocking edges
  one section may carry — is **still open** and still the highest-priority question in the model.
- **The consultant tier is an operational commitment, not just a feature.** Selling human decisions means
  staffing them, and a consultant deciding on a customer's architecture needs enough context to do it
  responsibly. That is a real constraint on how much context the platform must surface, and it interacts
  with [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) — a consultant may need to
  see more than a per-run cache holds. **Not resolved here; flagged.**
- **Model choice for auto mode goes through the existing seam** —
  [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md)'s `LLMClient` protocol. "SOTA model"
  is a configuration, never a hard-coded vendor.
- Nothing here is built. Tiers 2 and 3 both require ADR 0037's role model first.
