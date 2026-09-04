# 0085. Widening scopes on an active grant demotes it to pending

**Status:** Accepted (decision recorded; nothing built)
**Date:** 2026-09-03
**Unit:** R13 — connector truth & failure taxonomy · spec
[phase-b/31](../constitution/specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) ·
stream `deployment`
**Resolves:** playbook Q4, deferred out-of-scope for R13 by
[ADR 0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md).
**Bound by:** [ADR 0081](0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
— the `active`/`pending` state this decision moves a grant between.

## Context

The panel does not offer scope editing on an existing grant
([connector-experience-playbook.md](../help/connector-experience-playbook.md) §*What the panel
deliberately does not do*), but nothing stops a customer from widening the grant on the cloud side
directly — editing the IAM policy, the GCP service account's roles, or the Azure role assignment
outside our app entirely. Our stored record of what the grant covers can then drift from what it
actually covers, silently, with no signal until something downstream breaks or a security reviewer
notices.

R13 left this out of scope because it does not block R14's delegation-link work. It remains a real
gap in the trust model: a grant validated once at a narrow scope must not be allowed to coast on
that validation forever while its actual permissions change underneath it.

## Decision

**Widening scopes on an `active` grant demotes it to `pending`.** The ceiling stays read-only —
this product never wants more than read access, and a grant that has grown broader than what was
validated has, by definition, not been validated at what it now is. `pending` means what it already
means under ADR 0081: not usable until the next successful validate re-confirms it.

This is a **demotion on detection, not a block on the customer's side.** We do not — and cannot —
stop a customer from changing their own IAM policy. What we control is our own classification of
the grant, and that classification must not overstate what we have actually checked.

**No new privilege is ever inferred from a wider scope.** Re-validation only confirms the read
surface we already expect; it is not an opportunity to adopt a broader trust tier just because the
customer happened to grant more than we asked for. Over-privilege on re-check follows the existing
warn-and-continue path ([phase-b/31](../constitution/specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md)
§5, VD5(d)) — noted, not rewarded.

**Detection is at next validate, not live.** There is no push signal from a customer's cloud when
they change a policy. The demotion fires the next time our validate path runs against that grant and
observes a scope set wider than the one last recorded — scheduled re-validation, a customer-initiated
re-check, or the next enrichment call that happens to touch it. A grant can therefore run for a
window on stale-but-narrower-than-actual permissions between an out-of-band widen and the next
validate; this is accepted, not solved, the same way ADR 0039 accepts unenforced staleness elsewhere
in this system.

This does not reopen scope editing in our UI (still out of scope, ADR 0082) — it is purely about
what our stored classification does when the cloud-side truth moves out from under it.

## Consequences

- The validation evidence row (ADR 0081 VD1, one current truth per grant) needs a comparison step:
  new observed scopes vs. last-recorded scopes, on every validate — not just pass/fail against the
  expected set.
- A demoted grant re-enters the `pending` flow the customer already knows from first connect —
  no new state, no new UI surface.
- This is unbuilt. It lands as a task inside whichever future work picks up R13's deferred scope
  work — this ADR gives that work its answer, so it does not re-litigate the question then.

## Alternatives considered

- **Leave the classification as-is until the next explicit validation the customer requests.**
  Cheapest, and it lets a grant's trust tier silently outlive what was actually checked —
  exactly the gap this decision closes.
- **Auto-adopt the wider scope as the new baseline if the wider read still passes.** Rejected: it
  would let a customer's own cloud-side change quietly raise what we consider validated, which
  inverts the ceiling this product holds — we do not want higher access than read, ever, regardless
  of what the customer's IAM happens to allow.
