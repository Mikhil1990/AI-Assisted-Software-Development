# Task 01 — the `decision` column, the six verbs, and the resolve path

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D12 · **Governing ADR:** [0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §1/§3 · **Migration:** one

## ⚠️ Before you start

- Read ADR 0102 **§1** (the verb table and why `status` is not widened) and **§3** (why `hold` needs no
  expiry).
- Read the spec's **Review Notes 1, 2, 3 and 6**.
- Read, in the source: the `approvals` dispatch in `agent_monitoring/api/_helpers.py` — **count the
  branches that read `status`** and write the number in your log entry; `resolve_approval` and
  `reject_approval`; `set_approval_urgency` and the `age_days` derivation from unit S5.
- **`status` keeps exactly three values.** If a fourth appears, the decision has changed.
- Determine the current Alembic head (`uv run alembic heads`) and revise from it.
- Record `uv run pytest` before your first edit.

## Steps

1. **Migration:** add a nullable `decision` column to `approvals` in both backends. No backfill —
   pre-existing rows keep `NULL`, which reads as "resolved before verbs existed".
2. **The verb set is exactly ADR 0102 §1's table**, transcribed: `approve`, `approve_with_conditions`,
   `reject`, `kill`, `hold`, `recycle`, with the `status` each maps to. An unrecognised verb is a `400`
   naming the six.
3. **`hold` keeps `status` at `pending`.** The row stays in the queue, keeps aging through S5's derived
   `age_days`, and remains eligible for an urgency raise. **No `expires_at`, no timer, no auto-resolve.**
4. **A reason is mandatory for `reject`, `kill` and `recycle`** — one validation, shared, so no verb
   reaches resolution through a path that skips it.
5. **`approve_with_conditions` records its conditions** on the approval and, when the approval references
   a packet, carries them onto that packet so downstream signers see them. **Nothing verifies a
   condition** — that is deliberate.
6. **`kill` closes the subject.** The dossier or packet is marked closed with the reason; nothing is
   regenerated and no follow-on gate opens.
7. **Every existing `status` reader is left alone.** The new column is additive; no dispatch branch
   learns about `decision` in this task.
8. **Docs.** `docs/product/approval-model.md`'s schema table gains `decision`, and its state-machine
   diagram gains the verbs. `map/04-data-contracts.md` gains the column.

## Evaluation Criteria

- `uv run alembic upgrade head` / `downgrade -1` / `upgrade head` completes clean and pre-existing
  approval rows have `decision IS NULL` throughout. Show the commands and a row sample.
- Each of the six verbs resolves an approval to the `status` ADR 0102 §1's table specifies — a
  parametrised test over all six showing the resulting `(status, decision)` pair for each.
- **`hold` leaves the row queued:** after a `hold`, the approval still appears in `GET /api/approvals`,
  still reports an `age_days`, and still accepts an urgency raise. Show all three.
- `reject`, `kill` and `recycle` each return `400` with an empty reason. Show all three responses.
- **No dispatch branch changed.** Report the count of `status`-reading branches you recorded before the
  edit and after, show they match, and show `git diff` touches none of them.
- An unrecognised verb returns `400` naming the six legal values.
- `grep -rn "expires_at" agent_monitoring/ --include=*.py` shows no new occurrence on `approvals`.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Recycle actually regenerating anything (`tasks/02` — in this task `recycle` records the verb and stops).
RICE (`tasks/03`–`04`). Enforcing a condition. Any change to yellow or to unit D11's admission check.

## Close the loop

Part of session **B1** with `tasks/02` — one dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files. **Verify every one of this task's
criteria before starting `tasks/02`** — in particular that no `status`-reading dispatch branch changed.
**This task is independently shippable**: if B1 exceeds the sitting, stop here, close the loop for `01`
alone, and say so — `recycle` recording the verb and regenerating nothing is a legitimate stopping
point, and it is the only legitimate one inside B1.
