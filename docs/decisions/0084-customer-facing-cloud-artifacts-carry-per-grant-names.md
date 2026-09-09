# 0084. Customer-facing cloud artifacts carry per-grant names, and the AWS template is served by short-lived signed URL

**Status:** Accepted (decision recorded; nothing built)
**Date:** 2026-09-03
**Unit:** R13 — connector truth & failure taxonomy · spec
[phase-b/31](../constitution/specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) ·
stream `deployment`
**Amends:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§2 — the AWS role and stack names it fixed become per-grant. **Does not change** §1, §3, §4, §5, §6 or §7.
**Companion:** [ADR 0081](0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
(`resource_conflict` — the class this decision is designed to make unreachable)
**Bound by:** [ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) — each team is its
own org, which is what makes the collision below likely rather than hypothetical.

## Context

Two decisions about the AWS artifact were left open at the close of R12, and both get much harder
once an external org holds a deployed stack.

**The names are fixed.** `VyomGridFederatedReadRole` and the stack name are constants, so **two orgs
connecting the same AWS account collide** with `AlreadyExists`, and CloudFormation rolls the stack
back with no signal the customer can act on.
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) — each team is its own org, and two
teams sharing infrastructure onboard separately — makes this an expected configuration, not an edge
case. These names live permanently in a third party's account and in the CloudTrail identity shape,
so changing them after customers hold them is close to impossible.

**There is no quick-create link.** Uploading a template file is the worst step in the AWS flow, and a
CloudFormation quick-create URL would be the single biggest improvement to it. It was left undecided
because the template embeds the grant's `audience` — the value the customer's trust policy pins, and
therefore the isolation control — and a permanent public URL would put it in a third party's fetch
logs for as long as the URL exists.

Both are cheap now and near-impossible later, which is the whole reason for deciding them before an
external org connects.

## Decision

### 1. AWS role and stack names are suffixed with the grant's `external_id` prefix

```
VyomGridFederatedReadRole-<first 8 chars of external_id>
```

and the CloudFormation stack name is suffixed the same way.

The `external_id` is already minted per grant and already qualifies the STS session name, so the
CloudTrail identity a customer sees and the role name in their IAM console tell **the same story with
the same identifier**. Two orgs in one AWS account no longer collide. The value is opaque, so no org
name, customer name or internal identifier is written into a third party's account.

**The suffix is derived from the grant, never chosen.** A customer-supplied name was considered and
rejected: it becomes one more thing a non-technical admin can get wrong, and once chosen it must be
stored and echoed correctly in every later instruction, every remediation message and every support
conversation.

The names remain part of the security story, not cosmetics. The role was very nearly shipped as
`VyomGridReadOnlyAccessRole` — which would have put the exact string a security reviewer greps for
into every customer's account, describing a permission set we deliberately do not request. Any future
change to these strings is an ADR, for the same reason.

### 2. `resource_conflict` remains a classified failure anyway

Suffixing makes the collision unreachable for new grants; it does not make it impossible. A customer
may re-run an artifact, or two grants may share a prefix in an account that already holds a
hand-created role of that name. `resource_conflict`
([ADR 0081](0081-connector-validation-evidence-is-durable-and-failures-are-classified.md) §3) stays,
and it stays classified as **ours to resolve** — the customer did nothing wrong when a name we chose
already exists.

### 3. The AWS template is served at a short-lived, single-use signed URL

A CloudFormation quick-create link is offered, backed by a URL that is:

- **signed** — unguessable and tamper-evident, not a sequential or derivable path;
- **short-lived** — it expires within the window a customer is actively using it, so an expired link
  cannot be replayed later from a log or a browser history;
- **single-purpose** — it serves that one grant's template and nothing else, and it is not an
  authenticated session;
- **re-issuable** — an expired link is replaced from the panel without re-minting the grant or its
  audience (which would invalidate a stack the customer already deployed —
  [ADR 0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §1).

The audience is therefore exposed to AWS's fetcher only inside a window the customer opened
deliberately, rather than sitting at a permanently fetchable address. That is the trade being made,
and it is made knowingly: the alternative — upload-from-file only — has a strictly smaller exposure
and a materially worse flow, and the flow is where this product is currently losing.

**Download-and-upload remains available and is never removed.** It is the path a security reviewer
takes to read the template before running it, which
[ADR 0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §4 makes
non-negotiable. Quick-create is an addition, never a replacement.

This settles playbook Q1 and Q2.

## Consequences

- Existing deployed AWS grants keep their unsuffixed names. There is no migration of a customer's
  deployed stack, and there must not be one — we cannot change a resource in their account. The
  renderer therefore emits the suffixed name for new grants while validation continues to accept the
  role ARN the customer actually pasted back, whatever it is called. **The role name is never used as
  a lookup key.**
- `onboarding.md` and `cloud_deployment/README.md` name the role in customer-facing text; both change
  with the renderer.
- The signed-URL path is a new unauthenticated public route serving grant-derived content. It joins
  the two `/.well-known/` routes as the third public surface in this unit, and the spec's Review Notes
  carry its enumeration and expiry properties.
- GCP and Azure need no equivalent change. GCP's artifact is a script the admin runs locally, and
  Azure's is a shell block; neither creates a fixed-name resource that can collide the way a
  CloudFormation stack does.

## Alternatives considered

- **Keep fixed names and just classify the collision.** Cheapest today; the collision stays real and
  becomes unfixable once external orgs hold the roles. Rejected on timing, not on merit.
- **Suffix with a short org identifier.** More readable in the customer's IAM console, and it leaks the
  org's name into a third party's account for no functional gain.
- **A permanent unguessable template URL.** Simplest, and it leaves the isolation control's value at a
  fetchable address indefinitely, including after the customer has finished with it.

## Amendment (2026-09-08) — the GCP claim in the consequences is corrected by ADR 0090

[ADR 0090](0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
§1 corrects this ADR's statement that GCP and Azure need no equivalent per-grant naming: GCP resource
IDs are per-grant too (a fixed ID can collide across orgs), and Azure revocation is org-scoped by
default. AWS keeps the per-grant name suffix decided here.
