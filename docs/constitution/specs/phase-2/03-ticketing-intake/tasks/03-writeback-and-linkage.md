# Task 03: Spec Write-Back and PR Linkage

**Spec:** [Ticketing Intake](../spec-plan.md) — Implementation Plan step 8
**Depends on:** Tasks 01–02

---

## ⚠️ Before you start

Both halves of this task are in v1 — Verified Decisions D3 (write-back) and D6 (PR↔ticket
linkage) both closed **yes**, not as alternatives. If a ticket was flagged thin by task 02's D5
signal, the write-back comment says so — that is the only place D5's low-confidence flag needs
to surface to the PM.

---

## Steps

1. Add `post_spec(ticket, spec_markdown)` to the ADO Boards client — a ticket comment
   (`agent_core/integrations/ado_boards.py`, extending task 01's client).
2. If the job carried task 02's thinness signal, prepend a short note to the comment (e.g. "spec
   generated from a thin ticket — verify acceptance criteria before building") rather than
   silently producing the same-looking comment as a well-specified ticket.
3. Make write-back failure non-fatal: the spec still exists as an artifact if the comment
   fails. Losing the run because a comment 403'd is the wrong trade.
4. Carry the ticket key into the branch name and PR body for Feature Build and Code Correction
   PRs that originate from a ticket-triggered run.
5. Use a distinct, greppable marker for agent-authored comments so a team can filter them.

---

## Evaluation Criteria

- [ ] The PM sees the spec in their own tool without manual copy-paste
- [ ] A thin-ticket run's comment carries the low-confidence note; a normal run's does not
- [ ] A write-back failure does not fail the run
- [ ] Agent-authored comments are distinguishable from human ones
- [ ] The resulting PR references the ticket key
