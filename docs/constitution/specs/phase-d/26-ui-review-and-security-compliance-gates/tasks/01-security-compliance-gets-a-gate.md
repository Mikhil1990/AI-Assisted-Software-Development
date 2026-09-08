# Task 01 — `security_compliance` gets a gate

**Spec:** [The UI review and Security/Compliance gates](../spec-plan.md) · unit **D17** · session **A** (alone)
**Migration:** none. There is no migration anywhere in this spec — both gates are new `type` values
on the existing `approvals` table. If you reach for `alembic revision` in this task, stop and report it.

## ⚠️ Before you start

- **This task is deliberately small and deliberately alone.** `security_review` is the first entry
  added to `RATIFIED_PERSONA_APPROVAL_GATE` since D10, and that dict is read by
  `_maybe_open_closing_gate`'s pending-gate check — so adding a row here changes a **built close
  path**. Session B does not start until that interaction is verified end to end (Review Note 1).
- Read [ADR 0109](../../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
  §1, §2, §4, §6 **in full**; [ADR 0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  §1/§3/§4/§5; [ADR 0104](../../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §7; [ADR 0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §7; and the spec's **VD1, VD2, VD3, VD9, VD10** and **Review Notes 1, 2, 7, 8**.
- **Read these before writing:** `agent_monitoring/api/_helpers.py` — `UX_INTENT_GATE` and its comment
  (line ~1086, **the precedent this task copies**), `DOSSIER_GATE_TYPES` (line ~1092),
  `RATIFIED_PERSONA_APPROVAL_GATE` (line ~1124), `RATIFIED_PERSONA_SECTION_FLIP` and
  `CONDITIONAL_SECTION_PERSONA` (line ~1132–1145, **both untouched by this task**),
  `_open_ratified_persona_gates` (line ~2534), `_withdraw_dropped_persona_gates` (line ~2569) and
  `_maybe_open_closing_gate` (line ~2279). Then `agent_monitoring/personas.py` — the
  `security_compliance` entry and its "opens nothing on its own" comment, which this task makes
  obsolete and must update.
- **`security_compliance` stays `scope="dossier"`.** It is not an `org` persona; it is claimed per
  dossier through `claims_json` like every other one except `sre_ops`.

## Steps

1. **Add `SECURITY_REVIEW_GATE = "security_review"`** beside `UX_INTENT_GATE`, with a comment in the
   same style saying what it is: a persona gate with **no arc42 section**, ratifying the feature's
   non-negotiable constraints, opened only when `security_compliance` is in the ratified set (VD1,
   VD2).
2. **Add it to `RATIFIED_PERSONA_APPROVAL_GATE`** as `"security_compliance": SECURITY_REVIEW_GATE`,
   and to `DOSSIER_GATE_TYPES`. `_open_ratified_persona_gates` then opens it with **no other change** —
   that loop is already generic over the dict, and if you find yourself special-casing this persona
   inside it, stop: it means the row is in the wrong place.
3. **Do not touch `RATIFIED_PERSONA_SECTION_FLIP` or `CONDITIONAL_SECTION_PERSONA`** (VD2). The gate
   is section-less; the dossier section set stays `01, 03, 10, 11, 12` and the close condition's
   section list is unchanged.
4. **Withdrawal on a superseding level-1 works for free** — `_withdraw_dropped_persona_gates` derives
   its `drop_gate_types` from `RATIFIED_PERSONA_APPROVAL_GATE`. Verify it (criterion 5); do not
   re-implement it.
5. **Tier-3 auto is not extended** (VD10). `COVERED_AUTO_PERSONAS` stays the three it names; the
   `POST /api/dossiers/{id}/auto-delegations` route continues to 422 for any persona outside it, and
   `security_compliance` is now one of those. Confirm that is the behaviour rather than an accident.
6. **The SPA renders the gate.** `Dossier.tsx`'s per-gate rows and the `Approvals.tsx` card need a
   label and a description for the new type — the same treatment `ux_intent` got. No new nav
   location ([ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)).
7. **Update `agent_monitoring/personas.py`'s `security_compliance` comment.** It currently says "no
   entry in `RATIFIED_PERSONA_APPROVAL_GATE` … it opens nothing on its own", which this task makes
   false. Say what it now opens, and that baseline-section consultation is deferred (VD3).
8. **Reconcile the docs this task makes true or false** (Review Note 8):
   - `docs/product/personas.md` — the `security_compliance` row moves from
     *"⬜ vocabulary only … no gate, no section flip, no approval type of its own yet"* to the built
     gate, **and** its "consulted on arc42 02, 07, 08, 11" is corrected to name what is built
     (the per-feature `security_review` gate) and what is deferred with its condition (VD3). Both
     halves, or the roster is lying in a new direction.
   - `docs/product/approval-model.md` — the `security_review` row **already exists**, added in Mode A
     on 2026-09-08 per that file's own rule 1 (the row precedes the code). Move it from
     *"⬜ decided, scheduled"* to built, and make sure it states what approving causes **and what
     rejecting causes** (rule 5), which the Mode A row does not yet.
   - `docs/product/hitl-decision-model.md` — **row 13 already exists** (added 2026-09-08). Move it to
     ✅ and add a dated note that the gate is now real.
   - `docs/constitution/product/map/05-surface-map.md` — the new approval type on the resolve surface.
   - Plus every section the `docs_sync` hook names.

## Evaluation Criteria

1. **The gate opens when the persona is ratified.** Approve a `level_1_decision` whose ratified set
   includes `security_compliance`. Paste the `approvals` rows: one `security_review`, persona
   `security_compliance`, assigned from `claims_json`.
2. **It does not open when the persona is not ratified.** Same flow with `security_compliance` absent
   from the ratified set ⇒ **zero** `security_review` rows. Paste them.
3. **The empty-ratified-set path is unchanged** (Review Note 2, VD9). A level-1 approved with an
   **empty** ratified set opens **zero** persona gates and the dossier still reaches close on the two
   mandatory stops. Paste the full `approvals` list for that dossier — exactly two rows,
   `level_1_decision` and the closing gate. **If it shows three, stop and report it.**
4. **The close condition now waits for it, and then releases** (Review Note 1 — this is the criterion
   session B depends on). With `security_compliance` ratified: resolve every other section and gate,
   leave `security_review` **pending**, and show `_maybe_open_closing_gate` opens **no** closing gate
   (paste the approvals). Then resolve `security_review` and show the closing gate opens. Paste both
   states.
5. **A superseding level-1 withdraws it.** Open a `security_review`, then approve a superseding
   `level_1_decision` whose ratified set drops `security_compliance`. Paste the row showing
   `status='withdrawn'` with its reason — **not deleted** (ADR 0100 §6).
6. **The dossier section set is untouched** (VD2). Paste
   `python -c "from agent_monitoring.api._helpers import CONDITIONAL_SECTION_PERSONA as c, RATIFIED_PERSONA_SECTION_FLIP as f; print(c); print(f)"`
   — both unchanged from before this task. Paste a dossier's `sections_json` showing the same five keys.
7. **Only the assigned persona or an admin substitute can resolve it.** Three calls: the assigned
   `security_compliance` holder ⇒ **success**; an unrelated member ⇒ **403**; an org admin who is not
   assigned ⇒ **success** as tier-1b substitute. Paste all three.
8. **Auto coverage refuses it** (VD10). `POST /api/dossiers/{id}/auto-delegations` with persona
   `security_compliance` ⇒ **422**. Paste it, and paste `COVERED_AUTO_PERSONAS` unchanged.
9. **No packet type was added** (Review Note 7). Paste
   `python -c "from agent_monitoring.packet_types import PACKET_TYPES, verify_packet_wiring; print(sorted(PACKET_TYPES)); print(verify_packet_wiring())"`
   — six types, all resolving. And `git diff --stat -- agent_monitoring/packet_types.py` ⇒ empty.
10. **The SPA renders it.** Screenshot or paste the rendered `security_review` row on the Dossier page
    and its card in the Approvals inbox. `npm run build` exits **0**.
11. **The roster now reads true** (Review Note 8). Paste the reconciled `personas.md`
    `security_compliance` row and the updated `personas.py` comment — neither says "vocabulary only",
    and the 02/07/08 line names the deferral and its condition.
12. **Test suite.** `uv run pytest` — report the real count against the baseline recorded before your
    first edit. No new tests (K7).
