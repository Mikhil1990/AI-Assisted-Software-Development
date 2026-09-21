# Task 02 — The signer sees the ledger

**Spec:** [../spec-plan.md](../spec-plan.md) · **Stream:** `frontend-ux` · **Session:** A (grouped — start only after tasks/01's criteria are verified in full)

## ⚠️ Before you start

1. Read the spec's §Review Notes and §Verified Decisions again — this task's traps are Review
   Note 5 (legacy packets render nothing new), 6 (empty vs all-closed are different honest
   states) and VD5/VD6 (skip-on-absent; the Sign control is never gated by a row).
2. Read `agent_monitoring/frontend/src/components/PacketContents.tsx` in full — the per-type
   `FIELD_MAP`, the `undefined → skip` rule (only `plain_summary` breaks it), and the note that
   `spec_markdown` renders without being declared (ADR 0099 froze the producer/consumer shape,
   not every payload key). Decide with that precedent in hand whether the two new keys belong in
   `FIELD_MAP` (they do: they are ordinary optional payload keys, and the signer must see them)
   — the point is you read the mechanism before extending it.
3. `npx tsc -b` and `npm run build` clean before your first edit (the phase-b/54 standing rule).
4. **Another session may be touching frontend files for a tech change — do not edit anything
   under `agent_monitoring/frontend/src/` beyond the two files this task names, and re-check
   `git status` before and after your edits.**

## Steps

1. **Extend the field map.** In `PacketContents.tsx`, add two entries to the `feature_spec` row
   of `FIELD_MAP`, after `out_of_scope`: `decisions_required` ("Decisions required before
   build") and `decisions_verified` ("Verified decisions"), labels via `copy.ts`'s
   `PACKET_CONTENTS` (the same indirection every other label uses). No new component — the
   existing `FieldValue` renders list-of-objects rows via `objectLine`; if a row's three keys
   (`question` · `owner_persona` · `why_blocks`) read poorly joined, render them as a list of
   Markdown lines instead, but do not build a bespoke decisions component for v1.
2. **Check the honest states.** A packet with no `decisions_required` key renders exactly as
   today (skip-on-absent — Review Note 5). A packet with all rows verified shows the verified
   block and no required block; a packet with open rows shows both (Review Note 6). No empty
   bordered box in any state.
3. **Walk the signer path in a real browser.** Open a `feature_spec_build` approval whose packet
   carries both keys: the open rows are visible **before the Sign control**, and the Approve /
   mark-ready control is enabled and clickable with rows open (VD6). Then confirm a legacy
   packet (no keys) renders its card unchanged.

## Evaluation Criteria

- [ ] `npx tsc -b` exits 0 and `npm run build` exits 0.
- [ ] A `feature_spec` packet whose payload carries `decisions_required` with two rows and `decisions_verified` with one renders, in order: the verified block and the required block, each row showing its question, owner persona and (for the open rows) why it blocks readiness — verified in a real-browser walkthrough (screenshots or narrated DOM states recorded in the session report).
- [ ] The same walkthrough shows the mark-ready control **enabled and clickable** while open rows are displayed (VD6, Review Note 2) — and clicking it signs the packet as today.
- [ ] A legacy `feature_spec` payload without either key renders its card byte-identical to before the change (the existing fields, no empty block, no `undefined` leak) — same walkthrough.
- [ ] A payload with `decisions_verified` only (no open rows) renders the verified block and no required block (Review Note 6).
- [ ] `git diff --stat` names exactly two changed files under `agent_monitoring/frontend/src/`: `components/PacketContents.tsx` and `copy.ts` (plus `package-lock.json`/build output only if the build tooling writes one).
- [ ] `uv run pytest` exit 0 at session end, count recorded before and after in the implementation log (owed-then-run; no new tests).
