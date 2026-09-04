# R15 · tasks/02 — Redacted external lookup and the shared cache

## ⚠️ Before you start

- `tasks/01` must be done and verified.
- Read [ADR 0083](../../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
  §4 and this spec's [§Review Notes](../spec-plan.md#review-notes) 4, 6, 8, 9.
- **Redaction is the security boundary of this unit.** It is a deterministic function applied at the
  egress boundary, with its own tests, using real identifier shapes taken from the field records —
  **never a prompt instruction telling the model to be careful.** A system prompt is not a boundary.
- The trajectory is intentional: as the cache fills, the lookup path narrows. This is an
  onboarding-time event, not a hot path, so a cache that eventually eliminates most egress is the
  design working, not an optimisation.
- Some deployments will require egress off entirely. The feature must not be load-bearing — with it
  off the flow still works, on `tasks/01`'s KB plus `unclassified`.
- K7: ask before adding tests. The redaction suite is the natural exception to ask about first.

## Steps

1. **The redaction function.** Deterministic, at the boundary, stripping and placeholdering: AWS
   account ids and ARNs, GCP project ids and project numbers, service-account emails, Azure tenant
   and subscription GUIDs, resource-group names, the grant's `audience` and `external_id`, org
   identifiers, and any repository or host name carried in a provider message. Placeholders are
   stable within one call so the text still reads coherently.

2. **Apply it at the only egress point.** One function, one call site. Nothing reaches an external
   service without passing through it — enforced structurally (the egress client takes redacted input
   as its type) rather than by convention.

3. **The lookup.** Consulted only when the KB has no matching signature. The query is built from the
   redacted text plus the class, and its purpose is bounded: recognise a provider failure we have not
   seen and produce a remediation for it.

4. **The shared cache.** Keyed by failure class plus a redacted signature of the failure, stored
   org-wide — not per-org. The second org to hit the same failure gets the answer with **no egress at
   all**. Entries carry when they were learned and from where, so a wrong one can be found and removed.

5. **The per-deployment switch.** One configuration value turns external lookup off. With it off the
   pass answers from the KB and the cache, and returns `unclassified` when neither matches. No
   degraded-mode banner implying the product is broken — it is a supported configuration.

6. **Never cache the unredacted.** The cache stores redacted signatures and generic remediations. A
   cached entry must be safe to serve to a different org, which is the whole point — and is also the
   test that catches an accidental identifier leak into it.

7. Reconcile the doc sections the hook names, plus
   [`map/05-surface-map.md`](../../../../product/map/05-surface-map.md) if a new outbound
   dependency is declared, and `docs/status/connectors.md` with the egress behaviour a security
   reviewer will ask about.

## Evaluation Criteria

1. A redaction test suite over **real identifier shapes** — an AWS 12-digit account id, a full role
   ARN, a GCP project id and a project number, a service-account email, two GUIDs, a resource-group
   name, an `audience`, an `external_id` — asserts none survives into the redacted output. Assert on
   the output string, not on a mock.
2. Every one of the three field records' captured error strings, run through redaction, contains no
   identifier from the original. Show the before/after for at least one per cloud.
3. `grep -rn "<the egress client>" <the pass module>` shows exactly one call site, and its parameter
   type is the redacted structure — an unredacted string cannot be passed without a type error or an
   explicit conversion that itself redacts.
4. `grep -rniE "do not include|don't include|never include|redact" <the prompt text>` — any hit must be
   *in addition to* the deterministic function, never instead of it. Review Note 4.
5. A second lookup for the same class + signature makes **zero** external calls. Assert on a call
   counter across two invocations.
6. A cached entry served to a *different* org contains no identifier from the org that populated it.
   This is the criterion that catches a leak into the cache.
7. With the switch off: no external call is made under any input, the KB still answers a known
   signature, and an unknown one returns `unclassified` with the provider's exact text. Show all three.
8. With the switch off, the connect flow completes normally for a `service_disabled` failure — the
   feature is not load-bearing.
9. Cache entries record learned-at and provenance, and a specific entry can be deleted. Show a delete
   and the subsequent re-lookup.
10. `grep -rniE "schedule|cron|interval|warm|prefetch" <the cache module>` returns nothing — no
    nightly cache warming. ADR 0068 / Review Note 8.
11. `uv run pytest` — count before and after.
12. The log states plainly whether a live external lookup was exercised against a real provider, or
    only against a stub.

## Out of scope for this task

T2 re-render and T3 escalation (`tasks/03`), sending anything unredacted anywhere, per-org caches,
scheduled cache maintenance, classification.
