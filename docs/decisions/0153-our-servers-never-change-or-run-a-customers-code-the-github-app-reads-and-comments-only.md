# 0153. Our servers never change or run a customer's code; the GitHub App reads and comments only

**Status:** Accepted (code built — unit R19, spec [phase-d/30](../constitution/specs/phase-d/30-r19-server-reads-claude-code-submits/spec-plan.md)) **Changed 2026-10-18 (owner review):** Two points changed: [ADR 0207](0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md) added the Checks: write permission ("not requested: checks" no longer holds); [ADR 0230](0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) removed merge from the app.
**Date:** 2026-09-17
**Closes:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)'s deferred item 3 (GitHub App permission scope), and the open question `docs-workflow-review-report.md` F12 recorded (may our servers run a repo's build/test commands).
**Narrows:** [ADR 0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §3 — the draft PR remains the sanctioned write path for a template edit, but it is opened from a developer's own runtime, never by our servers. [ADR 0001](0001-dashboard-first-hitl-with-pr-sync.md)'s approve→merge — approval is recorded in the app; merging happens in GitHub.
**Upholds:** [ADR 0127](0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md) (one VyomGrid-owned App; §3's blast radius is why this stays small), [ADR 0128](0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md), [ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) and [ADR 0013](0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) (the comment on a human decision), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) as amended by 0149 (a read-only per-run clone).

## Context

ADR 0149 recorded "PR comments go through a separate, older app credential". **Checked 2026-09-17, that is not so.** `pipeline.py::_model_b_installation_token` and `git_credentials.py::_github_adapter` both read `GITHUB_APP_ID` / `github-app-id` and `github-app-private-key`, which since 2026-09-14 hold `vyomgrid-sdlc`'s values (`architecture/07`). **There is one App.** What actually differs:

- the PR-comment path uses the **org-level** `github_installation_id` only, while the clone path prefers the **per-connection** id (ADR 0127 §2);
- `pipeline_query_github` reads a third source, the `GITHUB_APP_INSTALLATION_ID` environment variable;
- the App holds **metadata: read + contents: read**, so every write the code attempts fails: the sticky PR comment, the ADR 0013 blocking comment, and `_github_pr_write(merge=True)`.

Three hosted code paths also **change or run customer code**, which ADR 0149 §2 forbids:

- approving `code_correction_patch` calls `apply_and_propose_patch` — applies the patch on a branch, **runs the repo's test command**, and opens a PR;
- approving `feature_build_pr` merges the PR through the App;
- `open_draft_pr` (Track C `--open-pr`) creates a branch and a PR.

## Decision

### 1. The App asks for four permissions, each named by the feature that uses it

| Permission | Used by |
|---|---|
| Metadata: read | required by GitHub for every App |
| Contents: read | the per-run clone — onboarding, re-read, push re-index, every hosted non-code job (ADR 0149 §1) |
| Pull requests: write | the one sticky impact comment (ADR 0064) and the blocking comment on reject (ADR 0013) |
| Actions: read | DevOps pipeline reads (`pipeline_query_github`) |

**Not requested:** contents: write, issues, checks, workflows, administration. **Event subscriptions are not decided here.** How push/PR events reach us stays with ADRs 0058/0060.

### 2. Every GitHub token comes through one path

The PR-comment path and pipeline reads mint tokens through `git_credentials.resolve_git_credential`: per-connection installation id first, org-level fallback. The `GITHUB_APP_INSTALLATION_ID` environment source is removed.

### 3. Existing installations accept the new permission in GitHub; until they do, the failure is loud

Widening an App's permissions makes GitHub ask each installation's owner to accept. Until they accept, a comment attempt gets `403`. The job fails with a reason naming the missing permission and where to accept it, recorded on the run and the approval. **There is no fallback credential.**

### 4. Our servers never write to a customer's repository

- **No merge.** Approving `feature_build_pr` or `code_correction_pr` records the Tech Lead's decision (ADR 0151); the merge happens in GitHub under the customer's own branch rules and CI.
- **No branch, push or PR.** Hosted jobs never call `open_draft_pr`. A Track C template edit stays a proposal in the app (`iac_patch`); a developer applies it — or runs `--open-pr` — from their own Claude Code with their own git credentials.
- **No patch application.** Approving `code_correction_patch` marks the fix ready for the Tech Lead's Claude Code (ADR 0152 §5); the server does not call `apply_and_propose_patch`.

### 5. Our servers never run a customer's build or test commands

Resolves F12. The repo profile's staleness check ("run the commands the file names") runs in the developer's own runtime or the customer's CI, never on our infrastructure. Customers keep their own CI/CD; we only read. Running a repository's commands executes its code, and the per-run clone is a read-only cache (ADR 0015 as amended).

## Consequences

- The App's blast radius stays at *read code, comment on PRs, read pipeline runs*. Our key cannot push, merge or delete anything (ADR 0127 §3's accepted cost does not grow).
- One more human action per merged change — the merge button in GitHub — which the customer's branch protection usually requires anyway.
- `apply_and_propose_patch`'s test run and PR creation are reachable only from a developer's machine.
- The one real installation (`161611809`) must accept the widened permissions before hosted PR comments work.

## Rejected

- **Keep two Apps.** There are not two; recording a split would describe a credential that does not exist.
- **Add contents: write so approval merges.** Our key could then push to every installed repository — the largest possible blast radius for one click saved.
- **Let our servers open Track C draft PRs.** A pipeline or template edit is code; opening it needs contents: write for the same reason.
- **Run the repo profile's commands in a hosted sandbox.** Executes customer code on our infrastructure; the owner ruled customers keep their own CI/CD.
