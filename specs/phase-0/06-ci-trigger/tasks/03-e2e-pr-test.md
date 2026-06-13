# Task 03: End-to-End PR Test

**Spec:** [CI Trigger](../spec-plan.md)  
**Depends on:** Tasks 01–02, Spec 04 victim branch PR

---

## Steps

1. Open or refresh PR: `test/breaking-change` → `main`.
2. Wait for Change Impact workflow.
3. Confirm sticky comment with header `change-impact` on PR thread.
4. Push empty commit to PR; confirm comment updates in place.

---

## Evaluation Criteria

- [ ] CI job green
- [ ] Sticky comment visible on PR
- [ ] Report content matches local smoke test (same sections)
