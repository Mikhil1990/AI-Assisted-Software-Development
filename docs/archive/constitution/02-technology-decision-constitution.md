# Technology Decision Constitution

## Purpose

Technology choices must emerge from problem constraints, not model preference.

Do not assume technologies before understanding requirements.

---

## Core Principle

Select the simplest technology that satisfies requirements while aligning with existing repository and operational realities.

Novelty is not justification.

---

## Default Bias

Prefer:

- technologies already present in repository
- technologies team can operate
- mature production-ready ecosystems
- low operational complexity
- incremental evolution

Avoid:

- introducing unfamiliar stacks
- speculative technology choices
- architecture chosen for elegance
- framework churn

---

## Decision Questions

Before selecting technologies, determine:

### Runtime Model

What execution model is needed?

- synchronous API
- async worker
- event consumer
- scheduled batch
- streaming
- long-running workflow

---

### Performance Constraints

Clarify:

- latency expectations
- throughput expectations
- burst traffic
- concurrency needs

---

### State Characteristics

Clarify:

- transactional consistency?
- high write throughput?
- analytical workload?
- cache-heavy?
- object storage need?

---

### Operational Constraints

Clarify:

- deployment environment
- infra ownership maturity
- observability expectations
- support model

---

### Team Constraints

Clarify:

- existing team familiarity
- maintainability expectations
- operational expertise

---

## Technology Selection Rules

### Backend Framework

Choose based on:

- execution model
- ecosystem fit
- operational simplicity
- existing repo precedent

Not based on trendiness.

---

### Datastore

Choose based on access pattern.

Do not introduce new datastore unless current ones fail requirement.

---

### Messaging

Only introduce queues/events when:

- async processing required
- reliability semantics require decoupling
- latency tolerance allows it

Not because "event-driven is cleaner."

---

### Workflow Engines

Only introduce if:

- multi-step durable orchestration
- retries/state persistence
- compensation flows

Never for simple background jobs.

---

### Caching

Only introduce when performance evidence suggests it.

---

## Escalation Threshold

Require explicit justification for:

- new language
- new framework
- new datastore
- new message broker
- workflow engine
- streaming infra

---

## Simplicity Override

If multiple valid solutions exist:

choose the simpler operationally maintainable one.