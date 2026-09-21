# tasks/02 — what was learned renders while open

**Stream `frontend-ux`. No migration. Two API-file touches (read-only, one additive key) + three
SPA files: `api/_app.py` (the dossier read's `learnings` key), `frontend/src/types.ts`,
`frontend/src/pages/Dossier.tsx`, `frontend/src/components/RecommendationsBlock.tsx`.** No new
route, no store change.

## ⚠️ Before you start

- Read [ADR 0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
  §3a/§3d in full, and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:**
  cards filter by sequence position, not persona (VD3); grandfathered requests fall back to
  all-entries time order (VD3, Review Note 6); non-promoted recommendations never appear in
  `learnings` (VD6); the block is content, never a control (ADR 0162; Review Note 2 — a learning
  never disables a sign control).
- Read how U10 built the additive keys you extend: `section_artifacts` / `session_id` on
  `api_get_dossier` (`_app.py:4408` and its `dossier_section_artifacts` helper) — same
  absent-on-older-responses convention, composed server-side per read.
- Read `request_sequence` (`_helpers.py`, ADR 0185 §1's one ordering source) and its
  `Dossier.tsx` consumer (`sequenceStages` / `yourTurn`) — the card block's position filter reads
  the **same payload the page already fetches**; no second ordering, no second fetch.
- Read `Dossier.tsx`'s gate-card structure (the live card's artifact-then-controls order ADR 0187
  established) and `RecommendationsBlock.tsx` — the promote affordance is a verb on the existing
  block, visually distinct from the sign-off line, never countable as an approval (ADR 0062).
- Read the phase-b/54 standing rule: **exercise each persona's path in and out of a request in a
  real browser** before calling the SPA criteria met.
- Tasks/01's Evaluation Criteria are verified in full before this task starts (the grouped rule).

## Steps

1. **The `learnings` key.** On `api_get_dossier`, an additive `learnings` key composed from
   `db.list_dossier_learnings(conn, org_id, dossier_id)` — newest first, each entry
   `{event, text, origin_kind, origin_type, origin_id, author_persona, author_user_id,
   created_at}`. Read-only; no new route; absent on older API responses. Bounded to the one query
   (Review Note 7 — the page polls every 3s).
2. **"What was learned so far" while open.** A read-only block on the request page (near the
   section cards, before Activity) rendering the `learnings` entries: event-labelled, attributed,
   timestamped, `origin` named (which gate/section it came from). **Distinct from U11's close-time
   `## The decision record`** — that one renders only on the closed digest (VD6). An empty ledger
   renders no heading, or the same honest `_none yet_` state pattern ADR 0187 §3 uses elsewhere —
   never an empty bordered box (Review Note 8). React keys from entry `id`, never from text.
3. **"What earlier steps learned" on live cards.** On each live gate card, a pre-filled read-only
   block above the controls: the `learnings` entries whose origin step **precedes the live step**
   in `request_sequence` (map `origin_type` gate types and section keys to sequence step keys —
   `_SECTION_ORDER`'s vocabulary; a `recommendation` origin maps to its attached gate's step).
   Grandfathered (`sequenced: false`) requests: no sequence to compare → render **all** entries,
   `created_at` order (VD3, Review Note 6). The block renders for every persona reading the card —
   the §11 signer sees §12's send-back (no persona filter).
4. **The promote affordance.** On `RecommendationsBlock`, a "Promote to the request's learnings"
   verb per recommendation — visible to the attached gate's owning persona and the org admin only
   (the same rule the route enforces; hide, don't disable, for others), POSTs the promotion route,
   then refreshes the page's data (the poll picks the new entry up; no optimistic insert). The
   verb is never styled as, or next to, a sign-off (ADR 0062); it does nothing to the
   recommendation row's own display (Review Note 3).
5. **Poll stability.** The page polls every 3s: the new blocks must not flash, collapse-state must
   not reset, and a promoted entry appearing mid-view must not scroll-jack the reader (Review
   Note 7).

## Evaluation Criteria

Verify with `npx tsc -b` and `npm run build` (both exit 0) and a real-browser walkthrough (the
phase-b/54 rule) against a dev server with a temp DB seeded through the real routes. Record the
pytest counts before/after (identical — no tests added, K7; the suite run is owed once at this
grouped session's end and reported, never claimed without running it).

1. **The open request shows its learning.** Seed: send §12 back with reason R, resolve the next
   gate `approve_with_conditions` with condition C, promote one recommendation. The open request
   page's "What was learned so far" block lists all three — event-labelled, attributed, newest
   first — and each is clickable-through to nothing (plain text; no dead anchors).
2. **The later card pre-fills.** With the sequence live on a later step (e.g. §11's signer's
   turn): the live card's "What earlier steps learned" block shows the §12 send-back and the
   conditions entry, **not** any entry originating from the live step itself or later. A
   recommendation that was **not** promoted appears nowhere in either block.
3. **Grandfathered requests degrade forward.** On a `sequenced: false` request with entries: the
   block shows **all** entries in `created_at` order. With zero entries: no empty box — the
   ADR 0187 §3-style honest empty state, consistently across all five cards and the page block.
4. **Promotion works, for the right hands.** As the owning persona: the verb appears, POSTs, the
   entry appears in both blocks after refresh, and the recommendation row's own display is
   unchanged. As a non-owner member: no verb rendered (and the route would 403 — already verified
   in tasks/01). Nothing about the promotion changes sign controls on any card.
5. **Sign controls are untouchable by learnings.** A card whose block shows a `rejected` entry
   with a harsh reason renders its sign controls exactly as usable as a card whose block is empty
   (Review Note 2 — ADR 0113 §1). Verify by rendering both states and diffing the controls'
   DOM/behaviour.
6. **Poll stability.** With the page open across ≥3 polls (10s), no layout flash, no collapse
   reset, no duplicate-key console warning, in both the seeded and the empty case.
7. **Type/build/baseline.** `npx tsc -b` exit 0 · `npm run build` exit 0 · `uv run pytest` count
   identical to the session's recorded baseline (report both numbers).
8. **Diff scope.** `git diff --stat` shows `_app.py` (the one key), `types.ts`, `Dossier.tsx`,
   `RecommendationsBlock.tsx` only — plus this spec's docs.
