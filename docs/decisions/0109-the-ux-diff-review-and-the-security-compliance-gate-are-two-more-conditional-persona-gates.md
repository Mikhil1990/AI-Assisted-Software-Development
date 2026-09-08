# 0109. The UX diff review and the Security/Compliance sign-off are two more conditional persona gates; a diff is marked UI-touching by a deterministic over-inclusive rule, never by inference

**Status:** Accepted
**Date:** 2026-09-08
**Builds on:** [ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
(persona-gated ratification, dossier-scoped), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§1/§4 (the ratified persona set; every persona gate is conditional on it, which is what makes both
gates here cheap), [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§4 (the QA merge gate: admit before the `feature_build_pr` approval opens, no new stop),
[ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§7 (`security_compliance` joins the roster as vocabulary only — **this ADR is what gives it
something to resolve**).
**Preserves:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7's cap of **two** mandatory human touchpoints — both gates are conditional (§4).
**Scopes:** unit **D17**; spec [phase-d/26](../constitution/specs/phase-d/26-ui-review-and-security-compliance-gates/spec-plan.md).

## Context

Two gaps remain in the persona system after D10 and D15, and both are one mechanism short of closing.

**[hitl-decision-model.md](../product/hitl-decision-model.md) row 6** — *after Feature Build opens a
draft PR, if UI files touched: does this respect intended UI/UX? → UX Designer* — is ⬜. It is **not**
covered by D10's `ux_intent` gate, and `docs/product/approval-model.md` already says so in the row it
reserved for it: `ui_review`, *"a **rendered-diff** gate, distinct from `ux_intent`'s intent sign-off;
still needs a mechanism to mark a diff UI-touching."* That distinction is correct in the code:
`ux_intent` is a packet admitted **before** `cmd_build` runs
(`packet_types.py`'s `consumer_call_site` is `_admit_ratified_set`), so it ratifies the *input*
intent. Row 6 asks about the *output* — the diff the build actually produced. Signing a UX intent
before any code exists is not a review of the UI that came out.

**`security_compliance`** joined the roster on 2026-09-07 as vocabulary only
([ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§7). `compute_required_personas` can propose it and the architect can ratify it, and then **nothing
happens**: it has no entry in `RATIFIED_PERSONA_APPROVAL_GATE`, none in
`RATIFIED_PERSONA_SECTION_FLIP`, no `CONDITIONAL_SECTION_PERSONA` row and no approval type. Two of
the nine work kinds — `security` and `compliance` — route to a persona that can be required and can
never act. A ratifiable persona that cannot resolve anything is worse than an absent one: it produces
the appearance of a control.

Two facts, verified in the source on 2026-09-08, bound the design:

- **Nothing in this repo classifies a diff as UI-touching.** The only suffix set that exists is
  `codebase_map_project.py::CODE_SUFFIXES`, which is about what to index, not what to review.
- **`security_compliance`'s roster line — "consulted on arc42 02, 07, 08, 11" — cannot be built as a
  dossier section flip.** A dossier's `sections_json` holds `01, 03, 10, 11, 12` only; **02, 07 and
  08 are product-scoped *baseline* sections** ([ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md),
  D1/D8), and §11 already belongs to `tech_lead`. The roster line describes a product-brain
  consultation, not a per-feature one.

## Decision

### 1. `security_compliance` gets a **section-less dossier gate**, exactly `ux_intent`'s shape

A new `security_review` approval type joins `RATIFIED_PERSONA_APPROVAL_GATE`. It opens on level-1
approval, and **only** when `security_compliance` is in the ratified persona set — the same loop,
the same `claims_json` assignment, the same tier-1b admin substitute, the same participation in
`_maybe_open_closing_gate`'s existing "no persona gate is still pending" condition.

It ratifies what the roster says the persona owns: **the feature's non-negotiable constraints**. It
ratifies no arc42 section, so `CONDITIONAL_SECTION_PERSONA` and `RATIFIED_PERSONA_SECTION_FLIP` are
untouched and the close condition's section list is unchanged.

`ux_intent` is the precedent in every respect and it is a deliberate one: D10 established that a
persona gate need not own a section
([ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1,
VD13), which is what makes this one map row rather than a mechanism.

### 2. Baseline-section consultation (arc42 02, 07, 08) is a **named deferral**, not part of this

Signing rights over product-scoped baseline sections are a different scope with a different object,
a different ratification route (`POST /api/baseline/sections/{id}/ratification`) and a different
staleness story ([ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)).
It would not fire on a `security` work request at all, which is the case that motivated adding the
persona.

**The condition under which it is revisited, named so the argument does not have to be re-run:** an
org needs a named signer on baseline sections 02/07/08 distinct from the Architect who signs them
today. Until then, `personas.md`'s "consulted on arc42 02, 07, 08, 11" is reconciled to say what is
built and what is deferred, rather than describing an unenforceable claim as though it were a rule.

### 3. Row 6 is a new `ui_review` approval type — not a second `ux_intent`, and not a new packet

`ui_review` is opened by `cmd_build` after the draft PR exists, when **both** conditions hold:
`ux_designer` is in the ratified persona set **and** the diff is UI-touching (§5).

- **Not a reuse of `ux_intent`.** The two ratify different things at different times against
  different evidence, and `approval-model.md` already recorded them as distinct rows. Collapsing them
  would make "the UX designer signed" ambiguous between "signed the intent" and "signed the diff",
  which is the ambiguity a persona gate exists to remove.
- **Not a new packet type.** [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3's six are frozen and `verify_packet_wiring()` is untouched. The evidence a UX reviewer reads is
  the PR, which the approval already points at; there is no document here that outlives the decision
  about it ([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §2).

### 4. `ui_review` resolves **before** the merge gate exists, and approving it opens the merge gate

When the condition fires, `cmd_build` opens `ui_review` and returns non-zero **without creating the
`feature_build_pr` approval**, naming the already-open draft PR and what it waits on. Approving
`ui_review` creates `feature_build_pr`. Rejecting it creates none, and the PR stays draft.

This is [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§4's shape reused verbatim — the QA merge gate already refuses to create `feature_build_pr` until a
signed `test_plan` admits, with the same non-zero exit and the same "no draft PR left dangling in
someone's queue with nothing to judge it by" reasoning. Approve-causes-the-next-thing is
`_approve_feature_spec_build_approval`'s established pattern.

**One gate is visible at a time and one site enforces the rule.** The alternative — both gates open,
with `feature_build_pr` refusing while `ui_review` is pending — would introduce cross-gate blocking
between two `approvals` rows, which exists nowhere in this codebase and would be a new invariant to
keep correct in two database backends and the SPA.

**Neither gate is a third mandatory stop.** `ui_review` is doubly conditional (ratified set **and**
file paths); `security_review` is conditional on the ratified set, exactly as
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §4
requires. [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7's two unconditional stops are unchanged.

### 5. "UI-touching" is a deterministic, over-inclusive, frozen rule — never inferred

A frozen constant in the execution runtime, in the style of the existing `CODE_SUFFIXES`: UI file
suffixes (`.tsx`, `.jsx`, `.vue`, `.svelte`, `.css`, `.scss`, `.less`, `.html`) plus conventional UI
directory segments. A diff whose changed paths match any of them is UI-touching. **No LLM, no
heuristic scoring, no model call.**

**Over-inclusive by design, and the asymmetry is the argument.** A false positive costs the UX
designer one click to approve something that did not need them. A false negative ships a UI change
with no UX review at all, silently, which is the failure row 6 exists to prevent.
[ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1 and
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §2 both
settled that an imprecise-but-complete answer beats an exact-but-wrong one for a dispatch decision;
this is the same decision about the same kind of call.

**Determinism is what keeps this out of ADR 0104 §1's prohibition.** That rule forbids an *agent
deriving* a field that decides its own oversight. A frozen suffix list is not an agent and does not
derive anything — it is the same class of object as `LEVEL_1_DECISION_GATE` or `PACKET_TYPES`,
readable by a human, greppable, and changed only by editing it.

**A per-repo override is a named deferral.** Its condition: an org whose UI lives at paths the frozen
rule cannot match, or whose false-positive rate is high enough that a real person complains. Adding
a configurable glob list before then would build a config surface with no evidence behind it, and an
unconfigured repo silently never opening the gate is the fail-open shape this system keeps refusing.

### 6. Both gates are dossier-scoped

Like every persona gate since [ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md).
A build with no `--dossier-id` behaves exactly as it does today: no `ui_review`, no `security_review`,
`feature_build_pr` created unconditionally.
[ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§2 made `--dossier-id` optional so headless and CI callers keep working, and making the general
pipeline persona-gated remains ADR 0022's separate, unmade decision.

## Rejected alternatives

- **Reuse `ux_intent` for row 6, re-triggered per PR.** Rejected — §3. It ratifies the input, not the
  output, and one gate type meaning two different sign-offs makes "UX signed" unreadable. The
  closing-`feature_scope` precedent does not transfer: that is the *same* question (go/no-go on
  scope) asked twice about the same object.
- **Add a UX co-signer to the existing `feature_build_pr` approval.** Rejected: it makes one approval
  multi-signature, which [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §5 refused for level-1 on the grounds that several stops under one name is worse than several named
  stops. `approvals` has one `persona` and one `resolved_by`, and a second signer needs schema.
- **A seventh packet type carrying the rendered UI diff.** Rejected — §3, and ADR 0099 §3's freeze:
  the one named candidate for a seventh type is Incident Learning → Code Correction
  ([ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §7).
- **Both gates open; `feature_build_pr` blocks while `ui_review` is pending.** Rejected — §4:
  cross-gate blocking between two approval rows is a new invariant in two backends, bought to avoid
  one re-run the QA path already accepts.
- **`ui_review` is advisory and blocks nothing.** Rejected: row 6 is written as a review gate, and
  [ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) already
  rejected the "personas are labels only" option on the record — *"an unenforced label is not a
  confirmation."*
- **An LLM pass deciding whether a diff is UI-relevant.** Rejected — §5. It is a model call in the
  path of whether a human reviews, it cannot be reproduced or grepped, and its failure mode is a
  silent false negative.
- **Human-configured UI path globs per repo connection, with no default.** Rejected — §5: an
  unconfigured repo never opens the gate, which is fail-open on a review boundary; and it spends a
  config surface and probably a migration on a problem nobody has reported yet.
- **Give `security_compliance` ratification rights over baseline sections 02/07/08.** Rejected —
  §2: different scope, different object, and it would not fire on the per-feature `security` request
  that motivated the persona. Deferred with its condition named.
- **Give `security_compliance` a status flip on a dossier section.** Rejected: dossier sections are
  `01, 03, 10, 11, 12`; 02/07/08 are not among them and §11 is the Tech Lead's. There is no section
  for it to flip, which is exactly why §1 is section-less.
- **Fold row 6 and `security_compliance` into one unit with rows 2/3.** Rejected in session: rows 2/3
  are a new interaction shape with a run-resume contract ([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md));
  these two are applications of gate machinery that already exists. One spec covering both would be
  two mechanisms and roughly six task files.

## Consequences

- **Two new approval types, `ui_review` and `security_review`**, on the existing `approvals` table —
  **no migration**, the established pattern.
- **`RATIFIED_PERSONA_APPROVAL_GATE` gains its first entry since D10.** `security_compliance` becomes
  the fifth persona whose gate opens from `_open_ratified_persona_gates`, and it participates in
  `_maybe_open_closing_gate`'s pending-gate check for free — which is a behaviour change to a built
  close path and must be verified, not assumed.
- **`cmd_build` gains a second conditional pre-merge-gate step**, beside D13's `test_plan` admission.
  The two must compose: a feature needing both stops for whichever is unmet first, and neither
  creates `feature_build_pr` until both are satisfied.
- **One new frozen constant** in the execution runtime for the UI-touching rule, and a public
  behaviour a customer can predict from reading it.
- **`hitl-decision-model.md` row 6 closes**, and `personas.md`'s `security_compliance` row moves from
  "vocabulary only — no gate, no section flip, no approval type of its own" to a built gate, with the
  02/07/08 consultation reconciled as a named deferral rather than an unenforceable claim.
- **`approval-model.md`'s reserved `ui_review` row moves from ⬜ to built**, including the
  classification mechanism it flagged as the blocker; `security_review` is added as a new row per
  that file's own rule 1 (the row precedes the code).
- **Auto coverage (tier 3, [ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md))
  reaches neither gate.** ADR 0053 §3 names three gate types; extending it needs an ADR that amends
  0053. Recorded as a deferral, not an omission.
