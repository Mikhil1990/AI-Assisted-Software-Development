# 0072. A6 ships no inbound receiver; the first live alert route is A2, customer-driven

**Status:** Accepted
**Date:** 2026-09-01

## Context

[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) settled
that observability is a connector family (unit **A6**), push-triggered and pull-enriched, and
named its two consumers — phase-3/03 (unit **A2**, the inbound alert route) and phase-3/04 (unit
**A3**, the digest) — but deliberately left one question to A6's own Mode A: *"A6's Mode A settles
whether the first alert route ships with it or with A2."*

phase-3/03's spec plan already reads as though this is answered: its scope line says *"this spec is
unit A2 — the inbound alert route only... A6 does not wait on it,"* and the unit catalog lists A2 as
customer-driven, started only when a customer needs it — unlike A6, which
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) authorized
as a speculative build with no such gate. Leaving the actual boundary implicit — spread across one
ADR's forward reference and another spec's prose — is how phase-3/04's own connector gap went
unowned for as long as it did before ADR 0068 closed it. This ADR closes it explicitly instead of
leaving A6's Mode A session to infer it.

## Decision

**A6 ships no inbound webhook receiver, HTTP route, or handler of any kind.** A6's surface is
exactly: the frozen dispatch entry point, the per-provider adapters, the normalized types in
`base.py`, and their fixture tests. Every A6 adapter is exercised by direct calls
(`query_observability(provider, ...)` for an enrichment query) and by unit tests against recorded
fixtures — never by a live inbound request in this unit's own test suite or acceptance criteria.

The first live inbound alert route is **unit A2** (spec phase-3/03), and it remains what that spec
already says: customer-driven, started only when a customer needs it, not gated on A6, and not
started by this decision. A6 is buildable and mergeable with zero receivers in existence, and its
done-condition never requires one.

**Rejected: A6 ships one generic receiver as a pull-forward.** A minimal shared webhook handler
(signature verification → enqueue payload-only, the [ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
shape) now would get ahead of a spec explicitly deferred until a customer needs it, and would
duplicate work phase-3/03's own Implementation Plan already scopes as its step 4 (receiver with
signature validation). Building it under A6 either leaves it unused until a customer arrives — the
same speculative-build risk ADR 0068 accepted for the adapters, but taken twice — or invites A2's
Mode A to inherit code written before its own decisions (which provider, which filter rule, which
enqueue action) are settled.

## Consequences

- **Easier.** A6 has a clean, cheap done-condition: adapters + normalized types + fixture tests
  green. Nothing about it depends on a webhook endpoint existing, a signed org, or a real alert
  ever arriving.
- **A2 is unblocked to start independently, whenever a customer needs it.** When it does, it reads
  A6's `base.py` and calls `query_observability` from inside its own enqueue-then-enrich worker
  step — A6's adapters are written to be called that way already (a bounded enrichment query for
  one incident, not a full sweep).
- **Nothing in this repo can receive a live alert until A2 ships.** That is the deferred state
  phase-3/03 already documents; this ADR does not change it, it only removes the ambiguity about
  whether A6 would quietly change it first.
