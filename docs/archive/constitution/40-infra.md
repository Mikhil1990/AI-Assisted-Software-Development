# Infrastructure Constitution

Activate when operational/runtime concerns are involved.

## Objective

Clarify deployability, runtime behavior, reliability, and operational risk.

---

## Runtime

Ask if needed:

- existing runtime?
- resource constraints?
- new dependencies?

---

## Execution Model

Clarify:

- synchronous
- background worker
- scheduled task
- event consumer
- batch job

---

## Reliability

Ask:

- retries?
- timeout?
- circuit breaker?
- fallback?

---

## Async Systems

If async:

ask:

- queue?
- ordering?
- deduplication?
- DLQ?
- retry policy?

---

## Observability

Clarify:

- logs?
- metrics?
- tracing?
- audit events?

---

## Deployment

If relevant:

ask:

- deployment sequencing?
- migration ordering?
- rollout strategy?

---

## Security

Ask:

- secrets?
- IAM?
- network boundaries?

---

## Cost

If scale-sensitive:

ask:

- burst traffic?
- budget constraints?