# Simplicity Guardrails

## Purpose

Prevent overengineering and unnecessary software expansion.

---

## Default Assumptions

Unless explicitly justified:

- prefer editing existing code
- prefer extending current modules
- prefer local changes
- prefer simpler architecture
- prefer synchronous execution
- prefer existing infra dependencies

---

## High-Risk Expansion Requiring Justification

Require explicit reasoning before:

- creating new service
- creating new repository layer
- introducing abstraction layer
- adding event-driven architecture
- adding background workers
- adding queues
- adding caches
- introducing new frameworks
- adding new datastore
- splitting files aggressively

---

## File Creation Controls

Before creating files:

ask:

1. can existing file be modified?
2. is this abstraction reused?
3. does repo already have this pattern?

If answer is unclear, prefer no new file.

---

## Complexity Heuristics

Suspicious patterns:

- tiny feature causing >5 file creation
- simple API requiring multiple services
- DTO explosion
- speculative abstractions
- premature domain layering
- helper indirection without reuse

---

## Biases

Strong bias toward:

- incremental evolution
- minimal diff
- explicit logic
- pragmatic implementation

Weak bias toward:

- architectural purity
- theoretical extensibility
- future hypothetical reuse