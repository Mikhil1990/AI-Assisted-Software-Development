# Block: Feature Planning Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/feature_planning.py`.*

## Purpose

Turn a plain-language feature request into a Spec Plan and a Task File — or, when the request is
underspecified, **ask rather than guess**.

## Trigger

`agent-cli plan` (LLM, headless/CI) or the `feature-planning` Claude Code skill, which uses the
deterministic `agent-cli plan-context` for repo context and reasons in the calling session.

## Inputs

`ContextBus.feature_request` (plain language), Product Understanding context scoped to related
files, `product-rules.md`, `ContextBus.past_incidents`, and any prior clarifying answers.

Incident Learning runs on this path as of
[ADR 0122](../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §5 —
before it, the identical code earned incident citations through `agent-cli impact` and none through
`plan`. The `{{PAST_INCIDENTS}}` slot sits in the prompt's **stable half**, between the PU context
and the feature request: the incidents correlated for a feature do not change between clarifying
rounds, so appending them last would have moved the growing-answers boundary earlier and thrown away
the prefix cache [ADR 0117](../../decisions/0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md) §3
ordered this template to get.

## Output — `ContextBus.feature_plan`

`FeaturePlanResult.status` is either **`needs_clarification`** (with `questions`) or **`planned`**
(with `spec_plan` and `task_file`).

Unit A7 ([ADR 0114](../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md), 2026-09-12) adds, in addition to those fields, never in their place:

- On `planned`: `plain_summary: str` (a few sentences for whoever signs the artifact without reading
  the spec) and `alternatives: List[{alternative, why_not}]` (zero to three rejected approaches).
- On a `questions[i]` entry: an **optional** `options: List[{text, recommended}]` — present only when
  the model offered a small set of plausible answers, absent (never `[]`) otherwise. At most one
  option carries `recommended: true`; it is never preselected as the answer.

## Algorithm

1. Scope context to files plausibly related to the request; `_full_rules_fallback()` supplies the
   complete `product-rules.md` when scoping finds nothing to narrow on.
2. Prompt the LLM under these standing rules. They are authored once as
   `agent_core/agents/feature_planning.py::SHARED_RULES` and `scripts/render_agent_rules.py` renders
   them verbatim into `claude_plugin/skills/feature-planning/SKILL.md`, so the native skill path
   reasons under the same set — the "Scope is settled upstream" rule reached that path for the first
   time on 2026-09-07 (unit D14 / ADR 0106):
   - **Progressive clarification, not a questionnaire** — at most 2–3 targeted questions, asked only
     when the missing information would produce a bad plan (unclear scope, missing acceptance
     criteria, or a conflict with product rules). Never ask what the context already answers.
   - **Scope is settled upstream** — the request arrived through the admission boundary (unit D11 /
     D13), so clarification is about *how* to build it, never *whether* to. Added 2026-09-07.
   - **The repo profile is the execution contract** — the `Product rules / constitution` block is the
     target repo's `.sdlc-agent*/AGENTS.md` (unit D9 / ADR 0096), and it wins over any convention the
     model would otherwise assume. Added 2026-09-07.
   - **Stack-agnostic** — the target repo may be in any language; assume no framework, build tool or
     layout the context does not show. Added 2026-09-07.
   - **Ground every claim in the provided context** — do not invent files, modules, or endpoints
     that aren't in the Product Understanding context.
   - **The plain-language summary and alternatives are additive, never a substitute** for the Spec
     Plan and Task File (unit A7, [ADR 0114](../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)). Added 2026-09-12.
   - **Options are offered only when a question has a small set of plausible answers** — never on an
     open-ended question, and never an option the model would not itself accept as the answer (unit
     A7). Added 2026-09-12.
3. `_parse_plan_output()` splits the response into either questions or spec + task file. Format B's
   two new headings (`## Plain-language summary`, `## Alternatives considered`) are placed before
   `## Spec Plan` and parsed by their own regexes, bounded by the next `##` heading — so
   `SPEC_RE`/`TASK_RE` never swallow them. A malformed `Alternatives` line or a stray option line
   before any question **degrades with a logged warning — the parse never raises and no question is
   dropped**; more than one option marked `(recommended)` keeps the first and unmarks the rest.

## HITL

This block produces exactly the artifacts three persona gates need:

| What it produces | Who should decide | Row | Status |
|---|---|---|---|
| `questions` about product intent | Product Manager | [2](../../product/hitl-decision-model.md) | ✅ built — `planning_question` gate (unit D16, [ADR 0108](../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md), 2026-09-08) |
| `questions` about a business rule | Domain Expert | [3](../../product/hitl-decision-model.md) | ✅ built — same gate, one row per target persona |
| `spec_plan` + `task_file` | Product Manager | [4](../../product/hitl-decision-model.md) | ✅ built — `feature_spec_build` gate |

On a **dossier-bound** run, `status == "needs_clarification"` no longer dead-ends: `FeaturePlanningAgent`
tags each question with its target persona, and `cmd_plan` opens one `planning_question` approval per
persona (routed through `dossiers.claims_json`, then a level-1 signer, then an org-admin substitute).
The reviewer answers in the Inbox; when the run's last `planning_question` resolves, planning is
**re-enqueued as a new job** with `--clarifying-answers` — the orchestrator never suspends a live
process ([ADR 0108](../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §5).
A headless / CI `agent-cli plan` with no `--dossier-id` is unchanged: questions to stdout, run ends
`pending_clarification`, exit 0.

## Known gaps

- No spec-approval gate before Feature Build — **closed** (`feature_spec_build`, phase-2/04).
- ~~Clarifying answers have no persistence path~~ — **closed** for dossier-bound runs (unit D16): the
  Q&A rides `approvals.patch_data`, and each round's questions/answers are merged into one
  `--clarifying-answers` file, so a second round no longer starts cold. Rounds are surfaced and
  never capped ([ADR 0108](../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §6).
- Input is plain language only; no Jira/Linear/ADO ticket ingestion.
