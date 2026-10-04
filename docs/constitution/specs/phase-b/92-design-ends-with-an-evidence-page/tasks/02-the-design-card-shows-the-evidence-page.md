# Task 02 — The Design card shows the evidence page before the tech lead signs

**Spec:** [phase-b/92](../spec-plan.md) · VD9 · session B · no migration · SPA only

## ⚠️ Before you start

- `tasks/01` must be logged as done, with its criteria met, in `docs/status/phase-b-implementation-log.md`.
- Read the spec's VD9 and Review Note 7, and [ADR 0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md).
- Rendering never changes what is signed. Only `PacketContents.tsx` and `copy.ts` change. No server change.
- No new test (K7). No commit, no deploy (K8).

## Steps

1. `agent_monitoring/frontend/src/components/PacketContents.tsx`: render `payload.evidence` per VD9 (written list,
   `failed` line, `empty` line, nothing when the key is absent). Use the existing section styling of the
   neighbouring keys (`:35`).
2. `agent_monitoring/frontend/src/copy.ts`: add the four strings of VD9.
3. Update `docs/help/` where the Design card is described (find it with
   `grep -rln "Design" docs/help/*.md`). Add one paragraph: what the evidence page is and that nothing on it
   was checked against code yet. Then run `uv run python scripts/render_help_docs.py --check`.
4. map/05 (surface map) row for the Design card.
5. Flip the spec-plan `**Status:**` line to `partial`, naming what is not verified. Run
   `uv run python scripts/spec_status_rollup.py`.
6. Append the implementation-log entry.

## Evaluation Criteria

1. `cd agent_monitoring/frontend && npm run build` exits 0.
2. On a local stack, with a `feature_spec` packet whose payload has 2 evidence items, the Design card shows the
   heading "Evidence page — not checked against code" and both items with id, quote, source and why. Verify
   with Playwright or a screenshot.
3. A packet with no `evidence` key renders exactly as before. Compare the DOM text of the packet section
   before and after the change on the same packet.
4. A packet with `status: "failed"` shows the failure line with its error.
5. No raw JSON appears on the card (Review Note 7): the page text has no `"quote":` substring.
6. `uv run python scripts/render_help_docs.py --check` and `uv run python scripts/spec_status_rollup.py --check`
   both exit 0.
7. **Owner demo.** After the owner's deploy, a real request's Design card shows its evidence page. Waits for the
   owner. If no deploy happens, record it as not verified.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md`.
- map/05 updated in this session.
- Spec Status flipped and the rollup run.
