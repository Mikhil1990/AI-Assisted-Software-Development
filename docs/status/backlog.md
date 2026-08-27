# Session backlog — the queue for app-initiated docs-lane work

Per [CLAUDE.md §10](../../CLAUDE.md). Sessions run one at a time. A session with no
named task takes the **top unchecked item for its stream**, does it, checks it off,
and appends its outcome to that stream's ledger.

- Items are ordered within a stream; order across streams doesn't matter.
- Only docs-lane items belong here (questions, ADRs, specs, `docs/` edits). Code work
  is scheduled through the spec lane / `/tech-change` on a local machine, not here.
- Add an item as `- [ ] (stream) one line — what "done" looks like`.

## Queue

_(empty — add items below)_

## Done

### 2026-08-27
- [x] (meta) Establish the four streams, the queue, and the app = docs-lane rule — CLAUDE.md §10, [ADR 0029](../decisions/0029-app-sessions-restricted-to-docs-lane.md).
