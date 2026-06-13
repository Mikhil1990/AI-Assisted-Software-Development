# Task 02: Create Victim Branch

**Spec:** [Victim Branch & Breaking Change](../spec-plan.md)  
**Depends on:** Task 01

---

## Objective

Implement the breaking change on `test/breaking-change` and push to fork.

---

## Steps

1. `git checkout -b test/breaking-change` from default branch.
2. Apply agreed change (D-10) in ≤5 files.
3. Commit with message: `test: intentional breaking change for change-impact demo`
4. Push to origin.
5. Optionally open **draft** PR to `main` (note PR URL in spec appendix if created).

---

## Evaluation Criteria

- [ ] Branch name exactly `test/breaking-change`
- [ ] `git diff main...test/breaking-change` matches Expected Impact Summary files
- [ ] No agent/CI files mixed into this commit
- [ ] PR URL recorded if draft opened (D-11)

---

## Out of Scope

- Fixing failing tests on victim branch
- Running `run_check.py` (Spec 05)
