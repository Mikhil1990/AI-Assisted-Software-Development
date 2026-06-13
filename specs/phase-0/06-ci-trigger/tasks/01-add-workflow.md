# Task 01: Add Workflow

**Spec:** [CI Trigger](../spec-plan.md)

---

## Steps

1. Add `.github/workflows/change-impact.yml` to guinea pig fork per spec plan template.
2. Redirect `run_check.py` stdout to `impact-report.md`.
3. Commit on branch separate from victim branch or merge to main before opening PR test.

---

## Evaluation Criteria

- [ ] Workflow validates with `actionlint` or GitHub UI syntax check
- [ ] `permissions.pull-requests: write` set
