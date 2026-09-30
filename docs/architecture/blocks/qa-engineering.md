# Block: QE Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/qa_engineering.py`, called from `agent_core/cli/qe_draft.py::cmd_qe_draft`
(the hosted `qe-draft` job).*

## Purpose

Draft the `test_plan` packet's `cases`/`coverage_notes`/`plain_summary` a human `qa_test_owner`
signs before a build can merge — replacing the regex `_derive_test_cases_from_patch`, which never
reasoned about the diff at all. Unit U17 ([spec phase-b/67](../../constitution/specs/phase-b/67-the-qe-agent-drafts-the-test-plan/spec-plan.md),
[ADR 0200](../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)/
[ADR 0201](../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)),
moved out of `cmd_build`'s self-check by unit U18 ([spec phase-b/68](../../constitution/specs/phase-b/68-the-test-plan-is-drafted-where-the-build-is-reported/spec-plan.md),
[ADR 0202](../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md)).

## Trigger

Not a CLI command run by a developer and not a Claude Code skill — `QeAgent` is **not** a
`BaseAgent` and has no `ContextBus`-shaped `execute(context)` entry point. It runs inline inside
the hosted `qe-draft` job (`agent_core/cli/qe_draft.py::cmd_qe_draft`), queued by `POST /api/runs`
when a `build`/`feature-build` report succeeds with a PR and the reporting dossier ratifies
`qa_test_owner` — never inside the developer's own `agent-cli build` invocation (ADR 0202 §3, the
finding was that self-check kept writing under a local, unhosted tenant on every real feature).
The job skips drafting when a `draft`/`signed` `test_plan` for the dossier already exists (a
sign-then-re-run never stacks drafts).

## Inputs — `QeAgent.draft(spec_payload, patch, brief_text, test_layout, product_risks_text="")`

One class-D `LLMClient.call`, given:

| Input | Source |
|---|---|
| `spec_payload` | the admitted `feature_spec` packet's payload |
| `changed_tests` | 2026-09-30, [ADR 0229](../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) §5 — the PR's own test files, found by `changed_test_files(diff)` over the **whole** PR diff (path regex on folder or file name, `is_test_path`: `tests/`, `__tests__/`, `spec/`, `androidTest/`, `testFixtures/`, `test_*`, `*_test.*`, `*.test.*`, `*.spec.*`, and CamelCase `*Test.kt`/`*Tests.swift`/`*Spec.kt`), their diff hunks as their own prompt section — the tests to review. Deterministic, never a model call |
| `patch` | the rest of the PR diff (the test files' hunks are split out above, so the diff is carried once) |
| `brief_text` | `get_dossier_feature_brief` + `_compose_feature_brief_log`, fail-open to `""` |
| `test_layout` | `list_test_layout(repo_path)` — deterministic, LLM-free `git ls-files` filtered to test-path conventions, sorted, capped at 200. Never reads file contents |
| `product_risks_text` | unit U21 ([ADR 0208](../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §2, 2026-09-24) — the product's baseline §11 text (`db.get_baseline_section(..., "11")`), fail-open to `""`, giving the call something to ground a risk in |

## Output — the drafted plan, or a raised `QeDraftError`

Reply parsed with the `_extract_json` pattern (fenced ```json block, else the first balanced
`{...}`). Returns `{cases, coverage_notes, plain_summary, question, risks}` (`question` is `""`
when the model asked nothing; `risks` defaults to `[]`). **Raises `QeDraftError`** — never returns a
placeholder — on: an empty reply, invalid JSON, empty `cases`, a case missing
`name`/`description`/`source`, empty `coverage_notes`, or empty `plain_summary` (spec decision 8,
ADR 0122 §4's posture: the client raises, the caller decides fail-open). `risks` is informational
(unit U21, VD5) — a malformed entry or one missing `risk`/`why`/`source` is dropped with a warning,
never raised.

## Caller behaviour — `cmd_qe_draft`

- **Success:** writes/supersedes one `test_plan` packet (`producer="agent"`, `produced_by="qe"`,
  `status="draft"`, stashing `_recycle_action="qe-draft"`/`_recycle_argv` for a future R19 recycle)
  and appends one entry to the dossier's Feature Brief (`{"gate": "test_coverage", "text": ...}`,
  plus `"risks": [...]` when the draft named any — unit U21, never signed, [ADR 0196](../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md)).
  Finishes the job's own run `succeeded`.
- **Failure:** writes **no** packet — any refusal before the draft call (no ratified repo
  connection matches the run, no signed `feature_spec`, no GitHub credential) or a raised
  `QeDraftError` from the call itself finishes the job's run `failed` with an `error` string
  (the fail-open marker `_test_coverage_test_plan` reads back, joined on `dossier_id` — never a
  PR-number join), and prints `Error: test plan NOT drafted: <reason>`.
- Either way, the **VD9 merge-gate backstop is unconditional** and lives in `cmd_build`, unmoved:
  `_admit_ratified_set(dossier_id, only_types=("test_plan",))` still requires a **signed**
  `test_plan` before `feature_build_pr` is created — a failed draft leaves the gate exactly as
  owed as an absent one always was.

## Boundary

Drafting-only (spec decision 3): the QE agent never executes a test and never proposes an
executable command — evidence of a passing run comes from the build's own sandbox, not from this
agent. Never a second ledger: no `dossier_learnings` write, no decision-row write. Opens no gate of
its own — `_HITL_ROWS` carries no `qa_engineering` entry; the human `qa_test_owner` still signs the
same `test_plan` packet type as before this unit, through the same gate.

## Seam — auto persona coverage never signs a model draft (ADR 0201 §2)

**Superseded 2026-09-30 by [ADR 0229](../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) §4: QA is always a person.** `qa_test_owner` can no
longer be put on auto, a leftover delegation is ignored, and `cmd_auto_persona_decision` skips any
`test_coverage` gate before any model call. The paragraph below is the record of the narrower rule
it replaced.

`cmd_auto_persona_decision` (unit U17 Session B, `agent_core/cli/dossier.py`) refuses to
auto-approve the `qa_test_owner`/`test_coverage` gate when the dossier's current draft `test_plan`
packet has `produced_by=="qe"` — the gate stays `pending` for a human, whatever the standing-admin
auto-coverage delegation ([ADR 0053](../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md))
would otherwise do.
