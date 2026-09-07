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
files, `product-rules.md`, and any prior clarifying answers.

## Output — `ContextBus.feature_plan`

`FeaturePlanResult.status` is either **`needs_clarification`** (with `questions`) or **`planned`**
(with `spec_plan` and `task_file`).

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
3. `_parse_plan_output()` splits the response into either questions or spec + task file.

## HITL — the largest gap in the system

This block already produces exactly the artifacts three unbuilt persona gates need, and none of
them exist:

| What it produces | Who should decide | Row | Status |
|---|---|---|---|
| `questions` about product intent | Product Manager | [2](../../product/hitl-decision-model.md) | ⬜ |
| `questions` about a business rule | Domain Expert | [3](../../product/hitl-decision-model.md) | ⬜ |
| `spec_plan` + `task_file` | Product Manager | [4](../../product/hitl-decision-model.md) | ⬜ |

`status == "needs_clarification"` is a pipeline pause with no inbox behind it. Nothing routes a
question by topic, and **Feature Build consumes the task file with no approval in between** —
`ContextBus.task_file_content` is passed straight through. Closing this is the single highest-value
next build: the agent-side signal exists, only the approval type and screen are missing.

## Known gaps

- No spec-approval gate before Feature Build (above).
- Clarifying answers have no persistence path — there is no thread model, so a second round of
  questions starts cold.
- Input is plain language only; no Jira/Linear/ADO ticket ingestion.
