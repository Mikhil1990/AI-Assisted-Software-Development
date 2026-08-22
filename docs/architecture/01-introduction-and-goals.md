# 1. Introduction and Goals

*arc42 section 1. Describes the system **as it is being built now** — the six-agent closed loop plus
dashboard-first HITL (the "wedge"). For the long-term ~20-agent multi-cloud vision, see
[../vision/objective.md](../vision/objective.md).*

## Requirements overview

The system understands, plans, builds, and safeguards changes to a software repository, and puts a
human in control of every consequential decision through a dashboard — not a company brain that only
answers questions, but a closed loop that goes from a feature idea to a merged, tested change, with
named people approving each step:

1. **Understand** — build a repo knowledge substrate (dependency graph, business rules, past
   incidents) that every other agent draws on. (Product Understanding)
2. **Plan** — turn a plain-language feature request into a spec and task breakdown, asking
   clarifying questions rather than guessing. (Feature Planning)
3. **Build** — implement an approved task file, self-check the diff, and open a draft PR.
   (Feature Build)
4. **Predict impact** — score blast radius and risk on any diff before merge. (Change Impact
   Analysis)
5. **Learn** — correlate incidents back to the commits/PRs that caused them, and feed that history
   into future impact analysis. (Incident Learning)
6. **Correct** — when a risky change matches a past incident, propose the safeguard as a patch
   rather than only warning. (Code Correction)
7. **Decide** — surface every one of the above to the right person, in a dashboard first (PR kept in
   sync as a secondary surface), so nothing merges without an explicit human decision.

**Why this, not the broader platform first:** the full ~20-agent platform
([../vision/objective.md](../vision/objective.md)) competes head-on with well-funded incumbents
(Devin, Cursor, Sourcegraph, CodeRabbit) on their strongest ground — generic coding agents. The
differentiated, cheaper-to-prove angle is the governance/audit/learning loop: an agent set that
connects past incidents to future changes, and puts a human-in-the-loop dashboard at the center of
every decision instead of scattering approvals across PR comments and bare `gh` commands.

## Quality goals

| Priority | Quality goal | Why it matters here |
|---|---|---|
| 1 | **Human stays in control** | No auto-generated patch, spec, or code change reaches `main` without an explicit approval from a named persona. See [10-quality-requirements.md](10-quality-requirements.md) and [../product/hitl-decision-model.md](../product/hitl-decision-model.md). |
| 2 | **Dashboard/PR consistency** | The dashboard is the primary decision surface; the PR must never show a different state than the dashboard. See [ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md). |
| 3 | **Blast-radius visibility** | Every risky change is scored and explained before a human is asked to decide, not after. |
| 4 | **Learn from failure** | An incident permanently changes what future Change Impact Analysis warns about — the loop closes, it doesn't just log. |
| 5 | **Model/provider agnostic** | Agent logic never assumes one LLM vendor or one cloud — see [02-constraints.md](02-constraints.md). |

## Stakeholders (personas)

The system has no single "human" actor — it has eight named personas, each deciding something
different at a different pipeline stage. See [../product/personas.md](../product/personas.md) for the
full list, [../product/hitl-decision-model.md](../product/hitl-decision-model.md) for exactly who
decides what and whether it's built yet, and [../product/dashboard-spec.md](../product/dashboard-spec.md)
for what each of them must see on screen.

| Role | One-line concern |
|---|---|
| Developer | Is this patch/PR safe to merge? |
| Tech Lead | Does this blast-radius-flagged change need escalation? |
| Platform Admin | Are prompts/templates/eval rollouts safe for every tenant? |
| Product Manager | Is this spec what I actually asked for? |
| Domain Expert | Does this plan handle the business rule correctly? |
| QA / Test Owner | Is this change adequately tested? |
| Business Stakeholder | Is this worth building, at this priority? |
| UX Designer | Does this change respect the UI/UX we intend? |
