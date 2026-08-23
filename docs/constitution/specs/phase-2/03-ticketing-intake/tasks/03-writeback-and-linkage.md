# Task 03: Spec Write-Back and PR Linkage

**Spec:** [Ticketing Intake](../spec-plan.md) — Implementation Plan step 8
**Depends on:** Tasks 01–02; **Decisions 3 and 6**

---

## Steps

1. *(Only if Decision 3 puts write-back in v1.)* Add `post_spec(ticket, spec_markdown)` to the
   provider client — a ticket comment or attachment.
2. Make write-back failure non-fatal: the spec still exists as an artifact if the comment
   fails. Losing the run because a comment 403'd is the wrong trade.
3. *(Only if Decision 6 puts linkage in this spec.)* Carry the ticket key into the branch name
   and PR body for Feature Build and Code Correction PRs.
4. Use a distinct, greppable marker for agent-authored comments so a team can filter them.

---

## Evaluation Criteria

- [ ] The PM sees the spec in their own tool without manual copy-paste
- [ ] A write-back failure does not fail the run
- [ ] Agent-authored comments are distinguishable from human ones
- [ ] If linkage shipped: the resulting PR references the ticket key
