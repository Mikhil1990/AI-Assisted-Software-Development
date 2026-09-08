# Task 03 — Approving `ui_review` opens the merge gate

**Spec:** [The UI review and Security/Compliance gates](../spec-plan.md) · unit **D17** · session **B** (with `02`)
**Migration:** none. If you reach for `alembic revision` in this task, stop and report it.
**This task closes unit D17** — it owns the spec's Status flip.

## ⚠️ Before you start

- **`tasks/02` must be built and every one of its eleven Evaluation Criteria verified.** Until this
  task lands, a UI-touching build opens a gate that can never become a merge gate — that is why the
  two are one session.
- Read [ADR 0109](../../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
  §4 **in full**; [ADR 0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
  §4; [ADR 0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §1 (the six verbs — the verb UI is built; this task adds a card, not a verb UI);
  [ADR 0001](../../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md) and
  [ADR 0013](../../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)
  (the dashboard↔PR sync rule and what a rejection does); and the spec's **VD4, VD5, VD9** and
  **Review Notes 4, 6**.
- **Read these before writing:** `agent_monitoring/api/_helpers.py` —
  `_approve_feature_spec_build_approval` (**the approve-causes-the-next-thing pattern this task
  copies**), the decision dispatch, and how `feature_build_pr` approvals are read by the SPA. Then
  `agent_monitoring/frontend/src/pages/Approvals.tsx` and `Dossier.tsx`.
- **Do not add cross-gate blocking** (VD5). `feature_build_pr` does not learn to refuse while
  `ui_review` is pending — it simply does not exist yet. One gate is visible at a time.

## Steps

1. **Approving `ui_review` creates the `feature_build_pr` approval** on the same run and PR url, the
   way `_approve_feature_spec_build_approval` causes the next thing. Assign and notify exactly as
   `cmd_build` does today, so the merge gate a reviewer sees is indistinguishable from one created
   directly.
2. **Rejecting creates no merge gate** and the PR stays draft. Per
   [ADR 0013](../../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) and the
   dashboard↔PR sync rule, the rejection reason reaches the PR as a blocking comment on the path that
   already does this — reuse it, do not add a second poster.
3. **The other verbs behave** ([ADR 0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
   §1): `approve_with_conditions` behaves as approve and its conditions ride along; `hold` leaves it
   queued and ageing; `kill` resolves with no merge gate; `recycle` re-runs the producing agent —
   decide explicitly whether it is legal here and **state the answer in the code**, following D12's
   own pattern of refusing (422) where there is no independently re-invokable producer for what the
   gate holds.
4. **The SPA card for `ui_review`**: the PR link, the matched UI paths from `patch_data` (so the
   reviewer sees why they were asked), the persona and assignee. Say plainly that approving opens the
   merge gate and rejecting leaves the PR draft — a reviewer must not have to learn that from
   behaviour.
5. **No new nav location** ([ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md));
   `docs/archive/product/dashboard-spec.md` is superseded and must not be implemented from.
6. **Reconcile every doc section the `docs_sync` hook names.** At minimum:
   - `docs/product/hitl-decision-model.md` — **row 6 moves to ✅**, and the **2026-08-27 update's claim
     that rows 2/3/6 "have no equivalent in the dossier flow either" is no longer true for row 6** and
     must be corrected, not left standing. Dated update note naming unit D17 and
     [ADR 0109](../../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md).
   - `docs/product/approval-model.md` — the reserved `ui_review` row moves from ⬜ to built, including
     the classification mechanism it named as the blocker; what approving causes and what rejecting
     causes.
   - `docs/product/personas.md` — the UX Designer row gains the diff-review decision point beside the
     `ux_intent` one, worded so the two are distinguishable.
   - `docs/constitution/product/map/03-runtime-flows.md` — the build → `ui_review` → merge-gate flow.
   - `docs/constitution/product/map/05-surface-map.md` — the new approval type; and
     `map/02-module-graph.md` if the UI rule's module is new.
   - `docs/status/backend-ui.md` — a dated entry.
7. **Flip the spec-plan's `**Status:**` line to `built`** with the date and the verified pytest count,
   and let the Stop hook regenerate the rollups. **Never hand-edit `specs/README.md`,
   `not-built.md`, `unit-catalog.md`'s generated block or `CLAUDE.md` §8.**

## Evaluation Criteria

1. **Approving opens the merge gate.** Approve a pending `ui_review`; paste the resulting
   `feature_build_pr` row — same run, same PR url, assigned and notified — and confirm it did not
   exist before (paste the before/after approvals list).
2. **Rejecting opens none and the PR stays draft.** Reject with a reason; paste the approvals list
   (no `feature_build_pr`) and the blocking comment posted to the PR (or the recorded call, if run
   against a stub — say which, and never describe a stub as live).
3. **The full round trip.** From `tasks/02` criterion 4(a)'s state: approve `ui_review`, then approve
   `feature_build_pr`. Paste every approvals row for that run in order, showing exactly the intended
   sequence and no extra stop.
4. **No cross-gate blocking was added** (VD5). `grep -n "ui_review" agent_monitoring/api/_helpers.py`
   — no occurrence inside `feature_build_pr`'s resolution path. Paste the grep.
5. **The other verbs behave.** One call each for `approve_with_conditions`, `hold`, `kill`, and
   `recycle`; paste the status codes and the approvals state after each. `kill` creates no merge gate.
   State what `recycle` does and paste the evidence.
6. **The card explains itself.** Screenshot or paste the rendered `ui_review` card showing the PR
   link, the matched UI paths, the persona, and the sentence saying what approve and reject each do.
7. **No fifth nav location.** `git diff --stat -- agent_monitoring/frontend/src/components/Nav.tsx`
   ⇒ empty, or explain. `npm run build` exits **0** — paste the tail.
8. **The headless build path is still unchanged** (VD8). Re-run `tasks/02` criterion 1 unchanged and
   paste exit **0** with `feature_build_pr` created and zero `ui_review` rows.
9. **Both new gates coexist correctly.** A dossier ratifying `security_compliance` **and**
   `ux_designer` with a UI diff: paste the approvals showing `security_review` (opened at level-1) and
   `ui_review` (opened at build) as two distinct pending rows, and show the closing gate opens only
   after both resolve — `tasks/01` criterion 4's condition, now with two gates in it.
10. **Every doc section the hook named is reconciled.** Paste the hook's list and, for each, the diff
    hunk. Specifically show `hitl-decision-model.md` row 6 as ✅ **and** the corrected 2026-08-27
    update sentence.
11. **The generated blocks are untouched by hand.**
    `uv run python scripts/spec_status_rollup.py --check` exits **0** after the Status flip. Paste the
    exit code.
12. **Test suite.** `uv run pytest` — report the real count against `tasks/02`'s closing count. No new
    tests (K7).
