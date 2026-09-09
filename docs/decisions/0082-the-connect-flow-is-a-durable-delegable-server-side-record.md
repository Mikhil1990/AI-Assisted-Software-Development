# 0082. The connect flow is a durable, delegable server-side record — not a wizard

**Status:** Accepted — **built** (unit R14, spec phase-b/32; [0085](0085-widening-scopes-on-an-active-grant-demotes-it-to-pending.md) resolves its deferred Q4)
**Date:** 2026-09-03
**Unit:** R14 — the guided connect experience · spec
[phase-b/32](../constitution/specs/phase-b/32-guided-connect-experience/spec-plan.md) ·
stream `deployment`
**Depends on:** [ADR 0081](0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
(durable evidence and the failure taxonomy this flow renders)
**Bound by:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
(the trust model this flow must not misrepresent) ·
[ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(admin gates configuration) ·
[ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) (all surfaces authenticate
through the hosted app — §3 is a narrow, deliberate exception to its *reach*, not to its *issuer*)

## Context

The *Connect cloud* panel shipped in R12 is correct and honest, and it assumes one person: an org
admin who is also a cloud admin, who works through the flow in a single sitting, and who reads
security prose fluently. That person exists. They are not the median customer.

Two customer shapes break the assumption, and they break it in opposite directions:

- **A startup.** The person who signs up is a founder or a product lead. They have the org admin role
  in our app because they created the org. They frequently *cannot* create an IAM role, and often do
  not know whether they can. Today they discover this four steps in, in a CloudFormation console,
  having already minted a grant.
- **An enterprise.** The person who signs up is a platform or product owner. Cloud access sits with a
  separate infrastructure team, on a different schedule, sometimes under a change ticket. The flow is
  not a session; it is a *hand-off with a wait state*, measured in days.

Both land on the same structural requirement, and the R12 field work already found it independently:
**the flow leaves our app, is completed by a possibly different person, and must come back.** R12
solved half of this by deriving the step from the grant row rather than from component state, so
closing the tab is safe. It did not solve the other half — that the person who returns may not be the
person who left, and may have no account at all.

There is a third failure the panel cannot currently prevent. Re-entering the flow must never re-create
the grant: a second minted audience silently invalidates the artifact the customer already deployed,
and the resulting `permission_denied` looks exactly like a scope problem. R12 got this right by
construction; a redesign that adds a *Start over* button gets it wrong by default.

## Decision

### 1. The grant row is the flow's only state

Restating R12's mechanism as a binding rule, because everything below depends on it and every wizard
framework violates it: **`grantStep()` derives the step from the persisted grant alone.** There is no
wizard progress in component state, no step in the URL, no client-held draft. A step is a *view* of a
row, and a customer resuming from another device, another browser, or another account sees the same
step.

Correspondingly: **an existing grant row is never re-created, and its audience and `external_id` are
minted once and never re-minted.** Re-entry resumes; it does not restart. Abandoning a grant is an
explicit destructive action with the ADR 0078 revocation warning, not a side effect of clicking back.

### 2. A pre-flight readiness declaration, before anything is minted

Before step 1 mints anything, the admin is asked what they can actually do — in plain terms
("can you create IAM roles in this AWS account?"), with *I don't know* as a first-class answer that
routes to §3 rather than to a dead end.

**We cannot verify any of this**, and the copy must say so: we have no access to their cloud at that
moment, by design, and asking is the only instrument we have. This is a routing question, not a
gate — an admin who answers "yes" and turns out to be wrong lands in the ordinary failure path with
[ADR 0081](0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)'s
`principal_not_found` class, which is a better outcome than not asking.

The declaration is stored on the grant, because it is the input that decides whether this org's flow
is a self-serve flow or a delegated one, and R15's remediation pass needs to know which it is before
telling anyone to go and fix something they cannot reach.

### 3. The cloud step is delegable by signed link, to someone with no account

The org admin may hand the cloud step to whoever actually holds cloud access, by generating a
**signed, single-purpose, expiring link**. That link is issued by the hosted app
([ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) — the hosted app remains the
sole issuer of every credential in the system), and it authorizes exactly one capability:

> complete the cloud connection for **this** org and **this** cloud.

It cannot read the org, its repos, its runs, its approvals, its members, or any other grant. It cannot
change scopes — those are baked into the artifact at render time (playbook AWS F9) and widening them
in a delegate's browser would produce a grant that does not match the deployed role. It cannot delete
the grant. It expires, it is revocable by the inviting admin at any time, and every action taken under
it is attributed to the link, not to the admin who issued it.

**Why not simply invite them as an org member.** That was the safer-looking option and it is the wrong
one. It puts a full signup plus an admin-role grant in front of a five-minute task, and it leaves a
contractor or a neighbouring team's SRE holding standing access to an org's approvals and runs long
after they pasted back an ARN. A capability that is narrower than an account is *more* conservative
than an account, not less — provided it is genuinely narrow, which is why the capability list above is
exhaustive and closed.

The inviting admin sees the wait state on the grant row — who it was sent to, when, whether it has
been opened — because a hand-off you cannot observe is indistinguishable from a hand-off that was
ignored, and that ambiguity is most of what makes enterprise onboarding stall.

### 4. Plain language is the default; the exact artifact is always one click away

Every step leads with the outcome in the customer's terms — *"we will be able to read the names and
configuration of your resources, and nothing else"* — and keeps the CloudFormation JSON, the `gcloud`
script and the `az` block behind an always-present **show me exactly what this runs**.

This is not a styling preference; it is what lets one screen serve both a founder and a security
reviewer, and the reviewer's affordance is the non-negotiable half. **The customer must always be
able to read what they are about to run, before they run it, without asking us.** Any convenience
that removes that — a console deep link that executes rather than displays, a "just click here"
path with no visible artifact — is rejected on those grounds (this settles playbook Q7).

### 5. The panel shows what the grant cannot do, from stored evidence only

The evidence panel — the negative control, the strongest thing we have — renders from
[ADR 0081](0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)'s stored,
classified evidence and from nothing else. Per ADR 0081 §5 it renders a denial as evidence **only**
when the class is `permission_denied`; a `service_disabled` denial is shown as inconclusive, in those
words.

The audit trail is surfaced alongside it, per cloud, because a customer who can verify us in *their*
own logs does not have to trust our copy: CloudTrail's assumed-role identity on AWS, Cloud Audit Logs
on GCP, the Activity Log on Azure. `onboarding.md` §5 already documents all three; the panel points
at them.

### 6. The three clouds stay asymmetric

Every difference in the playbook §4 table is load-bearing and none of them may be smoothed into a
uniform three-column layout:

- Azure has **no** audience and **no** `external_id`, has no browser step and no consent link, and
  collects three values *before* rendering. It needs different copy, not a blank field or a disabled
  control.
- `pipeline_read` is **AWS-only, permanently** — rendered on AWS and rendered as *nothing* elsewhere,
  not as a disabled checkbox promising a capability that will never exist.
- Check names differ per cloud; layout and copy iterate the array and never assume a fixed set.

A uniform wizard across three non-uniform grants produces a screen that is wrong on at least two of
them.

## Consequences

- A new signed-capability path exists that is not an org session. It is the first such path in the
  product, and its scope must be enforced server-side on every route it can reach, not by hiding
  controls. This is the main new security surface in the unit and the spec's Review Notes carry it.
- Pre-flight answers are self-reported and may be wrong. The flow must degrade into the ordinary
  failure path rather than trusting the declaration as fact.
- The panel becomes materially larger. `Settings.tsx` is already ~1,974 lines; the connect experience
  moves out of it into its own module rather than growing it further.
- `docs/help/onboarding.md` is customer-facing and its per-cloud sections are generated from the
  renderers. Any change here changes it too — an over-privileged help page on a least-privilege
  product has already bitten this repo twice.

## Explicitly deferred — not rejected

- **Scope changes on an active grant** (playbook Q4/F9). The panel still does not offer them. Whatever
  eventually does must make clear the deployed role does not change until the artifact is re-run, and
  should demote the grant to `pending`. Out of scope here; the pre-flight and delegation work does not
  depend on it.
- **Cloud Shell / console deep links** (playbook Q7) — rejected for now under §4, revisitable if a link
  can display the artifact before running it.
- **Generalising the flow to the ticketing, docs and observability connectors.** The delegation
  mechanism and the pre-flight pattern are specified connector-generically so they can be adopted; only
  the three cloud grants are converted here.

## Alternatives considered

- **A conventional multi-step wizard with client-held state.** Rejected: it strands every customer who
  closes the tab between deploying a stack and pasting back an ARN, which is the *normal* case.
- **Requiring the delegate to become an org member.** Rejected in §3 — see the reasoning there.
- **Simplifying by hiding the artifacts.** Rejected in §4. The security reviewer is a customer too, and
  the flow that hides what it runs cannot be adopted by an enterprise at all.
