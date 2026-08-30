# Spec Synthesizer

Generate final implementation specification.

## Rules

Include only relevant sections.

Never include empty ceremonial sections.

---

## Spec Structure

### Problem

Concise feature/problem definition.

---

### Existing System Fit

What existing modules/services should be reused.

---

### Functional Behavior

Expected behavior.

---

### API Contract

If relevant.

---

### Data Changes

If relevant.

---

### Infra/Operational Requirements

If relevant.

---

### Risks

Known assumptions.

---

### Implementation Plan

Atomic execution steps.

---

### Constitutional Alignment

Explicitly state how this plan adheres to the **Product Constitution** and **Core Constitution** (e.g., simplicity, repo-fit, technology choices).

---

## Task files — the Close the loop step

Every `tasks/NN-*.md` file ends with a **Close the loop** section. Write it to
[ADR 0066](../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md):

- **One diary entry, not three.** Name `docs/status/<phase>-implementation-log.md` **or** the
  stream ledger — never both. Never instruct a `direction-wedge.md` write for a build event; the
  wedge records direction changes only.
- **Never instruct a hand edit of a generated block.** Build status (`not-built.md`,
  `specs/README.md`, `unit-catalog.md`, `CLAUDE.md` §8) and the ADR index (`architecture/09`) are
  rendered by `scripts/spec_status_rollup.py`. The instruction is "flip the spec-plan `**Status:**`
  line, then run the rollup" — never "strike through row 44".
- **Runtime flows:** `map/03-runtime-flows.md` whenever the wiring changed;
  `architecture/06-runtime-view.md` **only** when the scenario's story changed.

Reading a ledger is always fine and costs nothing — these rules constrain what a task file makes a
session **write**.

---

## Forbidden Output

Do not generate:

- giant enterprise design docs
- speculative architecture
- unnecessary future-proofing
- theoretical abstractions
- task-file steps that write the same fact into more than one ledger
