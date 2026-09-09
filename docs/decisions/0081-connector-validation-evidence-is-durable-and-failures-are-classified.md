# 0081. Connector validation evidence is durable, and every connector failure is classified

**Status:** Accepted — **built** (unit R13, spec phase-b/31; extended by [0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)/[0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md))
**Date:** 2026-09-03
**Unit:** R13 — connector truth & failure taxonomy · spec
[phase-b/31](../constitution/specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) ·
stream `deployment`
**Extends:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§5 (feature-scoped least privilege — this ADR is what makes VD5(d)'s over-privilege warning
*survive*) and [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the credential seam — unchanged).
**Bound by:** [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
— nothing here may become a scheduled re-validation sweep.
**Depended on by:** [ADR 0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md),
[ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md).

## Context

Unit R12 shipped three live, credential-free cloud grants and a *Connect cloud* panel. Building it
produced three findings that the shipped code cannot fix on its own, recorded in
[the connector experience playbook](../help/connector-experience-playbook.md) §6 as its top-ranked
items. All three are the same defect wearing three hats: **the platform throws away, or misattributes,
the evidence about a connection.**

1. **The validate result is not persisted.** `set_org_cloud_grant_validation` writes exactly
   `status`, `last_error` and `last_validated_at`. The `checks`, `warnings` and `write_capable_roles`
   arrays exist only in the one HTTP response. So an over-privileged grant — the case ADR 0078 VD5(d)
   deliberately allows to activate *with a warning* — comes back green after a page reload, with the
   warning nowhere on the screen. The customer sees the single most important message about their own
   security posture exactly once, and only if they happened to be looking. **A warning that does not
   survive a refresh is not a warning.**

2. **Our failures are written onto the customer's grant.** A missing SDK on our side, an unreachable
   STS endpoint, or an unhandled exception in our own process currently persists `status: invalid`.
   This happened on the first live AWS validate against a configuration that was entirely correct.
   The customer is then sent to re-check work that was fine, and the grant row *defames* a correct
   configuration. `pending` and `invalid` are both wrong here: `pending` says "you have not finished",
   `invalid` says "you did it wrong", and the truth is "we could not tell".

3. **Failure cause is prose, and prose is not actionable.** A GCP `403` may be `SERVICE_DISABLED`
   (*"IAM Service Account Credentials API has not been used in project …"*) — a one-command fix that
   is **not a permission problem at all** — or `PERMISSION_DENIED`, which means the script did not
   fully run. They are the same HTTP status and the UI can only tell them apart by regex-matching
   Google's wording. The same shape recurs everywhere: `AlreadyExists` on a CloudFormation stack,
   IAM propagation lag inside the first ~45–90 seconds, a `SERVICE_DISABLED` that must *never* be
   rendered as evidence of least privilege because it looks identical on an over-privileged account.

The over-arching problem is that **the connect flow's most valuable output is diagnostic evidence,
and we treat it as transient chatter.** Every improvement anyone would want next — a better panel, a
delegated handoff, an LLM that repairs a broken connection — needs that evidence to be durable and
typed. Building any of them on today's contract means each one re-derives its own regexes over the
same prose.

## Decision

### 1. Validation evidence is stored, versioned by run, and rendered from storage

The full validation outcome — `checks[]` (each with `check`, `ok`, `checked`, `detail`), `warnings[]`,
`write_capable_roles[]`, the classified failure (§3), the timestamp, and the actor who ran it — is
**persisted against the grant** and returned by the grant read route. The panel renders the stored
outcome, never a value held in component state.

The stored record is the *latest* validation, not a history table. A grant has one current truth; a
full audit log of every validate attempt is deferred, not rejected (§*Explicitly deferred*).

**Consequence that must not be softened:** an `active` grant carrying `write_capable_roles` or an
over-privilege warning renders that warning **on the grant row itself, beside the green badge**, on
every page load, until the customer narrows the grant. It is not filed into a collapsed *warnings*
section (playbook trap 3). The one grant where ADR 0057's read-and-propose guarantee is actually void
is the one grant that must say so loudest.

### 2. `check_failed` — our failures never touch the customer's status

A fourth grant status, `check_failed`, is introduced, and it means exactly one thing:
**the platform could not complete the check, for a reason on the platform's side.**

| Status | Means | Whose problem |
|---|---|---|
| `pending` | the customer has not finished their side | customer's, and they know it |
| `active` | a live exchange and a live read both succeeded | nobody's |
| `invalid` | the customer's cloud rejected us | customer's configuration |
| `check_failed` | **we** could not run the check | ours |

`check_failed` is reachable only from an exception raised inside our own process: a missing optional
SDK, an unreachable endpoint we own, an unhandled error, a serialization failure. Anything the
customer's cloud actually answered — including every `403`, `AccessDenied` and `AlreadyExists` — is
`invalid` or `pending`, never `check_failed`. This settles playbook Q3.

`check_failed` is presented to the customer as *our* problem, in our words, with a retry and without
sending them back to their console. It does **not** clear the previous evidence: a grant that was
`active` yesterday and `check_failed` today still shows yesterday's checks, dated.

`revoked` remains declared and unwritten (playbook §3). This ADR does not change that; a status
nothing sets is still not UI to build against.

### 3. Every failure carries a machine-readable class

Every failed exchange, read, validate or template render resolves to a **typed failure class** before
it reaches any surface. The class — not the provider's prose — is what the API returns, what the UI
keys on, and what [ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)'s
remediation pass dispatches on. The provider's original text is carried alongside, always, and is
never discarded or paraphrased away.

The taxonomy is **connector-generic, not cloud-specific** — it is defined in terms of what went wrong,
so the ticketing, documentation and observability connector families adopt it unchanged:

| Class | Means | The honest next move |
|---|---|---|
| `not_propagated` | the grant is correct but the provider's IAM/ARM plane has not converged | wait and retry; ~45–90s |
| `service_disabled` | an API the *mechanism* needs is off in the customer's project | one enable command, from us |
| `permission_denied` | the provider evaluated our identity and said no | the artifact did not fully run, or the scope was not granted |
| `principal_not_found` | the identity we federate as does not exist yet on their side | the artifact was not run at all |
| `resource_conflict` | a name we chose already exists in their account | ours to resolve — see [ADR 0084](0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) |
| `scope_mismatch` | the grant works but does not cover the scope asked for | re-run a re-rendered artifact |
| `over_privileged` | the grant works and grants more than we asked for | a warning; **never a block** (ADR 0078 VD5(d)) |
| `input_invalid` | a pasted-back value is malformed or internally inconsistent | correctable here, with no provider call |
| `platform_error` | ours (§2) | ours |
| `unclassified` | nothing matched | show the provider's exact text, unedited, and say we do not recognise it |

`unclassified` is a first-class outcome and must remain reachable. A taxonomy that always finds a
class is a taxonomy that lies; when we do not know, the customer is told we do not know and shown
what the provider actually said.

### 4. `checked: false` stays a third state, and is now stored

R12 established that a check may report `checked: false` — *"not verifiable from here, and no role
was widened to make it verifiable"* — and that on a correctly least-privileged grant this is the
**expected** outcome. Because §1 now persists it, that three-state rendering becomes durable rather
than momentary. Green overstates what was checked; red sends admins to fix a non-problem.

The inversion stays worth stating in the product's own copy: on the pinning and least-privilege
checks, **`checked: true` means the role is over-privileged.**

### 5. `SERVICE_DISABLED` is never evidence of least privilege

Because `service_disabled` and `permission_denied` are now distinct classes, any surface that shows a
denial as proof of a security boundary — the evidence panel R14 will build — **must consult the class
and refuse to render `service_disabled` as evidence.** On the live GCP run, Error Reporting returned
`403 SERVICE_DISABLED`, which is byte-identical in effect for an over-privileged account and
therefore proves nothing. Only the Cloud Logging `PERMISSION_DENIED` was proof.

Rendering an inconclusive denial as "look, we cannot read your logs" would be a false security claim
in the customer's own UI. That is the single worst place in the product to make one, and the class
check is what mechanically prevents it.

### 6. Still no scheduled re-validation

Validation runs **on connect and on first use within a run**. Persisting the result makes a nightly
"keep it fresh" sweep look more reasonable in a diff, not less — and it is exactly the poller
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) forbids.
Stored evidence is dated and shown with its date; staleness is surfaced, never chased.

## Consequences

- The grant read route gains stored evidence, so the panel can be stateless with respect to
  validation. R14 and R15 both become possible; neither is possible without this.
- One additive migration on `org_cloud_grants`, plus a fourth value in the status check constraint.
  The status set is a `CheckConstraint` in migration `0031`, so `check_failed` is a schema change on
  both backends, not a string change.
- Existing rows are unaffected: no stored evidence renders exactly as today, which is the honest
  representation of a grant validated before this shipped.
- Every current caller that branches on `status == "invalid"` must be re-read: some of those branches
  meant "the customer's config is wrong" and some meant "something went wrong", and they now diverge.
- The taxonomy is a frozen enum. Adding a class is an ADR-free change; **changing what an existing
  class means is not**, because R15's remediation behaviour and the customer-facing copy both key on it.

## Explicitly deferred — not rejected

- **A validation history table.** One current truth is enough for every surface we are building. A
  per-attempt audit log is a plausible enterprise ask and would be additive.
- **Writing `revoked`.** Still nothing detects customer-side revocation, and detecting it would need
  either a poll (forbidden) or a failed read during real use (which today simply fails). Left alone.
- **Applying the taxonomy to the ticketing, docs and chat connectors.** The classes are defined
  generically so those families can adopt them, but this unit converts only the three cloud grants.

## Alternatives considered

- **Store the raw validate JSON blob and parse it in the SPA.** Cheapest, and it defers the
  classification into the client where three surfaces would each re-implement it — the exact
  regex-over-Google's-prose problem this ADR exists to end.
- **Keep writing `invalid` and explain it in copy.** Rejected: it persists a false statement about the
  customer's configuration into a row that later readers, including R15's LLM pass, will treat as fact.
- **Classify inside the LLM pass instead of deterministically.** Rejected: classification gates a
  security claim (§5). A deterministic, testable classifier must decide whether a denial is evidence;
  the model may explain, never adjudicate.
