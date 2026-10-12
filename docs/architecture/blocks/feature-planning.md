# Block: Feature Planning Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/feature_planning.py`.*

## Purpose

Turn a plain-language feature request into a Spec Plan and a Task File — or, when the request is
underspecified, **ask rather than guess**.

## Trigger

`agent-cli plan` (LLM, headless/CI) or the hosted Analysis/Design job. The `feature-planning` Claude Code
skill was retired in plugin 0.7.0 (spec phase-b/93, ADR 0252 §9); older plugins still carry it.

## Inputs

`ContextBus.feature_request` (plain language), Product Understanding context scoped to related
files, `product-rules.md`, `ContextBus.past_incidents`, and any prior clarifying answers.

Every planning run (`plan` full/analysis/design and `level-2`) with a repo connection also reads
the runtime-context bundle once, before Product Understanding, through
`agent_core/cli/run_inputs.py` ([ADR 0238](../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md),
spec phase-b/87): the repo profile and session digest are written into its tree, and the repo
docs, feature brief, intake answers, learnings and session digests fill their own prompt slots
under per-input character caps. The prompt order stays static-first: rules → repo docs → PU
context → incidents → brief → answers → learnings → digests → Analysis handover → request. What
the run read (or why an input was left out) is stored as `context_manifest` on the `feature_spec`
packet. If the bundle cannot be read, the run fails before any model call and records
`run_inputs_error` on the dossier.

[ADR 0261](../../decisions/0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md)
(spec [phase-b/96](../../constitution/specs/phase-b/96-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request/spec-plan.md)):
the hosted and DB-direct runs (level-2, Design, a local `plan`) do not read the repo docs in cap order. They choose
pages from the bundle's table of contents (`repo_docs_toc`): a rule marks the fixed pages, the folder pages of the parts
the brief names and the pages those link to, and one small pick call adds or removes pages. The chosen pages are read
whole, never cut. The plan may ask for more pages once (`## Pages still needed`); those are fetched and the plan runs
once more. The choice is saved per request and repo (`repo_docs_choices`), so a re-run, a questions round and Design
reuse it with no pick call. The reading pass runs for repo docs only when the chosen pages are a surplus over the slot.
The manifest row lists the chosen pages with a reason and the pages not chosen; the request page shows both under
"What this run read". Sizes and limits are in the spec. `plan-context` is unchanged.

[ADR 0247](../../decisions/0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md):
the prompt also carries the security reviewer's constraints and the UX designer's intent (Design ends its Spec Plan with
`### Required checks`, appended verbatim by `plan_build` if the model omits it), the repo's own build/test command
pages, and — for a surplus only (text past a cap; for repo docs, chosen pages past the slot, ADR 0261) — notes from a
surplus reading pass (`FeaturePlanningAgent._read_overflow`, 20,000 characters per surplus call). Design writes its own `## Design risks` into `feature_spec.payload.design_risks`.

[ADR 0248](../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md):
the reading pass also reads the repo profile past its cap, and a linked command page rides whatever its size. Every
`## AI choices` rule tells the model to obey any condition the person wrote after "AI can decide" (the answer line
keeps the person's words), and the AI's pick (`delegated_to_ai`, `ai_choice`) is kept on the stored spec. Since
2026-10-04 each `## AI choices` line cites the delegated answer's id (`- <question> — closed by: <id> — ai chose:
<pick>`); `attach_ai_choices` matches a pick by that id, then by question text, then pairs the single leftover pick with
the single leftover delegated row. A pick that is "AI can decide" again is dropped. The native
path's `plan-context` carries `build_commands`, `gate_conditions` and `not_in_slots` (the text past each cap), and the
skill requires the same `### Required checks` and final Verify task.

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
- On `planned`: `risks: List[{risk, why, source}]` (unit U21, [ADR 0208](../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §2, 2026-09-24) —
  parsed from an optional `## Risks` section, grounded only in the past incidents, the touched
  blocks, or the spec itself; a row without a `source` is dropped at parse time with a warning.
  Empty when the model named none. Carried onto `feature_spec_payload["risks"]` (omitted when
  empty) and signed with the spec.
- On a `questions[i]` entry: `options: List[{text, recommended}]` — since [ADR 0239](../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md) §1 every
  question carries one recommendation (two to four options on a choice question, exactly one — the
  proposed answer — on an open-ended one). A reply that offers none still parses: the key is absent
  (never `[]`) and the question opens. At most one option carries `recommended: true`; it is never
  preselected as the answer.
  Since spec phase-b/98 ([ADR 0263](../../decisions/0263-each-question-option-carries-its-workflow-diagram-and-two-lines-written-by-the-same-call-that-writes-the-question.md)) an option may also carry `flow` (a workflow diagram,
  kept as written), `users` and `trade_off`, read from `users:` / `trade_off:` lines and a
  ```` ```flow ```` fence under the option line; inside a fence no line is a question, option or heading.
  A `decisions_required` row may carry the same `options` (VD3).

## Algorithm

1. Scope context to files plausibly related to the request; `_full_rules_fallback()` supplies the
   complete `product-rules.md` when scoping finds nothing to narrow on.
2. Prompt the LLM under these standing rules. They are authored once as
   `agent_core/agents/feature_planning.py::SHARED_RULES` and `scripts/render_agent_rules.py` renders
   them verbatim into the (now retired, plugin ≤ 0.6.x) `feature-planning` skill; the render target was removed in spec phase-b/93 and the rules stay here for the hosted run — the native skill path reasoned under the same set — the "Scope is settled upstream" rule reached that path for the first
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
   - **Every question carries one recommended answer** — two to four options on a choice question, one
     proposed answer on an open-ended one, and never an option the model would not itself accept as
     the answer (unit A7, amended by [ADR 0239](../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md) §1 on 2026-10-01; the rule lives in
     `GATE_QUESTION_RULES_TEXT`).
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
| `spec_plan` + `task_file` | Tech Lead ([ADR 0151](../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1; was Product Manager) | [4](../../product/hitl-decision-model.md) | ✅ built — `feature_spec_build` gate; "mark ready to build" signs the plan and queues no build (ADR 0152 §4, 2026-09-17) |

On a **dossier-bound** run, `status == "needs_clarification"` no longer dead-ends: `FeaturePlanningAgent`
tags each question with its target persona, and the questions submit through
`agent_monitoring.plan_submissions.submit_plan` (unit R19, ADR 0152 §3, spec phase-d/30 `tasks/07` —
moved from `plan_build.py`, not copied) to open one `planning_question` approval per persona (routed
through `dossiers.claims_json`, then the level-1 signer — the Product Manager since ADR 0151 — then an
org-admin substitute; only the tagged persona or an admin may answer).
The reviewer answers in the Inbox; when the run's last `planning_question` resolves, planning is
**re-enqueued as a new job** with `--clarifying-answers` — the orchestrator never suspends a live
process ([ADR 0108](../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §5).
A headless / CI `agent-cli plan` with no `--dossier-id` is unchanged: questions to stdout, run ends
`pending_clarification`, exit 0.

**Submitting the plan (unit R19, ADR 0152 §3/§6, spec phase-d/30 `tasks/07`):** `_run_feature_planning`
(the `cmd_plan`/`cmd_level_2` shared helper) submits the drafted spec through `submit_plan` — DB-direct
with `identity=None` on a hosted worker or a bare local/CI run (no persona check, an automatic
trigger), or over HTTP (`POST /api/runtime/plan-submissions`, drafting-persona checked, pre-flighted
via `?check_only=true` **before the LLM client is constructed**) when `AGENT_PLATFORM_PAT` is set on a
developer's machine. In plugins ≤ 0.6.x the `feature-planning` **skill**'s natively-drafted plan (no `agent-cli plan`
subprocess) submits the same way through `agent-cli submit-plan` — the in-chat confirmation of the
draft is no longer the approval (ADR 0107 §3); the Tech Lead marks it ready in the app. A resubmission
carrying `supersedes_packet_id` (`--supersedes-packet-id` on `agent-cli plan`/`submit-plan`) supersedes
the named packet and withdraws its still-open approval (`pending` or `rejected`).

## Known gaps

- No spec-approval gate before Feature Build — **closed** (`feature_spec_build`, phase-2/04).
- ~~Clarifying answers have no persistence path~~ — **closed** for dossier-bound runs (unit D16): the
  Q&A rides `approvals.patch_data`, and each round's questions/answers are merged into one
  `--clarifying-answers` file, so a second round no longer starts cold. Rounds are surfaced and
  never capped ([ADR 0108](../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §6).
- Input is plain language only; no Jira/Linear/ADO ticket ingestion.
