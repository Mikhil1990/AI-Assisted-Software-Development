# Spec Plan: The UI review and Security/Compliance gates

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D17 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** nothing unbuilt. It extends D10's conditional persona gates ([ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md), built 2026-09-06), reuses D13's pre-merge-gate shape ([ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4, built 2026-09-06) and gives D15's `security_compliance` roster entry ([ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §7, built 2026-09-07) something to resolve. **Independent of D16** ([phase-d/25](../25-the-clarifying-question-is-a-routed-gate/spec-plan.md)) — either may be built first.
**Governing ADR:** [0109](../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md). **Read it in full before writing anything — §3 and §5 are the two places a task will look like it may take a cheaper branch and may not.**
**Status:** `built` · 2026-09-08 · unit D17 · all three task files built and verified (session A: `01`, 2026-09-08; session B: `02`+`03`, 2026-09-08). [ADR 0109](../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md); VD1–VD10. **No migration anywhere in the spec.** `security_review` and `ui_review` are new `type` values on `approvals`; `ui_review`'s classification is the frozen `agent_core.ui_touching` rule. Closes [hitl-decision-model.md](../../../../product/hitl-decision-model.md) row **6** and makes `security_compliance` a persona that can resolve something. `uv run pytest` — **653 passed, 12 skipped** (unchanged from the D14 baseline; no new tests, K7).

---

## Start here

- **What this delivers, in one sentence:** two more conditional persona gates — a **`security_review`**
  sign-off for the `security_compliance` persona that has been vocabulary-only since 2026-09-07, and a
  **`ui_review`** gate on the diff a Feature Build actually produced, opened when the ratified set
  includes `ux_designer` and the diff touches UI paths.
- **What is genuinely absent today, verified 2026-09-08:**
  1. **`security_compliance` can be required and can never act.** It is in
     `agent_monitoring/personas.py::PERSONAS` and in `REQUIRED_PERSONA_VOCABULARY`, and it appears in
     **no** entry of `RATIFIED_PERSONA_APPROVAL_GATE`, `RATIFIED_PERSONA_SECTION_FLIP` or
     `CONDITIONAL_SECTION_PERSONA`. Two of the nine work kinds (`security`, `compliance`) route to a
     persona with nothing to resolve. **A ratifiable persona that cannot resolve anything is worse
     than an absent one — it produces the appearance of a control.**
  2. **Row 6 has no gate.** `cmd_build` creates `feature_build_pr` unconditionally
     (`agent_core/cli/plan_build.py:784`); no UX review of the produced diff exists at any point.
  3. **Nothing classifies a diff as UI-touching.** The only suffix set in the repo is
     `agent_core/context/codebase_map_project.py::CODE_SUFFIXES`, which is about what to index.
     `approval-model.md` already names this as `ui_review`'s blocker.
- **What is emphatically NOT absent, and must not be rebuilt:**
  - **`ux_intent` is not row 6 and must not be reused for it.** It is a packet admitted *before*
    `cmd_build` runs (`packet_types.py`'s `ux_intent` consumer call site is `_admit_ratified_set`), so
    it ratifies the **input** intent. Row 6 asks about the **output** diff.
    `docs/product/approval-model.md` already records them as two rows and says why.
  - **The pre-merge-gate shape is built.** D13 already has `cmd_build` refuse to create
    `feature_build_pr` until a signed `test_plan` admits, exiting non-zero and naming the open draft
    PR (`agent_core/cli/plan_build.py:764–787`). `ui_review` reuses that shape; it does not invent one.
  - **The conditional-gate loop is built.** `_open_ratified_persona_gates`
    (`agent_monitoring/api/_helpers.py:2534`) opens one gate per ratified persona from
    `RATIFIED_PERSONA_APPROVAL_GATE`, assigns from `claims_json`, and
    `_maybe_open_closing_gate` already waits on all of them. `security_review` is a map row in that
    dict, not a mechanism.
- **Read before writing anything:**
  [ADR 0109](../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
  in full; [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  §1/§4/§5; [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
  §4; [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §7; [ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §1 (why the classification rule may not be inferred) and §7; this spec's **Review Notes**; the task
  file for the step you are on; and the last two entries of
  [status/direction-wedge.md](../../../../status/direction-wedge.md).
- **Three task files, grouped into two sessions:**

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **A** | `01` | none | **Deliberately one small task alone.** `security_review` is the first entry added to `RATIFIED_PERSONA_APPROVAL_GATE` since D10, and adding it changes `_maybe_open_closing_gate`'s pending-gate set — a behaviour change to a built close path. That interaction is verified end to end **before** a second gate is added in session B |
  | **B** | `02` + `03` | none | `02` opens `ui_review` and refuses to create the merge gate; `03` is the only thing that can resolve it into one. **`02` alone leaves a build that can never reach its merge gate** — the two go together. **`02`'s Evaluation Criteria are verified in full before `03` starts** |

  **The group is the session unit — do not take more than the group.**
- **No migration anywhere in this spec.** Both gates are new `type` values on the existing `approvals`
  table — the established pattern (`section_ratification`, `cloud_change`, `pr_review`, `seam_change`,
  `drift_check`). **If you reach for `alembic revision` in any task here, stop and report it.**
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before your
  first edit. D14 closed at **653 passed, 12 skipped** (2026-09-07). If yours differs, say so before
  starting rather than absorbing it.
- **Out of scope, named so a task does not drift into it:**
  - **A seventh packet type.** The six are frozen (ADR 0099 §3). Neither gate mints, consumes or
    registers a packet type; `packet_types.py` and `verify_packet_wiring()` are not edited here
    (ADR 0109 §3).
  - **Any LLM call, score or heuristic in the UI-touching decision** (VD6, ADR 0109 §5).
  - **A per-repo UI-path override / config surface.** Named deferral with its condition stated
    (VD7).
  - **Baseline-section (arc42 02/07/08) signing rights for `security_compliance`.** Named deferral
    with its condition stated (VD3, ADR 0109 §2). Do not touch
    `POST /api/baseline/sections/{id}/ratification`.
  - **Any change to the dossier section set.** `sections_json` stays `01, 03, 10, 11, 12`;
    `CONDITIONAL_SECTION_PERSONA` and `RATIFIED_PERSONA_SECTION_FLIP` are unedited (VD2).
  - **Making `feature_build_pr` multi-signature**, or adding a second signer column to `approvals`
    (ADR 0109 rejected alternatives).
  - **Cross-gate blocking between two `approvals` rows** (VD5) — one gate is visible at a time.
  - **Making the general, non-dossier build path persona-gated.** ADR 0022's separate decision;
    a build with no `--dossier-id` behaves exactly as today (VD8).
  - **Extending tier-3 auto coverage** (ADR 0053 §3) to either gate (VD10).
  - **Touching the admission boundary.** `require_admitted_packet` / `_admit_ratified_set` are called
    by `cmd_build` today for `test_plan`; this spec adds a step **beside** that call and does not
    modify it.

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-security-compliance-gets-a-gate.md) — `security_review`: a section-less dossier gate opening on level-1 approval when `security_compliance` is ratified, its close-condition interaction verified, `personas.md` reconciled and the baseline-consultation deferral recorded | none |
| [`02`](tasks/02-the-ui-touching-rule-and-the-ui-review-gate.md) — the frozen UI-touching rule and `ui_review`: `cmd_build` opens it and returns non-zero **without** creating `feature_build_pr` | none |
| [`03`](tasks/03-approving-ui-review-opens-the-merge-gate.md) — approving `ui_review` creates `feature_build_pr`; the reject path; the SPA cards; every doc section reconciled | none |

---

## Verified Decisions

All closed 2026-09-08 with the user, in session. **A task file states these; it never re-opens one as
a fork.**

| # | Decision |
|---|---|
| **VD1** | **`security_compliance` gets a section-less dossier gate, `security_review`** — exactly `ux_intent`'s shape (D10 established that a persona gate need not own a section: [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1, VD13). It opens on level-1 approval, only when the persona is in the ratified set, and ratifies what the roster says it owns: the feature's **non-negotiable constraints**. |
| **VD2** | **It ratifies no arc42 section.** A dossier's `sections_json` holds `01, 03, 10, 11, 12`; sections **02, 07, 08 are product-scoped baseline sections** ([ADR 0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md), D1/D8) and §11 already belongs to `tech_lead`. There is no section to flip, which is precisely why the gate is section-less. `CONDITIONAL_SECTION_PERSONA` and `RATIFIED_PERSONA_SECTION_FLIP` are untouched. |
| **VD3** | **Baseline-section (02/07/08) signing rights are a named deferral, not part of this unit.** Different scope, different object, different ratification route, different staleness story — and it would not fire on the per-feature `security` work request that motivated adding the persona. **Its condition:** an org needs a named signer on baseline 02/07/08 distinct from the Architect who signs them today. `personas.md`'s "consulted on arc42 02, 07, 08, 11" is reconciled to say what is built and what is deferred, rather than stating an unenforceable claim as a rule. |
| **VD4** | **Row 6 is a new `ui_review` approval type — not a re-triggered `ux_intent`, and not a new packet.** `ux_intent` is admitted before the build runs and ratifies the input intent; `ui_review` ratifies the produced diff. One type meaning two sign-offs makes "the UX designer signed" unreadable. `approval-model.md` already carries them as two distinct rows. |
| **VD5** | **`ui_review` resolves before the merge gate exists.** `cmd_build` opens it and returns non-zero **without** creating `feature_build_pr`, naming the open draft PR — [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4's shape verbatim. Approving `ui_review` creates `feature_build_pr`; rejecting creates none and the PR stays draft. **Rejected:** both gates open with `feature_build_pr` blocking on `ui_review` — cross-gate blocking between two approval rows exists nowhere in this codebase and would be a new invariant in two backends and the SPA. |
| **VD6** | **"UI-touching" is a deterministic, over-inclusive, frozen rule** — a constant in the style of `CODE_SUFFIXES`: UI suffixes plus conventional UI directory segments. **No LLM, no scoring, no inference.** Over-inclusive by design: a false positive costs one click, a false negative ships UI with no review at all. Determinism is what keeps this outside [ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §1's prohibition — that rule forbids an **agent deriving** a field that decides its own oversight; a frozen list is the same class of object as `PACKET_TYPES`. |
| **VD7** | **A per-repo UI-path override is a named deferral.** **Its condition:** an org whose UI lives at paths the frozen rule cannot match, or a real complaint about the false-positive rate. Building a config surface first would have no evidence behind it, and an unconfigured repo silently never opening the gate is the fail-open shape this system keeps refusing. |
| **VD8** | **Both gates are dossier-scoped.** A build with no `--dossier-id` behaves exactly as today: no `ui_review`, no `security_review`, `feature_build_pr` created unconditionally ([ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §2, [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)'s scoping). |
| **VD9** | **Neither gate is a third mandatory stop.** `security_review` is conditional on the ratified set; `ui_review` is **doubly** conditional (ratified set **and** file paths). [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7's two unconditional stops — level-1 and the close-time drift check — are preserved, not raised. |
| **VD10** | **Tier-3 auto coverage reaches neither gate.** [ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) §3 names three gate types; extending it needs an ADR amending 0053. Recorded as a deferral, not an omission. |

---

## Review Notes

**Read these now, not at review time.** Each is a regression that passes a naive reading of the
success criteria.

1. **Adding a gate to `RATIFIED_PERSONA_APPROVAL_GATE` changes a built close path.**
   `_maybe_open_closing_gate` refuses to open the go/no-go while any gate in that dict's values is
   pending. `security_review` therefore starts holding the dossier close — correct, and it must be
   **verified**, not assumed. The failure to look for: a dossier that ratifies `security_compliance`
   and can now never close because nobody notices the new pending gate.
2. **The empty-ratified-set path must stay short.** ADR 0100 §3's dependency-bump case ratifies an
   empty set, opens zero persona gates and reaches close on the two mandatory stops alone. Neither new
   gate may appear there. Verify it explicitly with an empty set — this is the path that proves VD9.
3. **`ux_intent` will look like the obvious home for row 6, and reusing it is the cheap branch**
   (VD4). It already exists, it is already the UX persona's gate, and re-opening it per-PR is a
   two-line change. It is wrong: it ratifies the input intent and is consumed by the admission
   boundary at build start. A reviewer greps for a second `create_approval(..., UX_INTENT_GATE, ...)`
   and fails the task if one exists.
4. **`cmd_build` now has two conditional pre-merge-gate steps and they must compose.** D13's
   `test_plan` admission already sits immediately before `create_approval(..., "feature_build_pr", ...)`.
   A feature needing both must stop for whichever is unmet first, and **neither** may create
   `feature_build_pr` until both are satisfied. The failure this prevents: `ui_review` opens, the
   author signs the `test_plan`, and the merge gate is created while `ui_review` is still pending.
5. **The UI rule's over-inclusiveness is the design, not a bug to tune** (VD6). A task that adds
   "but not if it's only a test file" or "only when more than N UI lines changed" has converted a
   deterministic boundary into a heuristic and reintroduced the silent false negative. Any narrowing
   needs an ADR.
6. **A refusal must always say how to get through it** ([ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
   §4's rule, which the `test_plan` message already follows). `cmd_build`'s non-zero exit must name
   the open draft PR, the persona who owes the review, and their assignment — not just
   `"ui_review required"`.
7. **`security_review` has no packet and must not acquire one.** The six types are frozen (ADR 0099
   §3), and the one named candidate for a seventh is Incident Learning → Code Correction. A task that
   adds a `security` entry to `PACKET_TYPES` is changing ADR 0099, not implementing this spec.
8. **`personas.md`'s `security_compliance` row must end up true.** After `tasks/01` it neither says
   "vocabulary only" (false — it has a gate) nor claims it is consulted on arc42 02/07/08 as though
   that were built (false — VD3 defers it). Both halves get corrected, or the roster is lying in a
   new direction.
9. **The headless build path must be verified as *unchanged*, not merely "still works"** (VD8). A
   `cmd_build` with no `--dossier-id` creates `feature_build_pr` unconditionally and exits 0, exactly
   as today. This is what CI and every non-dossier caller exercise.
