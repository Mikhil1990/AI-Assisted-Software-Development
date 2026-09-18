# tasks/02 — see it on the Product page, prove it, close the spec

**Stream `frontend-ux` for the SPA half, `agent-context` for the close.** No migration. The SPA is
edited **only if** Step 1 shows the one-option card is broken.

## ⚠️ Before you start

- tasks/01 is logged with every criterion marked met. If not, stop.
- Read [ADR 0167](../../../../../decisions/0167-a-field-the-owner-marked-i-dont-know-gets-a-cited-proposal-from-the-mirrored-docs-on-the-understanding-run.md)
  §2 and `agent_monitoring/frontend/src/pages/product/questions.tsx` (`QuestionCard`, ~`:53-89` — reads
  `options_json` and `evidence`, prints `Based on {evidence}`).
- **Closed, not a choice:** the card is the existing `QuestionCard`; no new panel, route or list. If it
  needs a change, the smallest one that makes a single option selectable and confirmable.
- Add no tests (K7). The acceptance run on prod needs an image carrying ADR 0158/0159; if not deployed,
  Step 3 is a local run and says so.

## Steps

1. **Render check.** Run the app locally (`run` skill / local recipe in `docs/status/frontend-ux.md`),
   seed as in tasks/01, run `agent-cli understand-product`, open the Product page → "Questions for you".
   Record what the card shows. Fix `QuestionCard` only if a one-option card can't be confirmed.
2. **Confirm click.** Confirm the option. Check by API: the profile shows the field with the proposed
   value and `produced_by='interview'`; the question is `answered`; a critical field leaves
   `unresolved_critical`.
3. **Acceptance on real data.** After deploy and an admin re-run on `personalAgent`:
   `uv run agent-cli proddb` shows a `product_questions` row per docs-stated field (at least
   `primary_language`) with `evidence` naming a file under `docs/`; **after a human Confirm**
   `primary_language` is no longer `"__unknown__"`. Not deployed → mark *not verified*, say why.
4. **Reconcile.** `map/` rows; one dated entry in `docs/status/phase-b-implementation-log.md` (the
   spec-lane diary — not also `agent-context.md`); set the spec Status line to `built <date>` last
   (never hand-edit generated blocks).

## Evaluation Criteria

1. The Product page shows the proposal as a card containing `Based on docs/` (DOM text or screenshot in the log).
2. After Confirm, the profile API returns the field ≠ `"__unknown__"`, `produced_by:"interview"`.
3. Dismiss returns the field to `"__unknown__"` (ADR 0155 §4) and a re-run adds no new card.
4. `git diff --stat` shows `agent_monitoring/frontend/` files only if Step 1 found a defect, else 0.
5. `uv run python scripts/spec_status_rollup.py --check` exits with no drift after the Stop hook.
6. Prod acceptance (Step 3) met with `proddb` output quoted, or named *not verified* with the reason.
