# 0100. The required persona set is computed per feature, over-inclusively, and ratified at the level-1 gate; no persona gate is unconditional

**Status:** Accepted
**Date:** 2026-09-06
**Amends (does not supersede):** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§2 and §7 — the level-1 gate gains one output, and §7's cap of **two** mandatory human touchpoints is
*preserved* by this decision rather than broken by it (§4 below).
**Builds on:** [ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
(the dossier gates), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(`claims_json`, admin-assigned), [ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
(auto coverage as a standing admin delegation), [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
(the packet).
**Scopes:** unit **D10**; spec [phase-d/19](../constitution/specs/phase-d/19-typed-handoff-packets/spec-plan.md).

## Context

Every dossier opened today gets the same gates regardless of what it is. `feature_scope` (Business
Stakeholder) and `feature_spec` (Product Manager) are opened unconditionally at dossier creation by
`_open_dossier_scope_and_spec_gates` (`agent_core/cli/dossier.py:314`); `test_coverage` follows; §11
and §12 ratification follow at close. A dependency bump and a payments rewrite are staffed identically.

That is wrong in both directions. It makes the trivial change wait on five people who have nothing to
say about it — which is how a gate becomes a thing people learn to route around rather than staff
([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)'s own
rejected alternative, restated). And it offers no way to *require* a persona the fixed list does not
contain, which is the problem a separate **UX** signer surfaced on 2026-09-06: UX and Product
Management are **two distinct personas held by two distinct people who work closely** — not one paired
gate with two signatures — and there is no room in the fixed list for the second of them.

## Decision

### 1. The required persona set is a per-feature computation, not a fixed list

**Product Understanding gains an output:** given the feature description and the org's onboarding
documents — the product profile ([ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)),
the mirrored docs (D7) and the repo profile ([ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md))
— it returns **which personas this feature requires**, each with a one-line reason.

The vocabulary is the existing `DOSSIER_PERSONAS` plus **`ux_designer`** and the org-scoped
`sre_ops` slot ([ADR 0063](0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)).
This decision adds one persona to the vocabulary and no new gate mechanism.

### 2. The computation is **over-inclusive**, exactly as level-1 dispatch is

When it is unsure whether a persona is needed, it includes them and says the answer is
over-inclusive. [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§1 settled this shape for block dispatch and the reasoning transfers unchanged: an exact-but-wrong
answer is the failure mode, an imprecise-but-complete one is the design. A human trims down cheaply;
nobody discovers an omitted signer cheaply.

### 3. It is ratified at the **existing** level-1 gate, and never self-applied

The `level_1_decision` approval already opens on every dossier, is assigned to the `architect`
persona, and **never self-answers under any input** (`LEVEL_1_DECISION_GATE`,
`agent_monitoring/api/_helpers.py:912`; ADR 0094 §2). Its `patch_data.dispatch` gains the computed
persona set with its reasons.

The signer may **add or remove** personas before approving. On approval, the ratified set is what
opens gates — and **only then**. `feature_scope` and `feature_spec` move from opening at dossier
creation to opening on level-1 approval, for the personas in the set.

**An agent may never reduce its own oversight.** The pass proposes; a named human disposes. A
computed set that said "no personas required" and was acted on unreviewed would be the machine
granting itself autonomy, which is the single failure this ordering exists to prevent.

### 4. This preserves ADR 0094 §7's cap of two mandatory touchpoints — it does not raise it

Every persona gate becomes **conditional on the ratified set**. A gate that fires only on a condition
is explicitly not a mandatory touchpoint under
[ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7. The two
unconditional stops remain exactly what that ADR named: the **level-1 decision** and the **close-time
drift check**.

So the count of unconditional stops **falls** here rather than rising: five gates that every dossier
passed through become five gates that a dossier passes through when it needs them. The UX signer is
added to the vocabulary without adding a sixth unconditional gate, which is what
`agent_monitoring/api/_helpers.py:951` guards against in the code today.

### 5. A ratified persona's packet is a required input; a persona not in the set has no packet

The set is what [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)'s
admission check reads. "Every agent requires its input packet" means *every packet the ratified set
calls for* — a persona outside the set produces nothing, is asked for nothing, and contributes no
`absent` packet and no yellow flag.

### 6. Re-computation is a `supersedes`, never an in-place edit

If the feature's description changes materially, the pass may re-run and propose a new set — which
opens a **new** level-1 approval superseding the old one. A ratified set is never quietly widened or
narrowed underneath gates that are already open. Gates already resolved stay resolved; gates for
personas dropped by the new set are withdrawn, not deleted, and say why.

## Rejected alternatives

- **Keep the fixed five-gate list and add UX as a sixth.** Rejected: it is the sixth unconditional
  dossier gate that ADR 0094 §7 caps and that the code comments guard, and it makes the dependency-bump
  case worse rather than better.
- **Make only UX conditional and leave the other five unconditional.** Rejected as a half-measure that
  encodes the same wrong default with one exception carved out — and it answers the narrow 2026-09-06
  question while leaving the general one ("a package update needs almost nobody") untouched.
- **Let the computation apply itself when confident, and stop for a human only when unsure.**
  Rejected, and rejected for the same reason ADR 0094 §2 rejected it for dispatch: a pass that usually
  decides alone is a pass whose failures surface only as rework, and here the failure mode is
  specifically *less human oversight than the feature warranted*, chosen by the thing being overseen.
- **Ratify the set at `feature_scope` instead.** Rejected: `feature_scope` is itself one of the gates
  being decided, so it cannot gate its own existence; and it puts a staffing and accountability call on
  the Business Stakeholder rather than the Architect who signs §05.
- **A new dedicated persona-set approval type.** Rejected: it is a third unconditional stop needing an
  ADR that supersedes ADR 0094 §7, to buy a separation of concerns that one extra field on an existing
  always-opened gate provides for free.
- **Derive the set from touched file paths.** Rejected: level 1 reads **no** codebase map and **no**
  repo file path by construction (ADR 0094 §1, spec phase-d/17 Review Notes 8–9), and a persona-staffing
  call made from a diff is made far too late to staff anything.

## Consequences

- **`_open_dossier_scope_and_spec_gates` is re-ordered, not deleted** — it becomes a function of the
  ratified set, called on level-1 approval instead of at dossier creation. This is a behavioural change
  to a built path and needs its own task file and its own verification.
- **`ux_designer` joins `DOSSIER_PERSONAS`** and gains a `ux_intent` packet type
  ([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3). It gets **no** org-level slot in `ALLOWED_ORG_PERSONAS`, exactly as `architect` did.
- **[ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)'s
  auto coverage is unaffected in mechanism and narrowed in reach** — a standing delegation still
  resolves a gate from a model recommendation attributed to the enabling admin, but only for a persona
  the ratified set actually required.
- **Product Understanding gains an output and stays class A** under
  [ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md).
  No new agent key.
- **`docs/product/hitl-decision-model.md` rows 1–6 stop being a fixed pipeline** and become the
  vocabulary a computed set draws from. That file must be reconciled, not left describing a fixed list.
- **The trivial-change path gets materially shorter**, which is the point: a dependency bump can
  legitimately ratify an empty persona set at level 1 and proceed with the two mandatory stops alone.

## Amendment (2026-09-08) — §3's architect-only level-1 assignment is widened by ADR 0104 §5

[ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§5 (unit D15) widened the level-1 resolve gate: any ONE of `architect｜product_manager｜tech_lead` (plus
the org-admin substitute) resolves it — never all three — and the dossier's own requester is refused
even as an admin substitute. The "assigned to the `architect` persona" line in §3 above is the display
slot, not the eligibility rule.

## Amendment (2026-09-17) — the Product Manager's `feature_spec` gate stops opening (ADR 0151)

[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1: the PM approves a feature once, at level-1, and that decision ratifies dossier §03. A ratified
`product_manager` no longer opens a `feature_spec` gate. The computed, ratified persona set stands.
Decided, not built (unit R19).
