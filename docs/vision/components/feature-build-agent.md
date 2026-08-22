# Feature Build Agent

> **🟢 This agent is built — but this page is its *long-term spec*, not what the code does.**
> For the as-built description: [`architecture/blocks/feature-build.md`](../../architecture/blocks/feature-build.md).
> Capabilities below go well beyond the current implementation.


**Goal:** Deliver implementation from approved plans.

## What to build

### Core capabilities
- **Code generator** — Implement features per approved spec and task list.
- **Test author** — Unit, integration, and contract tests matching acceptance criteria.
- **Doc updater** — Sync README, API docs, and constitution snippets as needed.
- **PR orchestrator** — Raise PRs and trigger review agents.
- **Multi-agent coordinator** — Request context from Product Understanding; respond to review feedback.

### Inputs required
- Approved implementation plan, repo write access, CI pipeline, coding standards/constitution.

### Outputs produced
- Feature branch with code and tests
- Documentation updates
- PR(s) ready for PR Review Agent

### Integrations
- Feature Planning Agent (input plan)
- PR Review Agent, Code Correction Agent (feedback loop)
- DevOps Agent (CI status)
- Agent Monitoring Platform (workflow steps, retries)

### Build checklist (short)
- [ ] Plan → code execution loop with checkpoints
- [ ] Test runner integration and coverage gates
- [ ] Incremental PR strategy (slice large features)
- [ ] Review feedback incorporation loop
- [ ] Build artifact and deploy hook (optional)

### Success criteria
Approved features ship as tested PRs that pass automated review with minimal human coding.
