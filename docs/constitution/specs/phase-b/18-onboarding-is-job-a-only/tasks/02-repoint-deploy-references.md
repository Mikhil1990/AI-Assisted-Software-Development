# Task 02 — Repoint every stale `agent-cli deploy` reference; reconcile the map

**Spec:** [phase-b/18 — Onboarding is Job A Only](../spec-plan.md) · **Unit R4** · **Mode B** · **Stream:** `deployment`
**Depends on:** task 01 (`deploy` is gone from the code). **Blocks:** task 03.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Review Notes 1, 4, 5** and **§ Verified Decisions VD3, VD4,
   VD6**. Read [ADR 0056](../../../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)
   §4 and the four-shapes table.
2. **This is documentation reconciliation — no logic change.** `uv run pytest` must be
   unchanged. Record the baseline anyway (it is cheap and the next session inherits it).
3. **`onboard-repo` vs the endpoint:** a developer-facing instruction becomes
   `agent-cli onboard-repo --repo-url <url> --scan-root <root>`. A doc describing the
   *hosted web* path becomes `POST /api/orgs/{id}/repos/{repo_id}/onboard`. Do not invent a
   `--with-ci` flag or any new surface (Review Note 5).
4. **Do not rewrite the composite-Action docs to remove it** (VD6). Where a doc explains
   the composite GitHub Action posting PR-comment reviews, that stays — only a literal
   `agent-cli deploy` onboarding instruction is the target.
5. **`bootstrap_repo.py` references in the dev-sandbox / Phase-0 roadmap docs stay** — they
   correctly describe the sandbox. Relabel, don't delete (it is a real script).

---

## Steps

### 1. Enumerate

```
grep -rn "agent-cli deploy\|agent_core.agents.deployment\|DeploymentAgent" \
  --include=*.md . | grep -v "docs/status/" | grep -v "docs/decisions/"
```

The live-instruction hits at synthesis time (verify against current tree):

| File | Lines | Rewrite to |
|---|---|---|
| `claude_plugin/skills/product-understanding/SKILL.md` | 3, 10, 71 | `agent-cli onboard-repo` (the `description:` frontmatter too) |
| `claude_plugin/skills/change-impact/SKILL.md` | 22 | `agent-cli onboard-repo` |
| `claude_plugin/skills/feature-planning/SKILL.md` | 19 | `agent-cli onboard-repo` |
| `claude_plugin/README.md` | 52, 76 | `agent-cli onboard-repo --repo-url <url>` |
| `github_action/README.md` | 9 | `agent-cli onboard-repo --repo-url https://github.com/<org>/<repo>` (keep the composite-Action sections below it) |
| `README.md` (root) | 48, 52, 68 | `agent-cli onboard-repo` |
| `vscode_extension/README.md` | 33 | `agent-cli onboard-repo` first if not onboarded |
| `cloud_deployment/README.md` | (any `deploy` onboarding line) | `agent-cli onboard-repo` |
| `docs/roadmap/phase-0-bootstrapping-flows.md` | 47, 89, 118 | note `agent-cli deploy` retired (ADR 0056); onboarding = `agent-cli onboard-repo`; the fork/victim-branch flow is `python scripts/bootstrap_repo.py` (dev sandbox) |
| `docs/roadmap/phase-0-dev-sandbox.md` | 7 | (task 01 already did this — verify) |
| `docs/vision/objective.md` | 32 | `agent-cli onboard-repo --repo-url` → `codebase-map.json` + product constitution (drop "CI workflow, demo branch" from the customer-repo row; those are sandbox-only now) |
| `docs/constitution/product/README.md` | 33 | `written by agent-cli onboard-repo` |
| `docs/constitution/product/product-rules.md` | 194 (P-01), 46 (`scripts/` row) | P-01: "written by `agent-cli onboard-repo`"; `scripts/` row: keep `bootstrap_repo.py` (label dev-sandbox), keep the projector shim, note the projector logic moved to `agent_core/context/` |
| `docs/constitution/product/skills-handbook.md` | 84 | `agent-cli onboard-repo` (clone + isolated index + `product-rules.md`); note the fork/CI/victim-branch pipeline is `scripts/bootstrap_repo.py`, dev-sandbox only |
| `docs/constitution/specs/README.md` | phase-0 row 01 ("onboarding now automated via `agent-cli deploy`"), row 06 (Model A/B line) | reword row 01 → "fork setup via `scripts/bootstrap_repo.py` (dev sandbox); connected-org onboarding is `agent-cli onboard-repo`". These are review-baseline status cells — a light touch, not a rewrite |
| `docs/roadmap/implementation-plan.md` + any `docs/roadmap/phase-0-*` not already covered | grep | repoint / annotate as retired |

Re-run the grep after editing — the only remaining hits must be `docs/status/` ledgers and
`docs/decisions/` (both append-only, left as written).

### 2. Reconcile `map/01-feature-map.md` — F7

F7 "Repo onboarding (guinea-pig)" currently: **Invoked by** `agent-cli deploy --repo-url`,
**Core** `deployment.py::DeploymentAgent → scripts/bootstrap_repo.py`. Options — pick the
one that fits the file's structure:

- Retire F7 and point to the existing onboarding feature row (the `onboard-repo` /
  phase-d/06 row), noting the guinea-pig pipeline is now `scripts/bootstrap_repo.py`, a
  dev-sandbox script with no feature-map entry; **or**
- Rewrite F7 in place: **Invoked by** `python scripts/bootstrap_repo.py <url>` (dev sandbox
  only), **Core** `scripts/bootstrap_repo.py`, **Note** not customer-facing, not packaged,
  ADR 0056 §2.

Whichever keeps the file consistent — F7 must not still say `agent-cli deploy`.

### 3. Reconcile `map/05-surface-map.md`

- Delete the `| deploy | cmd_deploy → DeploymentAgent → scripts/bootstrap_repo.py | ... |`
  row (~L13).
- §7 deviations **D1** ("`bootstrap_repo.py` bypasses the `LLMClient` seam") and **D2**
  ("stale path in `bootstrap_repo.py::…product_rules`") — these were tracked because
  `agent-cli deploy` was a shipped surface. Re-frame both as **dev-sandbox-only notes**
  (the script still has them, but they no longer describe a customer surface), or move them
  to a "dev sandbox" subsection. Do not silently drop them — the code is unchanged.
- If `product-understanding` / other skill rows list `agent-cli deploy` as a dependency
  (~L233), change to `agent-cli onboard-repo`.
- Add a one-line note: the codebase-map projector moved to
  `agent_core/context/codebase_map_project.py` (task 01); `scripts/codebase_memory_to_codebase_map.py`
  is a shim.

### 4. Reconcile `map/02-module-graph.md`

- The `scripts/bootstrap_repo.py` row (~L60): keep, relabel as dev-sandbox; update its
  imports line — it now imports `agent_core.context.codebase_map_project` instead of
  shelling to the script. Note deviation D1 is sandbox-scoped.
- Add a row / edge for `agent_core/context/codebase_map_project.py` if the file lists
  `agent_core.context` modules — imported by `agent_core.agents.onboarding` and by
  `scripts/bootstrap_repo.py`.

### 5. `map/03-runtime-flows.md`

Only if it carries an onboarding flow that names `agent-cli deploy` — repoint to
`onboard-repo`. If it does not mention it, leave the file alone and say so.

### 6. Suite + hand-off

- `uv run pytest` — unchanged from task 01's after-count. Report it.
- `docs/status/phase-b-implementation-log.md`: dated entry — every file touched, the
  before/after grep counts (`agent-cli deploy` live hits: N → 0), the `map/` rows changed,
  where task 03 starts.
- Do **not** flip any Status line.

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | No live `deploy` instruction remains | `grep -rn "agent-cli deploy" --include=*.md . \| grep -v "docs/status/\|docs/decisions/"` → empty |
| 2 | SKILL.md prerequisites repointed | all 3+ SKILL.md say `agent-cli onboard-repo`; `product-understanding` `description:` frontmatter too |
| 3 | READMEs repointed | root, `claude_plugin/`, `github_action/`, `vscode_extension/`, `cloud_deployment/` — no `deploy` onboarding line; composite-Action sections in `github_action/README.md` intact |
| 4 | Vision + product docs repointed | `objective.md` L32, `product/README.md` L33, `product-rules.md` P-01 + `scripts/` row, `skills-handbook.md` L84 |
| 5 | `map/` F7 reconciled | `01-feature-map.md` F7 no longer says `agent-cli deploy`; consistent with the file |
| 6 | `map/05` surface row gone | no `deploy` row; §7 D1/D2 re-framed as dev-sandbox notes, not dropped |
| 7 | `map/02` module row | `bootstrap_repo.py` row relabelled + import line updated; projector module represented |
| 8 | Composite Action preserved | `github_action/` docs still describe the PR-comment auto-review path (VD6) |
| 9 | Suite unchanged | `uv run pytest` == task 01 after-count |
| 10 | Log entry | grep before/after counts, files + map rows listed, task 03 start named |
