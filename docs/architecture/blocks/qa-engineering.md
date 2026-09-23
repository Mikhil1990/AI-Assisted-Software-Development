# Block: QE Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/qa_engineering.py`, called from `agent_core/cli/plan_build.py::cmd_build`.*

## Purpose

Draft the `test_plan` packet's `cases`/`coverage_notes`/`plain_summary` a human `qa_test_owner`
signs before a build can merge — replacing the regex `_derive_test_cases_from_patch`, which never
reasoned about the diff at all. Unit U17 ([spec phase-b/67](../../constitution/specs/phase-b/67-the-qe-agent-drafts-the-test-plan/spec-plan.md),
[ADR 0200](../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)/
[ADR 0201](../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)).

## Trigger

Not a CLI command and not a Claude Code skill — `QeAgent` is **not** a `BaseAgent` and has no
`ContextBus`-shaped `execute(context)` entry point. It runs inline inside `cmd_build`'s self-check
block, only when `qa_test_owner` is ratified on the dossier, the build produced a patch, and no
`test_plan` packet for the subject already exists (a sign-then-re-run never stacks drafts).

## Inputs — `QeAgent.draft(spec_payload, patch, brief_text, test_layout)`

One class-D `LLMClient.call`, given:

| Input | Source |
|---|---|
| `spec_payload` | the admitted `feature_spec` packet's payload |
| `patch` | the build's own diff (`FeatureBuildResult.patch`) |
| `brief_text` | `get_dossier_feature_brief` + `_compose_feature_brief_log`, fail-open to `""` |
| `test_layout` | `list_test_layout(repo_path)` — deterministic, LLM-free `git ls-files` filtered to test-path conventions, sorted, capped at 200. Never reads file contents |

## Output — the drafted plan, or a raised `QeDraftError`

Reply parsed with the `_extract_json` pattern (fenced ```json block, else the first balanced
`{...}`). Returns `{cases, coverage_notes, plain_summary, question}` (`question` is `""` when the
model asked nothing). **Raises `QeDraftError`** — never returns a placeholder — on: an empty reply,
invalid JSON, empty `cases`, a case missing `name`/`description`/`source`, empty `coverage_notes`,
or empty `plain_summary` (spec decision 8, ADR 0122 §4's posture: the client raises, the caller
decides fail-open).

## Caller behaviour — `cmd_build`

- **Success:** writes/supersedes one `test_plan` packet (`producer="agent"`, `produced_by="qe"`,
  `status="draft"`) and appends one entry to the dossier's Feature Brief
  (`{"gate": "test_coverage", "text": ...}`), wrapped in try/except with `logger.warning` — never
  blocks a build that already succeeded.
- **Failure:** writes **no** packet, sets `FeatureBuildResult.test_plan_error` (a sibling of
  `self_check_error`, never merged), prints `Test plan NOT drafted: <reason>`, and best-effort
  rewrites the already-open PR's body via `integrations/github_pr.append_pr_body_note` (failure
  there is logged only, never fatal).
- Either way, the **VD9 merge-gate backstop is unconditional**: `_admit_ratified_set(dossier_id,
  only_types=("test_plan",))` still requires a **signed** `test_plan` before `feature_build_pr` is
  created — a failed draft leaves the gate exactly as owed as an absent one always was.

## Boundary

Drafting-only (spec decision 3): the QE agent never executes a test and never proposes an
executable command — evidence of a passing run comes from the build's own sandbox, not from this
agent. Never a second ledger: no `dossier_learnings` write, no decision-row write. Opens no gate of
its own — `_HITL_ROWS` carries no `qa_engineering` entry; the human `qa_test_owner` still signs the
same `test_plan` packet type as before this unit, through the same gate.

## Seam — auto persona coverage never signs a model draft (ADR 0201 §2)

`cmd_auto_persona_decision` (unit U17 Session B, `agent_core/cli/dossier.py`) refuses to
auto-approve the `qa_test_owner`/`test_coverage` gate when the dossier's current draft `test_plan`
packet has `produced_by=="qe"` — the gate stays `pending` for a human, whatever the standing-admin
auto-coverage delegation ([ADR 0053](../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md))
would otherwise do.
