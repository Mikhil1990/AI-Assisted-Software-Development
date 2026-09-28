# HITL Decision Model

> **Not the product constitution.** This folder (`docs/product/`) is who decides what on *this*
> platform. How agents work in this tree is
> [`docs/constitution/product/`](../constitution/product/README.md). Customer onboarding must not
> copy either folder — [future-activities.md](../vision/future-activities.md) D and F.

The operational routing table: which pipeline stage produces a decision, which persona
([personas.md](personas.md)) it routes to, what they see, and whether it's built. This is the concrete
answer to "how does the dashboard know who to ask" — every new approval type added to the system
should be a new row here before it's a new row of code.

**Companion documents:** [approval-model.md](approval-model.md) is the data structure and state
machine behind every row here (including what happens on **reject**);
[dashboard-spec.md](../archive/product/dashboard-spec.md) is the screen each row needs and the order to build them in.

> **Who approves what is [ADR 0151](../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1 — built 2026-09-17** (unit R19, spec [phase-d/30](../constitution/specs/phase-d/30-r19-server-reads-claude-code-submits/spec-plan.md) session A, `tasks/01`+`tasks/02`). Every step has one owning persona; only that persona or the org admin acts on it — everyone else gets `403` on all six verbs — and **never through an API token** (a decision needs a browser session). Level-1 is the **Product Manager's** alone and ratifies dossier §03, so the PM's `feature_spec` §03 gate no longer opens (a legacy pending one still resolves); row 4's plan approval is the **Tech Lead's** "mark ready to build", which signs the plan and queues no build; the merge gates, `pr_review`, `code_correction_patch` and `policy_guardrail` are the **Tech Lead's**; `profile_ratification` is the PM's; a `section_ratification` is its section's accountable persona's. A gate with no dossier resolves its owner through the org-level role slot (Settings → Org roles: `tech_lead`, `product_manager`, `architect`, `sre_ops`). Where a row below still names another persona, ADR 0151 §1 wins.

**Legend:** ✅ built · ⚠️ partially built · ⬜ not started.

| # | Pipeline stage | Decision | Persona | Dashboard screen | Status |
|---|---|---|---|---|---|
| 1 | Before Feature Planning starts | Is this feature worth building now, at this priority? | Business Stakeholder | The `feature_scope` gate (dossier §01) now also renders an **advisory RICE score** — (Reach × Impact × Confidence) ÷ Effort, versioned per dossier, never a threshold or a block (unit D12, [ADR 0102](../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §4/§5, spec [phase-d/21](../constitution/specs/phase-d/21-decision-verbs-and-feature-scoring/spec-plan.md) `tasks/04`); kept a separate object from Change Impact's risk score. Reach is human-only, Impact/Confidence/Effort are agent-derived and human-editable | ⬜ (mechanism ✅, dedicated screen still the generic section row) |
| 2 | During Feature Planning | Answer a clarifying question about product intent | Product Manager | The `planning_question` gate — a question thread on the approval card, with one answer field per question and the round number shown (unit D16, [ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)); tagged `[product_manager|product_intent]` since unit U16 ([ADR 0197](../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)) | ✅ **built** — unit D16, spec [phase-d/25](../constitution/specs/phase-d/25-the-clarifying-question-is-a-routed-gate/spec-plan.md), 2026-09-08 ([ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)) |
| 3 | During Feature Planning | Answer a clarifying question about a business rule/edge case | Domain Expert | Same gate, **one approval per target persona** — Feature Planning tags each question `[persona|kind]`, so a Domain Expert's edge-case question never lands in a Product Manager's queue (unit D16, [ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §1); tagged `[domain_expert|business_rule]` since unit U16 ([ADR 0197](../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)), machine-enforced — a `business_rule`-kind question can never route to another persona | ✅ **built** — unit D16, spec [phase-d/25](../constitution/specs/phase-d/25-the-clarifying-question-is-a-routed-gate/spec-plan.md), 2026-09-08 ([ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)) |
| 4 | After Feature Planning produces a spec | Is this plan ready to build? ("Mark ready to build" signs the plan and queues nothing — ADR 0152 §4) | Tech Lead (was Product Manager until ADR 0151) | *(new)* Spec approval screen | ✅ **screen — built 2026-09-11** (unit S7, [ADR 0113](../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md), spec [phase-b/37](../constitution/specs/phase-b/37-the-signer-sees-what-they-sign/spec-plan.md) `tasks/01`–`03`): the `feature_spec_build` card renders the spec as formatted markdown (`tasks/01`); the dossier `feature_spec` gate (section 03) and the packet Sign control both render the latest non-superseded `feature_spec` packet through the shared `PacketContents` — summary, the spec markdown, acceptance criteria, out-of-scope, the raw payload behind a closed disclosure (`tasks/03`) |
| 5 | Immediately before Feature Build's draft PR opens its merge gate, when `qa_test_owner` is ratified | Is test coverage adequate? — the agent may **draft** a `test_plan` from the tests it wrote, only a human **signs** it | QA / Test Owner | The existing `feature_build_pr` approval **is** the gate (no new screen, no new approval type — unit D13, [ADR 0103](../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4, VD8/VD9); signing happens via `POST /api/packets/{id}/sign` | ✅ mechanism (unit D13, spec [phase-d/22](../constitution/specs/phase-d/22-the-admission-boundary-reaches-every-gate/spec-plan.md) `tasks/03`); ✅ **screen — built 2026-09-11** (unit S7, [ADR 0113](../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1, spec [phase-b/37](../constitution/specs/phase-b/37-the-signer-sees-what-they-sign/spec-plan.md) `tasks/03`): the Dossier's packet list Sign control (unit D10) now shows the `test_plan`'s cases and coverage notes through `PacketContents` before Sign |
| 6 | After Feature Build opens a draft PR, if UI files touched | Does this respect intended UI/UX? | UX Designer | The `ui_review` gate — the PR plus the matched UI paths. **Distinct from row 12's `ux_intent`**: that one is a packet admitted *before* the build and ratifies the input intent; this one ratifies the diff that came out. `cmd_build` opens it and creates **no** `feature_build_pr`; approving it is what creates the merge gate (unit D17, [ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §3/§4) | ✅ **built** (unit D17, spec [phase-d/26](../constitution/specs/phase-d/26-ui-review-and-security-compliance-gates/spec-plan.md) `tasks/02`+`tasks/03`, 2026-09-08) |
| 7 | After Change Impact Analysis scores a diff, if blast radius exceeds threshold | Escalate for extra scrutiny before merge? | Tech Lead | **Retired** — the `code_correction_pr` escalation gate (once `persona = tech_lead`, [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)) has no producer since [ADR 0180](../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md); a legacy pending row is resolved by an org admin | ⬜ retired |
| 8 | After Code Correction generates a patch (`code_correction_patch`; the opt-in producer was retired by ADR 0180 — see map/03 R3) | Apply this patch to the repo? | Tech Lead (ADR 0151 §1) | Approval inbox — patch diff viewer | ✅ |
| 9 | After apply/test/push (draft PR ready — `feature_build_pr`) | Merge this PR? | Tech Lead (ADR 0151 §1) | Approval inbox — PR approval | ✅ |
| 10 | Any time | Resolve with any of the **six verbs** (any of the above): `approve`, `approve_with_conditions`, `reject`, `kill`, `hold`, `recycle` — not reject alone (unit D12, [ADR 0102](../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §1) | Same persona as the row being resolved | The verb UI on every approval card (`DecisionActions`, Approvals inbox and each dossier gate row) — reason mandatory for `reject`/`kill`/`recycle`, `recycle` behind its own confirmation naming the re-running agent, conditions free-text on `approve_with_conditions`, `hold` leaves the row queued and ageing | ✅ (mechanism); ⬜ (rows 1–6 don't exist to resolve yet) |
| 11 | After Infrastructure / DevOps produces a `ChangeProposal` (Track C — cloud config change, pipeline re-run, new pipeline) | Is this plan sanctioned to run? (approval records sanction — it applies nothing; a human runs the commands) | SRE / Ops (org-scoped slot, [ADR 0063](../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md); org admin substitute per [ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)) | Approval inbox — `cloud_change` gate, proposal JSON in `patch_data` | ✅ gate (R7; [ADR 0057](../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) / [ADR 0061](../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)); ✅ **card** — built 2026-09-11 (unit S7, [ADR 0113](../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md), spec [phase-b/37](../constitution/specs/phase-b/37-the-signer-sees-what-they-sign/spec-plan.md) `tasks/02`): `Approvals.tsx` now has an `isCloudChange` branch rendering the stored `ChangeProposal` — summary, risk, rationale, each command in a copy-only `CopyBlock`, the read-only checks, the `iac_patch` as a diff, rollback, the recorded verification, the raw proposal behind a closed disclosure; a per-resource plan view stays unit R18, not S7 |
| 12 | On level-1 approval, if `ux_designer` is in the ratified persona set | Does this feature's UX intent hold? | UX Designer (dossier vocabulary only — [ADR 0100](../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1, VD13; no `ALLOWED_ORG_PERSONAS` slot) | Dossier — `ux_intent` gate (section-less; a `ux_intent` packet type is its hand-off) | ✅ (unit D10, spec [phase-d/19](../constitution/specs/phase-d/19-typed-handoff-packets/spec-plan.md) `tasks/06`) |
| 13 | On level-1 approval, if `security_compliance` is in the ratified persona set | Does this feature respect our non-negotiable constraints? | Security / Compliance | Dossier — the `security_review` gate (section-less, exactly `ux_intent`'s shape). Ratifies **no** arc42 section: dossier sections are `01/03/10/11/12`, and 02/07/08 are product-scoped *baseline* sections, so the roster's "consulted on arc42 02, 07, 08" describes a **deferred** product-brain consultation, not this gate ([ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §1/§2) | ✅ **built** — unit D17, spec [phase-d/26](../constitution/specs/phase-d/26-ui-review-and-security-compliance-gates/spec-plan.md) `tasks/01`, 2026-09-08 ([ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §1). Section-less `security_review` gate on `RATIFIED_PERSONA_APPROVAL_GATE`; it holds the dossier close while pending, verified both ways. No migration |
| — | Cross-cutting, not tied to a run | Approve a prompt/model/workflow change for all tenants | Platform Admin | *(new)* Internal review inbox, separate auth boundary | ⬜ |

## What this table becomes, long-term

Every row here is a **gate on an agent's output**. [vision/spec-ontology.md](../vision/spec-ontology.md)
reframes the same decisions as **review edges on arc42 document sections** — row 5 is QA's blocking
edge on section 10 (Quality Requirements), row 6 is UX's on 03/08, row 7 is Tech Lead's on 11 (Risks).
The practical differences are that a document can be reviewed *before* code exists, and that a change
upstream can mark a signed decision stale rather than leaving it silently wrong.

Nothing about that is scheduled, and this table stays the operational truth for the near-term system.
Recorded here only so the two models are known to be the same decisions at different scopes — see
[vision/open-questions.md](../vision/open-questions.md) #11–#16.

**Hosted tenants get the same gates** — built (unit R11, 2026-08-31, [ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)): a hosted run pauses on the same dashboard approvals a local run does.

## Dashboard ↔ PR sync rule

Every row above, once built, follows [ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md):
the dashboard approval is authoritative and pushes state to the PR (comment, status check, or
draft→ready transition). A PR-side action does not currently push back to the dashboard — flagged as
an open gap in [../architecture/11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md),
not silently assumed bidirectional.

## Reading this table

Rows 8–9 are the Developer's patch/PR approval path already built in `agent_monitoring/`. Rows 1–6 are
the concrete gap between the old "company brain" scope and the new "full execution with product-cycle
personas" scope: the pipeline stages that would produce these decisions largely already exist in the
agents (Feature Planning's clarifying questions, Feature Build's test run), they just have no dashboard
screen surfacing them as a distinct, persona-routed approval yet. Building rows 1–6, in roughly that
order, is what closes the gap this restructure was written to make visible.

**Update 2026-08-27 — rows 1, 4 and 5 now exist inside one flow.**
[phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)'s **Feature
Dossier** ([ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
built `feature_scope` (Business Stakeholder — row 1, plus the closing go/no-go), `feature_spec` (Product
Manager — row 4), and `test_coverage` (QA / Test Owner — row 5) as blocking, persona-gated ratifications
on dossier sections, and populated row 7's persona. **The rows above stay ⬜** because they describe
these gates on the *general* pipeline — an ordinary Feature Planning or Feature Build run outside a
dossier still has no persona gate. ~~Rows 2, 3 and 6 (Business Stakeholder intake, Domain Expert
clarification, UX Designer diff review) have no equivalent in the dossier flow either~~, though the
dossier does give Domain Expert a section-12 ratification. Making any of these general is a separate
decision, per ADR 0022's own scoping.

> **Corrected 2026-09-08 (units D16 + D17, [ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
> + [ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)):**
> rows **2, 3 and 6** now *all* have a dossier-flow equivalent, so the strikethrough sentence no
> longer holds for any of them. Rows 2/3: a dossier-bound `agent-cli plan` run that asks a clarifying
> question opens a `planning_question` approval per target persona, routed through
> `dossiers.claims_json`, and the answer re-invokes planning as a new job (unit D16). **Row 6: a
> dossier-bound `agent-cli build` whose diff is UI-touching (frozen rule) and whose ratified set
> includes `ux_designer` opens a `ui_review` approval — `cmd_build` creates no `feature_build_pr`,
> and approving `ui_review` is what opens the merge gate** (unit D17, spec phase-d/26, built
> 2026-09-08). The strikethrough above is left visible so the history reads straight.

**Update 2026-08-30 — persona coverage fallback, tier 3 (phase-b/17 unit S6, [ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)).**
When the person who holds a dossier persona slot will not act, coverage falls back in this order:
**(1) the assigned human → (1b) an org admin as substitute decider** ([ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5,
built by S3) **→ (3) admin-enabled auto** (S6). Tier 3: for `feature_scope`/`feature_spec`/`test_coverage`
only, an admin turns the slot to *auto* for one feature; a background job (`agent-cli
auto-persona-decision`) produces a model recommendation and resolves the gate through the same
`approve_approval`/`reject_approval` path a human uses, attributed to the enabling admin and rendered
distinctly. Fail-closed — a model error leaves the gate pending. **Tier 2 (paid consultant)** stays
deferred with a record — it is an operational commitment, not a coding decision.

**Update 2026-09-06 — the dossier persona set is computed per feature and ratified at level 1
(unit D10, [ADR 0100](../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md), spec [phase-d/19](../constitution/specs/phase-d/19-typed-handoff-packets/spec-plan.md) `tasks/06`).**
Rows 1–6 above are **no longer a fixed pipeline of gates every dossier passes through** — they are
now the *vocabulary* a per-feature computation draws from. Product Understanding computes, over-
inclusively, which of `{business_stakeholder, product_manager, qa_test_owner, ux_designer, tech_lead,
domain_expert}` a feature needs; the **Architect ratifies that set at the existing `level_1_decision`
gate** (adding or removing personas), and **only then** do the persona gates open — `feature_scope`
(§01), `feature_spec` (§03), `test_coverage` (§10), the new `ux_intent` gate (row 12), and the §11/§12
status flips — one per ratified persona. `feature_scope`/`feature_spec` moved from opening at dossier
creation to opening on level-1 approval. **An empty ratified set is legal**: it opens zero persona
gates and the dossier still reaches close via the close-time go/no-go (assigned to the Architect
fallback signer when `business_stakeholder` is not ratified). Because every persona gate is now
**conditional** on the ratified set, [ADR 0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7's cap of **two** unconditional human touchpoints (level-1 and the close-time go/no-go) is preserved,
not raised — `ux_designer` adds no sixth unconditional gate. Auto coverage (S6) is unchanged in
mechanism and narrowed in reach: a standing delegation resolves a gate only for a persona the ratified
set actually required. A materially changed feature may re-run the pass, opening a **superseding**
`level_1_decision`; already-resolved gates stay resolved, gates for dropped personas are `withdrawn`
(never deleted), and nothing downstream regenerates.

**Update 2026-09-07 — the work request and its kind; level-1's eligible signer widens (unit D15,
[ADR 0104](../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md),
spec [phase-d/23](../constitution/specs/phase-d/23-the-work-request-and-its-kind/spec-plan.md)).**
Any org member — not only an admin — can now raise a **work request**: free text plus a **kind**
(`feature · enhancement · bug · incident · security · tech_debt · hotfix · compliance · other`),
through a "Raise a request" surface rather than only the repo-settings "Open Dossier" button. That
write-up **is** the `level_1_decision` approval — its `patch_data.dispatch` carries `request_text`,
`work_kind` and `requested_by` alongside the computed persona set, so intake adds no third mandatory
stop (ADR 0094 §7 still holds at two). The kind is a **seed**, not a rule: it is one more labelled
input to `compute_required_personas`, never a lookup table mapping kind → persona set (VD3) — a
`security` kind does not by itself add `security_compliance` to the proposed set, it only tells the
same over-inclusive pass what sort of change this is. **The sentence above — "the Architect ratifies
that set" — is now imprecise**: `level_1_decision` is resolvable by any ONE of `architect`,
`product_manager` or `tech_lead` (plus the org-admin substitute), never all three at once. The
signer may also correct the kind before approving (written back to `dossiers.work_kind`, recorded like
the persona set's own `history`; never re-runs the LLM pass — the hosted app never executes, ADR 0015).
**The requester may not resolve their own level-1 decision**, even as an org admin acting as
substitute — the same rule as the existing self-raise refusal on urgency (row 10's verb UI).

**Update 2026-09-08 — rows 2, 3, 6 and 13 built** (units D16/D17, [ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) / [ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md); details in the rows above and those ADRs).

**Update 2026-09-15 — every architecture sign-off has an owner (unit U2, [ADR 0134](../decisions/0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md)
§3, spec [phase-b/40](../constitution/specs/phase-b/40-the-understanding-journey/spec-plan.md) `tasks/03`). Built 2026-09-15.**
Opening a `section_ratification` used to resolve `assigned_to` only for `sre_ops`, so a sign-off on
sections 01/03 (`product_manager`) or 12 (`domain_expert`) — personas with no org-wide slot — landed in
nobody's queue. Every persona now resolves through the same `_resolve_org_persona_assignee`: its org
slot if one exists, else **the earliest org admin as substitute** ([ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)).
**Who may sign is unchanged** — `_require_section_ratification_approver` is untouched, `sre_ops`-gated
and self-service for every other persona; this changes whose queue the request appears in, nothing else.
Org-wide product-manager and domain-expert slots stay a later unit. Separately, two routes tightened to
admin-only on the server: a profile answer whose field writes through to `org_runtime_config` (ADR 0045 —
a member answering it was writing workspace configuration), and `POST /api/products/{id}/import`.

**Update 2026-09-11 — the cards, not the gates (unit S7, [ADR 0113](../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md),
spec [phase-b/37](../constitution/specs/phase-b/37-the-signer-sees-what-they-sign/spec-plan.md)). Built 2026-09-11.**
Every row above is a gate on an agent's output, and on 2026-09-11 four of them were found asking a
person to sign something their screen does not show: the `cloud_change` card (row 11), the packet
Sign control (rows 4/5), a first `section_ratification`, and the dossier `feature_spec` gate (row 4).
ADR 0113 makes *"a sign control never renders without the artifact it signs"* a rule every gate
inherits (it is now rule 6 of [approval-model.md](approval-model.md)), and S7 builds it for the
existing gates — markdown and diffs rendered properly, the stored `ChangeProposal` on its card, packet
contents beside Sign, and S4's recommendations on every Inbox card. **No gate's mechanism, routing or
persona changes**, no migration, no backend change. Two heavier follow-ons are catalogued, not
scheduled: a per-resource cloud plan (unit **R18**) and a plain-language layer with agent-proposed
options (unit **A7**). Row 1's dedicated RICE screen and the Platform Admin row are not in S7.

**Timing of the dossier's persona gates (spec phase-b/57, [ADR 0185](../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)).** No gate's owner or mechanism changes, but *when* it exists does: on a request with a stored sign-off order only one human step is live at a time, each next gate opens when the previous resolves, and the request page shows the rest read-only ("Waiting for …"). No admin override exists — a stuck request is unstuck by reassigning the persona slot. **Spec phase-b/82 ([ADR 0220](../decisions/0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md)) replaces "one human step" with "one stage":** all required signers of the live stage act at once, stages run strictly in order, stages outside the request's path are skipped, and Verification waits for the PR and any UI review.

**Where a person meets their gates (2026-09-25, [ADR 0211](../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md)).** No gate's owner or mechanism changes; only where it is shown. The Inbox and Home show **one row per request** (any kind: feature, bug, incident, …), titled by the request, labelled "Waiting on you" or who it waits on — never one row per gate, section, persona or question. Every decision, planning questions included, is made **inside the request**, where "Waiting on you" names the one item the viewer can act on right now — the same item the request's corner pop-up offers (2026-09-28: the holder or the admin, only once it is that item's turn; the Inbox and Home count it the same way). The only top-level action is an org admin's *Close for good*. A gate tied to no request (product-level ratifications, a webhook `pr_review`, a `cloud_change`) stays a single Inbox row with its own controls.
