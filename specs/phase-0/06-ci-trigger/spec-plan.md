# Spec Plan: CI Trigger (GitHub Actions)

**Phase:** 0 — Bootstrapping  
**itemList:** #13 (GitHub Actions secrets), #15 (Phase 0 runner model)  
**Depends on:** Spec 05 (`run_check.py`)  
**Blocks:** End-to-end Case 1 demo on PR

---

## Problem

Automate change-impact analysis on every Pull Request to the guinea pig fork: checkout → run `run_check.py` → post Markdown as sticky PR comment.

Phase 0 uses **GitHub Actions as the runner** (itemList #15 Option A for Phase 0 only). Azure Functions deferred to Phase 1 Spec 09.

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D-16 | Phase 0 runner: GitHub Actions executes `run_check.py` directly | Spec | 2026-06-13 |
| D-17 | LLM key in CI: **GitHub Repository Secret** `FIREWORKS_API_KEY` (itemList #13 Option A) | Spec | 2026-06-13 |
| D-18 | PR comment: `marocchino/sticky-pull-request-comment@v2` | phase-0-bootstrapping.md | 2026-06-13 |

---

## Functional Behavior

### Workflow file

Path in **guinea pig fork**: `.github/workflows/change-impact.yml`

```yaml
name: Change Impact Analysis

on:
  pull_request:
    types: [opened, synchronize, reopened]

permissions:
  contents: read
  pull-requests: write

jobs:
  impact:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install run_check dependencies
        run: pip install -r requirements-run-check.txt

      - name: Run change impact analysis
        env:
          FIREWORKS_API_KEY: ${{ secrets.FIREWORKS_API_KEY }}
          FIREWORKS_MODEL: accounts/fireworks/models/qwen3p7-plus
          FIREWORKS_API_URL: https://api.fireworks.ai/inference/v1/chat/completions
        run: python run_check.py --base ${{ github.base_ref }}

      - name: Post PR comment
        uses: marocchino/sticky-pull-request-comment@v2
        with:
          header: change-impact
          path: impact-report.md
```

Adjustments at implementation:

- Capture stdout to `impact-report.md` in the run step
- Ensure `codebase-map.json` and constitution are committed on base branch

### Triggers

- `pull_request` only (not push to main)
- Re-runs on new commits to PR branch

### Secrets setup (manual, documented in task)

Fork → Settings → Secrets → Actions → `FIREWORKS_API_KEY`

---

## Infra/Operational Requirements

- GitHub fork with Actions enabled
- Secret configured on fork (not meta-repo unless testing there)
- `fetch-depth: 0` for accurate merge-base diff

---

## Risks

- Fork PRs from same repo work; fork-from-fork needs token scopes documented
- Fireworks rate limits — retry once on 429 in `run_check.py` (Spec 05)

---

## Implementation Plan

1. [`tasks/01-add-workflow.md`](tasks/01-add-workflow.md)
2. [`tasks/02-configure-secrets.md`](tasks/02-configure-secrets.md)
3. [`tasks/03-e2e-pr-test.md`](tasks/03-e2e-pr-test.md)

---

## Constitutional Alignment

| Constitution | Alignment |
|--------------|-----------|
| **Simplicity** | One workflow file, one secret |
| **Phase 0 scope** | No Azure until Phase 1 |

---

## Success Criteria

- [ ] Workflow runs green on `test/breaking-change` PR
- [ ] Sticky comment appears with header `change-impact`
- [ ] Comment updates on new push (same header, replaced body)
- [ ] No API key in logs (GitHub masks secrets)
