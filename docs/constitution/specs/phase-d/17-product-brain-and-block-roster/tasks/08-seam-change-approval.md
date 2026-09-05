# Task 08 — the `seam_change` approval type and consumer notification

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0094 **§4** and [ADR 0093](../../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
  **§1** — the platform stores identifier, owner and consumers, **never the schema**, which is exactly
  why breakage is a human tick and not a computation. Read the spec's Review Note **6**.
- **This adds no migration.** `seam_change` is a new `type` value on the built `approvals` table, in
  the established pattern (`section_ratification`, `cloud_change`, `pr_review`), with its payload in
  `patch_data`.
- **Tasks 03, 05 and 07 must be done first.**
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read: `db_sqlite.py::create_section_ratification_approval` and `create_cloud_change_approval` (the
  two shapes to copy); `api/_helpers.py`'s approve/reject dispatch (`approval["type"] == …` chain) and
  `_approve_section_ratification`; the notification path unit P4 built
  ([phase-d/08](../../08-notification-and-async-approval/spec-plan.md)) — **reuse it, do not build a
  second notifier**; the roster store functions.
- **Never compute or default the breaking answer.** Not as a hint, not as a pre-ticked box, not as a
  "suggested" value. A softly-named computed verdict is still a computed verdict (Review Note 6).

## Steps

1. **`create_seam_change_approval`,** both backends. `type='seam_change'`, `run_id` NULL, `tenant_id`
   the org, `persona` and `assigned_to` resolved from the **seam's `owner_persona`** through the
   dossier's `claims_json` (same resolution `section_ratification` uses). `patch_data` carries:
   `product_id`, `seam_key`, the proposed change (fields and their new values), the raising
   `dossier_id` and `repo_connection_id`, and the **current consumer list with each consumer's
   `evidence`**.
2. **`POST /api/seams/{seam_key}/changes`** opens it. Body carries the proposal and the **required**
   `breaks_existing_callers` boolean — **no default.** A request that omits it is `422`. The API must
   not fill it in from any inference.
3. **Ticked ⇒ notify before it lands.** When `breaks_existing_callers` is true, every connection
   holding a `block_realizations` row for a consuming block is notified **at open time, before the
   approval resolves**, through P4's existing notification path. Unticked notifies nobody.
4. **Unknown consumers.** If any consumer row for the seam carries `evidence='unknown'`, the approval
   payload and every render of it carry `unknown consumers — human check`, and the notification set
   is explicitly described as **possibly incomplete**. Never *no consumers*.
5. **On approval, the truth is updated and affected repos are re-notified.** Apply the proposed change
   to `product_seams` / `seam_consumers`, trigger `tasks/05`'s §05 re-derivation (which bumps the
   version and stales §05's signer through D3's unmodified path), and notify every consuming
   connection that it landed. On rejection, nothing is written.
6. **Count it.** Write a `dossier_touches` row is **not** what happens here — the callback is the
   `approvals` row itself, and `tasks/09` counts those rows. Record on the approval's `patch_data`
   whether the callback was **caused by an unknown consumer** (true when the raising repo's reason
   names a consumer that had no row, or had one with `evidence='unknown'`), because that is the
   sub-tally ADR 0094 §5 requires and it cannot be reconstructed later.
7. **SPA.** Render `seam_change` in `Approvals.tsx` alongside the existing types: the seam's
   identifier and owner, the proposed change, the consumer list with its state, and the breaking tick
   as submitted (read-only at review time).
8. **Docs.** `map/05-surface-map.md` gains the route; `map/03-runtime-flows.md` gains the callback
   flow; `docs/product/approval-model.md` gains `seam_change` in its type list.

## Evaluation Criteria

- `POST /api/seams/{key}/changes` without `breaks_existing_callers` returns `422`; with it `false`
  sends **zero** notifications; with it `true` sends exactly one notification per connection realizing
  a consuming block, **before** the approval's `status` leaves `pending`.
- `grep -rniE "infer|predict|likely.?break|auto.?detect" ` over the seam-change module returns
  nothing, and no code path writes `breaks_existing_callers` other than from the request body.
- A seam with an `evidence='unknown'` consumer produces an approval payload containing
  `unknown consumers — human check` and a notification-set description marked incomplete; `grep` for
  `no consumers` in that payload finds nothing.
- Approving the gate updates the `product_seams` row, bumps `baseline_sections` `"05"`'s `version` by
  1, and — via the **unmodified** `recompute_section_staleness` — flags §05's existing ratification
  stale. Rejecting writes nothing (assert `updated_at` on the seam row is unchanged).
- `git diff --stat` shows **no** new migration and no change to `agent_monitoring/staleness.py`.
- The approval's `patch_data` records the unknown-consumer causation flag, and it survives a
  round-trip through `get_approval`.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The counter and the drift check (`tasks/09`). Any computed breaking-change verdict. A second notifier
— P4's path is the one. Anything that blocks a merge or a PR; this gate notifies and records, it does
not gate code.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it —
Steps, criteria and signals, pytest before/after, files touched, `map/03`/`map/05` updated, and where
`tasks/09` starts. No stream-ledger entry, no `direction-wedge.md` line.
