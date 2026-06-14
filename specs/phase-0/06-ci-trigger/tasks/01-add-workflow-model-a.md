# Task 01: Add Workflow (Model A — Customer-hosted)

**Spec:** [CI Trigger & Deployment Topology](../spec-plan.md)  
**Deployment model:** **A** — customer GitHub Actions runs `agent-cli` via composite action

---

## Steps

1. Add `.github/workflows/change-impact.yml` to guinea pig fork per Model A template in spec plan.
2. Reference the **composite action** (`github_action/`) as the default runner — not `run_check.py` or Docker.
3. Confirm workflow writes report to `impact-report.md` via action `output_path` input.
4. Commit on branch separate from victim branch, or merge to `main` before PR test.
5. Confirm workflow does **not** call vendor HTTP endpoints (pure Model A for Phase 0).

---

## Evaluation Criteria

- [ ] Workflow validates with `actionlint` or GitHub UI syntax check
- [ ] `permissions.pull-requests: write` set
- [ ] Uses composite action (`.../github_action@...`), not copied Python scripts
- [ ] Workflow file documents Model A in a header comment (link to this spec)

---

## Out of Scope

- Model B webhook / Azure Function (Task 04 + Spec 09)
- Model A′ hybrid (customer Actions → vendor API) — document only unless explicitly requested
- Docker fallback (`github_action/docker/`) — optional; document in spec plan only unless explicitly requested
