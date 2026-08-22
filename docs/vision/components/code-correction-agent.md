# Code Correction Agent

> **🟢 This agent is built — but this page is its *long-term spec*, not what the code does.**
> For the as-built description: [`architecture/blocks/code-correction.md`](../../architecture/blocks/code-correction.md).
> Capabilities below go well beyond the current implementation.


**Goal:** Automatically remediate identified issues.

## What to build

### Core capabilities
- **Fix generator** — Turn findings (lint, security, review) into concrete code patches.
- **Patch validator** — Run tests and linters on proposed fixes before submission.
- **PR creator** — Open branches and PRs with linked issue context.
- **Human approval workflow** — Never merge without policy-defined approval.

### Inputs required
- Findings from review/runtime/architecture agents, repo access, test suite, approval policies.

### Outputs produced
- Patch proposals (diffs)
- Fix PRs with explanation and linked source finding
- Approval requests to human platform

### Integrations
- PR Review Agent (re-review fixes)
- Feature Build Agent (shared codegen tooling)
- Agent Human Platform (approval gates)
- Agent History Engine (fix lineage)

### Build checklist (short)
- [ ] Finding → patch prompt/template pipeline
- [ ] Sandbox test runner for patches
- [ ] Branch/PR automation with metadata
- [ ] Approval policy engine (auto vs human)
- [ ] Rollback and revert support

### Success criteria
Safe, test-validated fixes are proposed quickly; humans approve high-risk changes only.
