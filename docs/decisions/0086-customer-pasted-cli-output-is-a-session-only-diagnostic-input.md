# 0086. Customer-pasted CLI output is a session-only diagnostic input, never stored

**Status:** Accepted (decision recorded; nothing built)
**Date:** 2026-09-03
**Unit:** R15 — the connector remediation pass · spec
[phase-b/33](../constitution/specs/phase-b/33-connector-remediation-pass/spec-plan.md) ·
stream `deployment`
**Amends:** [ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
§2 — widens the pass's closed input set to include one new, optional, customer-supplied field.
Does not change §1 (the three tiers), §3 (model explains, deterministic code adjudicates), §5
(escalation gate), or the never-writes boundary.
**Bound by:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
— we hold no customer credential; this decision must not become a side door for one to reach us.

## Context

T1 ("Guide") gives the customer the exact command to run in their own console, then a retry that
re-validates by reading their cloud ourselves ([ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
§1, confirmed against [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
— the retry is read-only, we never trust the customer's word for it).

That retry can fail for a reason our own read-only check cannot see: the customer's local run itself
produced an error — a typo in a pasted value, a CLI version mismatch, a permission error our
subsequent read wouldn't reproduce the same way. Right now the customer's only recourse is to
describe that failure to a human, in prose, outside the product.

The fix is to let the customer paste the raw output of what they ran locally into the panel, and feed
it to the same input-gated remediation pass as one more diagnostic input — not as a replacement for
our own read-only retry, alongside it.

## Decision

**An optional free-text field accepts the customer's local CLI output, held in memory for the
duration of that remediation session only, and never written to durable storage.**

1. **Never persisted.** The pasted text is not written to the database, not logged, and not included
   in any audit or evidence row. It exists only as an in-memory value for the pass invocation(s) that
   happen while the session is open. When the session ends, it is gone — there is nothing to delete,
   because nothing was written.
2. **May be reused within the session, never beyond it.** The pass may need a value out of the
   pasted output more than once in one sitting — for example, pulling a role ARN or resource ID out
   of a paste to fill a value needed for our own read-only re-validate GET, without asking the
   customer to paste it twice. That reuse is scoped to the same session's in-memory state; it is
   never carried into a later session, a different grant, or any stored record.
3. **Treated as data, never as instructions.** The paste reaches the model as untrusted diagnostic
   text, the same discipline every other untrusted input gets in this codebase. It can inform the
   model's explanation; it cannot alter what the pass is allowed to do — the three-tier ceiling from
   ADR 0083 §1 is unchanged, and pasted text cannot unlock a fourth tier or a write.
4. **Scrubbed of obvious secret-shaped strings before it reaches the model.** A basic pattern filter
   (access-key shapes, bearer tokens, private-key blocks) redacts before the pass ever sees the text.
   This is a courtesy floor, not a guarantee — the customer is still told, in the UI copy next to the
   field, not to paste output containing credentials.
5. **Still no execution, still no write.** This field is text in, explanation out. It does not grant
   the pass a new capability to run anything, read anything beyond what its existing read-only grant
   already covers, or write to the customer's cloud or ours. It is strictly an additional context
   input to the same bounded pass ADR 0083 already defines.

## Consequences

- The remediation pass's input set (ADR 0083 §2) gains one new optional field: `customer_pasted_output:
  str | None`, in-memory only, no schema, no migration.
- No new durable state, no new evidence row, no new audit trail — by design. A support conversation
  that needs to see what a customer pasted must ask them to paste it again; this is the deliberate
  cost of not storing it.
- The redaction filter needs its own small test surface (a fixed set of secret-shaped patterns), but
  it is a courtesy, not a security boundary — the field's copy carries the actual boundary.
- This is unbuilt. It lands as a task inside R15 (phase-b/33) if that unit's task files are still open
  when this is picked up, or as a follow-on task if R15 has already closed by then.

## Alternatives considered

- **Store the paste as part of the validation evidence row.** Rejected: turns a customer's local
  terminal output — which may contain values they did not mean to keep anywhere — into a permanent
  record, for a diagnostic aid that only needs to exist for one sitting.
- **Reject any paste containing a secret-shaped string outright, rather than redacting.** More
  defensible, and it means a customer who pastes one bad line loses the whole diagnostic aid over a
  string we could have simply stripped. Redact-and-continue was chosen as the better trade for a
  best-effort courtesy floor.
- **No paste-back at all; keep diagnosis to our own read-only retry.** Simplest, and it leaves the
  gap this decision closes: a local-run failure our own read cannot see.
