# Task 03: End-to-End PR Test (Model A)

**Spec:** [CI Trigger & Deployment Topology](../spec-plan.md)  
**Depends on:** Tasks 01–02, Spec 04 victim branch PR

---

## Steps

1. Open or refresh PR: `test/breaking-change` → `main`.
2. Wait for Change Impact workflow (runs on **customer** runner).
3. Confirm sticky comment with header `change-impact` on PR thread.
4. Push empty commit; confirm comment updates in place.
5. Record in notes: deployment model used = **A**.

---

## Evaluation Criteria

- [ ] CI job green on customer GitHub-hosted runner
- [ ] Sticky comment visible on PR
- [ ] Report content matches local smoke test (Spec 05 Task 04)
- [ ] No vendor webhook involved in this test path
