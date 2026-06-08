# Backend Constitution

Activate when business logic changes.

## Objective

Clarify runtime behavior, business rules, execution semantics, and implementation constraints.

---

## Ask Only If Needed

### Capability Fit

Determine:

- does similar logic exist?
- exact reuse?
- partial reuse?
- extension point?

Prefer reuse.

---

### Behavior Clarification

Ask:

- what should happen?
- expected inputs?
- expected outputs?
- success criteria?
- invalid input behavior?
- dependency failure behavior?

---

### State Mutation

If state changes:

ask:

- create?
- update?
- delete?
- idempotent mutation?
- compensating action?

---

### Transaction Semantics

If multi-step:

ask:

- atomic?
- partial success acceptable?
- rollback required?

---

### Concurrency

If concurrent execution possible:

ask:

- duplicate requests?
- race conditions?
- locking needed?
- idempotency guarantees?

---

### Performance

If performance-sensitive:

ask:

- latency target?
- throughput expectation?
- hot path?

---

### Security

If access-sensitive:

ask:

- auth boundary?
- tenant isolation?
- privilege constraints?

---

## Stop Criteria

Stop when execution behavior is implementable.