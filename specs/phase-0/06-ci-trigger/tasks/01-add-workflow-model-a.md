# Task 01: Add Workflow (Model A — Customer-hosted)

**Spec:** [CI Trigger & Deployment Topology](../spec-plan.md)  
**Deployment model:** **A** — customer GitHub Actions runs `run_check.py`

---

## Steps

1. Add `.github/workflows/change-impact.yml` to guinea pig fork per Model A template in spec plan.
2. Capture `run_check.py` output to `impact-report.md` (`tee` or redirect).
3. Commit on branch separate from victim branch, or merge to `main` before PR test.
4. Confirm workflow does **not** call vendor HTTP endpoints (pure Model A for Phase 0).

---

## Evaluation Criteria

- [ ] Workflow validates with `actionlint` or GitHub UI syntax check
- [ ] `permissions.pull-requests: write` set
- [ ] Workflow file documents Model A in a header comment (link to this spec)

---

## Out of Scope

- Model B webhook / Azure Function (Task 04 + Spec 09)
- Model A′ hybrid (customer Actions → vendor API) — document only unless explicitly requested
