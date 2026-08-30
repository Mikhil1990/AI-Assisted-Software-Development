# Personas

Eight named human roles who make decisions through the dashboard
([ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md),
[ADR 0003](../decisions/0003-persona-based-approval-routing.md)). No decision routes to a generic
"human" or "approver" — every approval type states which of these eight it belongs to. Exact routing
per pipeline stage: [hitl-decision-model.md](hitl-decision-model.md). What each persona must (and
must not) see on screen: [dashboard-spec.md](../archive/product/dashboard-spec.md).

> **The system enforces this in exactly one flow (updated 2026-08-27).** `approvals.persona` was built
> by [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
> (migration `0007`) for [phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)'s
> **Feature Dossier** flow, plus the pre-existing `code_correction_pr` escalation. There, a gate can only
> be resolved by the person assigned to that persona slot, **or** by an org admin acting as tier-1b
> substitute decider ([ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5,
> [ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md) §2 —
> unenforced; a substitution is inferred from `resolved_by` ≠ `assigned_to`, not stored). **Everywhere
> else persona routing is still a documentation convention**, not something the code expresses or audits.
> persona↔human assignment is **admin-set** per feature (`POST /api/dossiers/{id}/assignments`,
> phase-b/15 unit S3) from the org roster — it replaced the self-service claim mechanism once the
> `admin｜member` role existed (phase-b/10). `decided_by` was deliberately not added — the existing
> `resolved_by` already records who resolved a gate. See [approval-model.md](approval-model.md) § What the schema does
> not have for what is still missing (`assigned_to`, `expires_at`, `payload`/`thread`, `supersedes`).

> **Auto coverage — tier 3 (phase-b/17 unit S6, [ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)).**
> For the three approvals-backed persona gates (`business_stakeholder`, `product_manager`,
> `qa_test_owner`) an org admin can turn a slot to **auto** for one Feature Dossier
> (`POST /api/dossiers/{id}/auto-delegations`). From then on a covered gate for that persona is
> resolved from a SOTA model's recommendation, **under a standing delegation the admin signed** — the
> decision is the admin's, made in advance: `resolved_by` = the enabling admin, the model rationale is
> recorded on `patch_data`, and the UI renders it visibly differently from an individual sign-off
> (ADR 0038's two binding consequences). No precondition; the admin enables/disables it freely and a
> human can still act on an unresolved gate. Sections 11/12 (Tech Lead / Domain Expert) have no
> `approvals` row and are out of scope. The **paid-consultant tier (ADR 0038 tier 2)** and third-party
> delegation remain deferred with a record — practical fallback order is assigned human → admin
> substitute (1b) → admin-enabled auto.

> **`dashboard-spec.md` is superseded** by [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
> — its per-persona "must show / must not show" rendering rules no longer hold. The link above is to the
> prior information architecture, kept for the record; do not implement a screen from it.

**Legend:** ✅ this persona's decision point exists in the dashboard today · ⬜ not built yet.

## Dev-side

### Developer
**Decides:** Is this patch/PR safe to merge?
**Where:** Approval inbox — patch diff viewer, PR merge action.
**View:** Full technical detail — diff, blast-radius score, `ContextBus` timeline.
**Status:** ✅ built (`code_correction_patch` and `code_correction_pr` approval types).

### Tech Lead
**Decides:** Does this blast-radius-flagged change need escalation, or extra scrutiny before merge?
**Where:** Approval inbox, auto-routed here instead of Developer when blast radius exceeds a
configured threshold (`--require-patch-approval-if-blast-radius-exceeds`).
**View:** Same as Developer, plus the deterministic severity score surfaced prominently.
**Status:** ✅ mechanism exists (the threshold flag), and as of ADR 0022 the `code_correction_pr`
escalation carries `persona = tech_lead`, so the queue *is* persona-labeled for this row. What is still
⬜ is a dashboard concept of "**my** inbox" — there is no `assigned_to`, so the queue is labeled but not
filtered per person.

### Platform Admin
**Decides:** Are prompt/model/workflow changes safe to roll out to every tenant? Do eval regressions
block a promotion?
**Where:** Internal review inbox, separate auth boundary from the other seven personas' tenant inbox
— see [vision/components/platform-operations.md](../vision/components/platform-operations.md).
**View:** Prompt/template registry, eval results, rollout gates — never sees tenant-specific approvals.
**Status:** ⬜ not built — `platform-operations.md` remains a spec, no internal inbox exists yet.

## Product-cycle

### Product Manager
**Decides:** Is this the feature I actually asked for? Does the generated spec/task breakdown match
intent? Answers Feature Planning's clarifying questions.
**Where:** Would be a spec-approval screen ahead of Feature Build starting.
**View:** Simplified — the spec and task breakdown in plain language, not a diff.
**Status:** ⬜ not built — Feature Planning produces a spec today with no dashboard approval step
before Feature Build consumes it.

### Domain Expert
**Decides:** Does this plan correctly handle a business rule or edge case the Product Manager may not
know? Answers Feature Planning's domain-specific clarifying questions.
**Where:** Same clarifying-question loop as Product Manager, routed by question topic.
**View:** The specific clarifying question plus relevant constitution excerpts.
**Status:** ⬜ not built — Feature Planning's clarifying-question mechanism exists in the agent, but
has no dashboard UI distinguishing "ask the PM" from "ask the domain expert."

### QA / Test Owner
**Decides:** Is this change adequately tested before the draft PR is approved to merge?
**Where:** Would be a test-coverage gate on the run detail page, before the Developer's merge
approval.
**View:** Generated tests, coverage delta, sandboxed test run output.
**Status:** ⬜ not built — Feature Build's sandboxed test run
(`agent_core/sandbox.py::run_test_command()`) already produces the pass/fail signal this persona would
review; there's no dashboard screen surfacing it as a distinct approval yet.

### Business Stakeholder
**Decides:** Is this feature worth building, at this priority, before any planning work starts?
**Where:** Would be a scope/priority approval gate upstream of Feature Planning.
**View:** Simplest of all — plain-language feature intent, no technical detail at all.
**Status:** ⬜ not built — nothing today gates Feature Planning on an upstream priority decision;
a feature request goes straight to Feature Planning once submitted.

### UX Designer
**Decides:** Does this change respect the intended UI/UX, for features that touch frontend surfaces?
**Where:** Would be a UI-diff review gate, conditional on the diff touching frontend files.
**View:** Rendered diff or screenshot of the affected UI, not raw code.
**Status:** ⬜ not built — no mechanism today distinguishes "this diff touches UI" to route it here at
all.

## Summary table

| Persona | Decides | Pipeline stage | Status |
|---|---|---|---|
| Developer | Patch/PR merge safety | Post-generation, pre-merge | ✅ |
| Tech Lead | Escalation on high blast-radius changes; ratifies dossier section 11 (Change Impact/Incident Learning) | Post-generation, pre-merge | ✅ persona-labeled (phase-d/06, ADR 0022) — the escalation gate itself (`code_correction_pr`) and the dossier's section-11 ratification are two separate mechanisms sharing this persona |
| Platform Admin | Prompt/template/eval rollout safety | Platform-wide, cross-run | ⬜ |
| Product Manager | Spec matches intent; ratifies dossier sections 01 & 03 | After Feature Planning, before Feature Build | ✅ built for the Feature Dossier flow only (phase-d/06) — general Feature Planning/Build gating still ⬜ |
| Domain Expert | Business-rule correctness; ratifies dossier section 12 (Glossary) | During Feature Planning's clarifying questions | ✅ built for the Feature Dossier flow only (phase-d/06) — general clarifying-question gating still ⬜ |
| QA / Test Owner | Test adequacy; ratifies dossier section 10 (Feature Build evidence) | After Feature Build, before merge approval | ✅ built for the Feature Dossier flow only (phase-d/06) — general merge-approval gating still ⬜ |
| Business Stakeholder | Scope/priority worth building; opens and closes the dossier (go/no-go) | Before Feature Planning starts | ✅ built for the Feature Dossier flow only (phase-d/06) — general Feature-Planning intake gating still ⬜ |
| UX Designer | UI/UX correctness | After Feature Build, for frontend-touching diffs | ⬜ |

## Beyond these eight

These eight are the roles the **near-term dashboard routes decisions to**. They are not a claim that
eight is the complete set of roles a product organization has. The long-term model in
[vision/spec-ontology.md](../vision/spec-ontology.md) needs four more, each accountable for arc42
sections that no persona here owns:

| Persona | Would own | Why it is not here |
|---|---|---|
| **Architect** | Architecture decisions (arc42 02, 04, 05, 06, 08, 09) | Tech Lead today owns *escalation on a flagged change*, which is a narrower job. Nothing owns the decision itself — [open question #11](../vision/open-questions.md) |
| **Security / Compliance** | Non-negotiable constraints; consulted on 02, 07, 08, 11 | Typically the hardest release gate for an enterprise buyer, and absent from every row of [hitl-decision-model.md](hitl-decision-model.md) — [open question #15](../vision/open-questions.md) |
| **SRE / Ops** | Deployment view (07); operability of what ships | The Release path today routes to Developer and Tech Lead; nobody who runs the system in production is consulted — [open question #15](../vision/open-questions.md) |
| **Customer Success / Marketing** | Market-fit feasibility before build, adoption readiness after release | Nothing closes the loop from a shipped release back to adoption feedback — [open question #13](../vision/open-questions.md) |

**None of these is decided.** Adding any of them to this file is a `product/` decision that has not
been made; they are listed so a reader does not mistake "eight" for "all." Note also that the long-term
model treats a persona as a **role, not a person** — one human commonly plays several, which is the
same concern as [approval-model.md](approval-model.md) open question 7 ("small teams will not staff
eight personas").
