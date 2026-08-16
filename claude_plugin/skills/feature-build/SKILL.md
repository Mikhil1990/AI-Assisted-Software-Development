---
name: feature-build
description: "Use when the user has an approved Feature Planning task file and wants it implemented — e.g. 'build that' / 'go ahead and implement task.md' after the feature-planning skill produced one. Writes the code + tests as a patch yourself, self-checks it via change-impact, and — only after the user confirms and a test command passes — opens a draft PR. Never marks a PR ready for review or merges it."
disable-model-invocation: false
---

# Feature Build

Native invocation: a deterministic script gathers Product Understanding context, **you**
— this conversation — write the implementation (code + tests) as a single patch and the
Change Impact report for your own diff, and a second deterministic script applies the
patch on a branch, runs the sandbox tests, and opens a **draft** PR only if they pass.
Same pattern as `code-correction`: split into deterministic steps (context, apply) and
native reasoning (the actual implementation) so there's no nested `claude` CLI subprocess
call reasoning with none of this conversation's context.

## Prerequisites

- The target repo must be onboarded: `codebase-map.json` and
  `constitution/product/product-rules.md` must exist.
- An approved task file — normally `feature-plans/<slug>/task.md` from the
  `feature-planning` skill, confirmed by the user. Don't build from an unconfirmed task
  file; ask first if it's unclear whether the plan was approved.
- `agent-cli` must be installed (`uv pip install -e .` from the
  `AI-Assisted-Software-Development` repo root) and `gh` authenticated for the target repo.
- A test command that actually validates the target repo (e.g. `dotnet test`, `pytest -q`,
  `npm test`). Without one, write and show the patch but don't apply it — ask the user for
  the right test command.

## Step 1 — gather context (deterministic, no LLM call)

```bash
uv run agent-cli plan-context --repo-path /path/to/repo --output build-context.json
```

Same command the `feature-planning` skill uses (reuse the file from that skill's run if
you already have one in this conversation) — `product_understanding` and
`product_rules_full`.

## Step 2 — write the implementation yourself (native reasoning, no subprocess)

Using the task file's content and the gathered context, implement it by following these
instructions — the same rules the `FeatureBuildAgent` LLM prompt uses, now applied by you
directly:

> Implement the approved task file: write the code changes and accompanying tests as a
> single unified diff.
>
> Rules:
> - Produce a single unified diff (`git apply`-compatible). Paths must be relative to the
>   repo root; only touch files that are plausible given the task file and
>   `product_understanding` — do not invent unrelated files.
> - Include tests for the new behavior in the same diff — never ship an implementation
>   without a test.
> - Follow the product rules/constitution (`product_rules_full`); do not introduce
>   dependencies or patterns it prohibits.
> - Keep the change scoped to what the task file describes — no unrelated refactors, no
>   scope creep beyond the approved plan.
> - If the task file is too vague to implement safely, say so plainly and stop — do not
>   force a low-quality patch through to Step 3.

Write the patch to a file (e.g. `.feature-build-patch.diff`) and a short explanation (2-4
sentences, the first sentence usable standalone as a PR title) to a second file.

## Step 3 — self-check your own diff (native reasoning)

Before proposing the patch, run it through the same reasoning as the `change-impact`
skill's Step 2, treating your own patch as the diff under review (severity, downstream
impact, affected files). Feature Build closes the loop on itself rather than ending at
"here's an implementation" — surface anything 🔴/🟡 the self-check finds to the user
before Step 4, not just in the eventual PR body.

Write this report to a file too (e.g. `.feature-build-self-check.md`).

## Step 4 — confirm, then apply as a draft PR (deterministic, no LLM call)

**Show the user the patch, explanation, and self-check report before running anything.**
This mutates the repo the same way `code-correction`'s apply step does — confirm first.
This conversational confirmation is the human-in-the-loop gate; there's no separate
DB-approval-item flow for this native path.

Once confirmed:

```bash
uv run agent-cli apply-patch \
  --repo-path /path/to/repo \
  --patch-file .feature-build-patch.diff \
  --explanation-file .feature-build-explanation.txt \
  --impact-report-file .feature-build-self-check.md \
  --test-command dotnet test \
  --branch-prefix feature-build \
  --draft \
  --pr-title "Feature build: <one-line summary>" \
  --commit-message "feature-build: <one-line summary>"
```

This creates a `feature-build/<timestamp>` branch, applies the patch (`git apply --check`
first), runs the test command, and only if it exits 0 does it commit, push, and open a
**draft** `gh pr create --draft` — never marked ready for review or merged by this skill.
It always returns to the original branch afterward. If the patch doesn't apply, tests
fail, or push/PR creation fails, no PR is opened — the failure reason is in the printed
JSON's `detail` field.

## Output

Report the outcome plainly: whether a draft PR was opened (give the URL and say
explicitly it's a draft, not ready for review), or why not (patch didn't apply, tests
failed — show the tail of `test_output`). Never claim code was "shipped" or "merged" —
a human reviews the draft PR, marks it ready, and merges it themselves.

## Known gap

Like the native change-impact/code-correction paths, this doesn't yet appear in the
Agent Monitoring run history/approval inbox (`agent-cli serve`) — only `agent-cli build`
(a separate subprocess CLI command that runs the same agent via its own LLM call, kept
for CI/headless use the way `agent-cli impact`/`correct` are) records a run there.
