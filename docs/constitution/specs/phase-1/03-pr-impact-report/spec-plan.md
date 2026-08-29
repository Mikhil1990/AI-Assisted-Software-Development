# Spec Plan: PR Impact Report (Case 1)

**Phase:** 1 — Change Impact Analysis
**Case:** 1 — Skeptical Eng Lead (Automated PR Report)
**Depends on:** [01-product-understanding-agent](../01-product-understanding-agent/spec-plan.md), [02-change-impact-agent](../02-change-impact-agent/spec-plan.md), Phase 0 Spec 06 (CI topology)
**Status:** `built` · local + Model A paths; Model B path see [07-serverless-webhook-adapters](../07-serverless-webhook-adapters/spec-plan.md)

---

## Problem

The report is worthless if the reviewer has to go get it. Case 1's deliverable is delivery:
a developer opens a PR, and the blast-radius report appears **on the PR**, updated in place
rather than accumulating a comment per push.

The skeptical eng lead's constraint shapes the topology — *"don't send our code to your
cloud, run it in our Actions."* That is Model A, and it is the Phase 1 default.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Offline local review from a PR URL | ✅ Built | `agent-cli review --pr-url` — parses the URL, fetches the diff via `gh pr diff` |
| 2 | CI mode against an already-checked-out repo | ✅ Built | `agent-cli impact --pr <n>` |
| 3 | Composite GitHub Action wrapping the CLI (Model A) | ✅ Built | `github_action/action.yml`, plus a Docker fallback |
| 4 | Sticky PR comment — upsert, don't append | ✅ Built | Shared `<!-- change-impact -->` marker across Model A and Model B |
| 5 | Merge recommendation (approve / request changes / escalate) | ✅ Built | Thin PR Review Agent orchestrating PU → CIA |
| 6 | Report formatted to be highly readable and actionable | ✅ Built | Fixed section set; severity emoji buckets |
| 7 | Read-only — never modifies the PR's code | ✅ Built | Holds by construction; `review`/`impact` have no write path to the tree |
| 8 | Live end-to-end validation on a real repo with Actions enabled | 🟡 Partial | Wired and locally verified; the live-CI pass is still the outstanding Phase 0/1 checkpoint |

---

## Functional Behavior

```
PR opened ──┬─ Model A: GitHub Actions → composite action → agent-cli impact
            └─ Local:   developer → agent-cli review --pr-url
                          ↓
              PU → Change Impact → Markdown report
                          ↓
              sticky PR comment (upsert by marker) + merge recommendation
```

Both entry points converge on the same pipeline, which is the point: the delivery channel is
swappable, the analysis is not forked per channel.

---

## Contracts

- **Secrets:** the LLM key is a repository secret in the customer's own environment (Model A).
- **PR comment auth:** `GITHUB_TOKEN` in Actions; a GitHub App installation token in Model B.
- **Idempotency:** the sticky marker is the contract between the two models — both must write
  the same marker or a repo that switches models grows a duplicate comment.

---

## Risks & Open Questions

- The live-CI end-to-end pass has never run on a real repo with a real key; everything below
  that line is verified by construction and local runs only.
- A very large PR truncates the diff before analysis, and the report does not currently make
  the truncation loud enough on the PR itself.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Repo Fit** | Analysis is read-only; the agent never pushes to the reviewed branch |
| **Simplicity** | One pipeline, two delivery channels — no per-channel agent logic |

---

## Success Criteria

- [x] `review --pr-url --dry-run` lists the PR's modified files with no model spend
- [x] Full run writes a report with merge recommendation and severity
- [x] Re-running on the same PR updates one comment instead of adding another
- [ ] Verified live: Actions run green and the comment appears on a real PR

---

## Review Notes

The thing worth checking here is not the agent logic (specs 01/02 own that) but the
**delivery invariants**: sticky-marker equality across Model A and Model B, and that no
code path in `review`/`impact` can write to the repository.
