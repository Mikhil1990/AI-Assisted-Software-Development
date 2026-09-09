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

**Where this loop stops.** It runs from a feature idea to a merged, tested change and ends there.
[../vision/product-vision.md](../vision/product-vision.md) §1 names *two* sync problems either side of
the code — getting to "what is needed" before it, and getting a built feature deployed and adopted
after it. This system addresses the first and the code itself; the after-the-code half (release
sequencing, ops readiness, security sign-off, rollback) is deliberately out of scope for the wedge and
has no owner in the architecture below.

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
| 2 | **Dashboard/PR consistency** | The hosted approval inbox is the primary decision surface; the PR learns of the decision through the one sticky comment the gate writes on it — never a status check, and never a merge block. See [ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md), narrowed by [ADR 0064](../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md). |
| 3 | **Blast-radius visibility** | Every risky change is scored and explained before a human is asked to decide, not after. |
| 4 | **Learn from failure** | An incident permanently changes what future Change Impact Analysis warns about — the loop closes, it doesn't just log. |
| 5 | **Model/provider agnostic** | Agent logic never assumes one LLM vendor or one cloud — see [02-constraints.md](02-constraints.md). |

## Stakeholders (personas)

The system has no single "human" actor — it has eight named personas, each deciding something
different at a different pipeline stage. See [../product/personas.md](../product/personas.md) for the
full list and [../product/hitl-decision-model.md](../product/hitl-decision-model.md) for exactly who
decides what and whether it's built yet. (`dashboard-spec.md`'s per-persona screen rules are
**superseded** by [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
— every user in an org sees the same four-location shell; do not implement a screen from it.)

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
