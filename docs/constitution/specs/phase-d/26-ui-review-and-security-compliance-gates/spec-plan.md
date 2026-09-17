# Spec Plan: The UI review and Security/Compliance gates

**Unit:** D17 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-08 · unit D17 · all three task files built and verified (session A: `01`, 2026-09-08; session B: `02`+`03`, 2026-09-08). [ADR 0109](../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md); VD1–VD10. **No migration anywhere in the spec.** `security_review` and `ui_review` are new `type` values on `approvals`; `ui_review`'s classification is the frozen `agent_core.ui_touching` rule. Closes [hitl-decision-model.md](../../../../product/hitl-decision-model.md) row **6** and makes `security_compliance` a persona that can resolve something. `uv run pytest` — **653 passed, 12 skipped** (unchanged from the D14 baseline; no new tests, K7).

---

## Start here

Adds two new conditional persona gates – **`security_review`** for the `security_compliance` persona and **`ui_review`** for UX designers – that open only when the persona is ratified. `ui_review` fires when a diff touches UI paths, using a frozen, deterministic over‑inclusive UI‑touching rule. Both gates are dossier‑scoped and block creation of the merge PR until they are approved, preserving the two‑touchpoint cap.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **A** | `01` | none | **Deliberately one small task alone.** `security_review` is the first entry added to `RATIFIED_PERSONA_APPROVAL_GATE` since D10, and adding it changes `_maybe_open_closing_gate`'s pending-gate set — a behaviour change to a built close path. That interaction is verified end to end **before** a second gate is added in session B |
  | **B** | `02` + `03` | none | `02` opens `ui_review` and refuses to create the merge gate; `03` is the only thing that can resolve it into one. **`02` alone leaves a build that can never reach its merge gate** — the two go together. **`02`'s Evaluation Criteria are verified in full before `03` starts** |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-security-compliance-gets-a-gate.md) — `security_review`: a section-less dossier gate opening on level-1 approval when `security_compliance` is ratified, its close-condition interaction verified, `personas.md` reconciled and the baseline-consultation deferral recorded | none |
| [`02`](tasks/02-the-ui-touching-rule-and-the-ui-review-gate.md) — the frozen UI-touching rule and `ui_review`: `cmd_build` opens it and returns non-zero **without** creating `feature_build_pr` | none |
| [`03`](tasks/03-approving-ui-review-opens-the-merge-gate.md) — approving `ui_review` creates `feature_build_pr`; the reject path; the SPA cards; every doc section reconciled | none |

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

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| **VD10** | **Tier-3 auto coverage reaches neither gate.** [ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) §3 names three gate types; extending it needs an ADR that amends 0053. Recorded as a deferral, not an omission. |

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
