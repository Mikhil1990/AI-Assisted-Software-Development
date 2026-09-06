# Personas

**The roster below is the source of truth** (unit D15, [ADR 0104](../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §7,
spec [phase-d/23](../constitution/specs/phase-d/23-the-work-request-and-its-kind/spec-plan.md)
`tasks/01`). Every runtime persona list — `agent_monitoring/personas.py::PERSONAS` (the
authored constant this table transcribes), `agent_monitoring/api/_helpers.py`'s
`DOSSIER_PERSONAS` / `ALLOWED_ORG_PERSONAS`, and
`agent_core/agents/product_understanding.py::REQUIRED_PERSONA_VOCABULARY` — derives from
it. **Before this task there were four hand-written lists that disagreed**: the two
`_helpers.py` tuples (8 combined), `REQUIRED_PERSONA_VOCABULARY` (8, hand-copied from
them), and this file's previous version (a *different* 8 — it carried `developer` and
`platform_admin`, and carried none of `architect`, `ux_designer`, `sre_ops`, all three of
which the code has had since D8/D10/R7). Adding a persona is now one edit, here, and
every runtime list picks it up.

No decision routes to a generic "human" or "approver" — every approval type states which
persona it belongs to. Exact routing per pipeline stage:
[hitl-decision-model.md](hitl-decision-model.md). Historical per-persona dashboard
rendering rules: [dashboard-spec.md](../archive/product/dashboard-spec.md) — **superseded**
by [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md);
kept for the record, do not implement a screen from it.

> **Where the code actually enforces this (updated 2026-09-07).** The Feature Dossier flow
> ([ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
> is where `dossier`-scoped gates resolve only for the person assigned to that persona slot
> (`dossiers.claims_json`, admin-assigned — [ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md))
> or an org admin as tier-1b substitute
> ([ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5).
> Every persona gate is **conditional on the per-feature ratified set**
> ([ADR 0100](../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3/§4) —
> a dependency bump can legitimately ratify an empty set. `org`-scoped slots
> (`sre_ops` today) are assigned once per org via `org_personas`
> ([ADR 0063](../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md))
> and reused across every dossier. The `code_correction_pr` escalation (Tech Lead) predates
> the dossier flow and routes the same way. **Everywhere else persona routing is still a
> documentation convention.**
>
> **The `level_1_decision` gate is resolvable by any ONE of `architect`, `product_manager`
> or `tech_lead`** (unit D15, [ADR 0104](../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §5,
> spec phase-d/23 `tasks/03`), plus the org admin as substitute — **not** a multi-signature
> gate; whichever of them acts first resolves it, and `approvals.resolved_by` records who.
> This widening is scoped to `level_1_decision` alone — every other dossier gate
> (`feature_scope`, `feature_spec`, `test_coverage`, `ux_intent`) still resolves only for
> its single assigned persona slot or an org-admin substitute. **The requester who raised
> the work request may not resolve their own level-1 decision**, even as an org admin
> acting as substitute.

> **Auto coverage — tier 3** ([ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)).
> For the three approvals-backed persona gates (`business_stakeholder`, `product_manager`,
> `qa_test_owner`) an org admin can turn a slot to **auto** for one Feature Dossier. A
> covered gate then resolves from a SOTA model's recommendation under a standing
> delegation the admin signed — `resolved_by` = the enabling admin, the rationale rides on
> `patch_data`. Sections 11/12 (Tech Lead / Domain Expert) have no `approvals` row and are
> out of scope. Paid-consultant (tier 2) and third-party delegation remain deferred.

**Legend:** ✅ this persona's decision point exists in the dashboard today · ⬜ not built
yet. **Scope** — `dossier`: claimed per Feature Dossier; `org`: assigned once per org and
reused across every dossier.

## Roster

| Key | Display name | Scope | Owns | Does not normally own | Status |
|---|---|---|---|---|---|
| `business_stakeholder` | Business Stakeholder | dossier | Scope/priority worth building; the dossier go/no-go (§01) | Technical feasibility; test adequacy | ✅ built (Feature Dossier flow) |
| `product_manager` | Product Manager | dossier | Spec matches intent (§03); one of the three eligible `level_1_decision` signers (unit D15, ADR 0104 §5) | Architecture decisions; UI/UX correctness | ✅ built (Feature Dossier flow) |
| `domain_expert` | Domain Expert | dossier | Business-rule / edge-case correctness (§12, Glossary) | Scope/priority; architecture decisions | ✅ built (Feature Dossier flow) |
| `tech_lead` | Tech Lead | dossier | Escalation on a blast-radius-flagged change; §11 (Change Impact/Incident Learning); one of the three eligible `level_1_decision` signers (unit D15, ADR 0104 §5) | Architecture decisions; deployment/operability | ✅ built — `code_correction_pr` escalation + §11 ratification |
| `qa_test_owner` | QA / Test Owner | dossier | Test adequacy before merge (§10); the `test_plan` packet | Scope/priority; architecture decisions | ✅ built (Feature Dossier flow) |
| `architect` | Architect | dossier | Architecture decisions (arc42 02, 04, 05, 06, 08, 09); §05 when a dossier amends it; the `repo_handoff` packet; one of the three eligible `level_1_decision` signers (unit D15, ADR 0104 §5 — no longer the sole signer) | Deployment/operability; non-negotiable constraints | ✅ built (unit D8, ADR 0092 §5) |
| `ux_designer` | UX Designer | dossier | UI/UX correctness for frontend-touching diffs; the `ux_intent` packet | Spec intent; test adequacy | ✅ built (unit D10, ADR 0100 §1) |
| `sre_ops` | SRE / Ops | org | Deployment view (arc42 07); operability of what ships; every Track C `cloud_change` proposal gate | Feature scope; spec/test adequacy | ✅ built (unit R7, ADR 0063) |
| `security_compliance` | Security / Compliance | dossier | Non-negotiable constraints; consulted on arc42 02, 07, 08, 11 | Feature scope; architecture decisions | ⬜ vocabulary only (unit D15, ADR 0104 §7) — requestable by `compute_required_personas` (`tasks/03`); no gate, no section flip, no approval type of its own yet |

**"Does not normally own", never "never owns"** — every organisation has exceptions, and
an absolute rule stated here is one people quietly route around in practice.

## Documented but not a ratifiable persona

Two roles are real elsewhere in the product but are **not** in the roster above, and this
task (D15) deliberately did not add them (VD2):

- **`developer`** — real in the `code_correction_patch` / `code_correction_pr` approval
  types (patch/PR merge safety, full technical diff view). It has never been a ratifiable
  dossier persona and this task does not make it one.
- **`platform_admin`** — a separate auth boundary, internal to prompt/model/eval rollout
  safety, entirely distinct from the tenant-facing personas above. See
  [vision/components/platform-operations.md](../vision/components/platform-operations.md).
  Not built — no internal review inbox exists yet.

## Beyond the roster

The long-term model in [vision/spec-ontology.md](../vision/spec-ontology.md) still names
one role with no accountable persona anywhere in this file:

| Persona | Would own | Why it is not here |
|---|---|---|
| **Customer Success / Marketing** | Market-fit feasibility before build, adoption readiness after release | Nothing closes the loop from a shipped release back to adoption feedback — [open question #13](../vision/open-questions.md) |

**Adding it is a `product/` decision that has not been made.** Note also that the
long-term model treats a persona as a **role, not a person** — one human commonly plays
several, which is the same concern as [approval-model.md](approval-model.md) open
question 7 ("small teams will not staff nine personas").
