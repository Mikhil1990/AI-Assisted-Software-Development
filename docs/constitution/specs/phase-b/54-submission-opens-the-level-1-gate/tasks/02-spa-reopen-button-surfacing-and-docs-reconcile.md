# Task 02 — The re-open button, the surfaced failures, and the docs reconcile (SPA + docs)

⚠️ **Before you start**

- Read [ADR 0182](../../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
  §2–§4 and the spec plan's §*Review Notes* (notes 4, 5 and 6 are this task's to catch).
- **Task 01's Evaluation Criteria are verified in full before this task starts** (CLAUDE.md §2's
  grouped-session condition). Do not begin if any is unmet — report which and why instead.
- **No new tests (K7).** Verification is the existing suite plus a real-browser pass against a dev
  server's live `/api` (this spec's honest-verification note — phase-b/50 recorded the mocked-`/api`
  caveat; do not repeat it where a live server is in the room).

## Steps

1. **`api.ts`:** `openLevel1Decision` loses its `featureDescription` argument and posts an **empty
   body** (`{}`) — Review Note 4's SPA half. No other caller of the route exists (verified:
   `Dossier.tsx:980` is the only one).
2. **Delete the retype.** In `pages/Dossier.tsx` remove the `desc` state (`:699`), the
   "Describe the feature" textarea (`:789–798`) and the `disabled={!desc.trim()}` condition
   (`:979`).
3. **The re-open button.** The footer button becomes **"Re-open the level-1 decision"**, rendered
   when `canAct` **and** the dossier's latest level-1 gate is **not pending** — i.e. `level_1` is
   `null` (never-opened legacy dossiers, Review Note 6) **or** the gate's status is resolved — and
   hidden while a gate is pending (the gate card's decision actions are then the only way to act).
   It calls `openLevel1Decision(dossier.id)` and surfaces the route's **409** as a readable error
   (double-click protection must not depend on the button hiding alone).
4. **The suggestion-failure note.** On the level-1 card, when the dispatch's `required_personas`
   carries `suggestion_error`, render "suggestion failed: \<reason\> — ratify by hand" directly
   above the proposed set, instead of a bare empty list. Nothing is disabled by it.
5. **The deadlock message.** When the viewer is the requester (`dossier.requested_by` matches the
   identity), an org admin (`isAdmin`), and no Product Manager slot is assigned (no
   `claims.product_manager`, no org slot — the same inputs `_require_level_1_eligible_or_substitute`
   reads), the card's "Waiting on the product manager or an org admin" is replaced by: the requester
   cannot resolve their own request — assign a Product Manager slot (Settings → persona slots).
   Every other non-eligible viewer keeps the generic message (ADR 0182 §4, VD5). Opening is not
   resolving: the re-open button remains available to the admin-requester, and the deadlock message
   still shows after they use it (Review Note 5).
6. **Docs reconcile (VD6).** Update the rows that describe the changed wiring — one fact, one place:
   - `map/05-surface-map.md`: the `POST /api/orgs/{org_id}/dossiers` row (now also opens the
     level-1 approval in-request, response names it) and the `POST /api/dossiers/{dossier_id}/level-1`
     row (shared open path, server-derived description, empty body legal, the pending-approval 409,
     the job's still-pending refresh);
   - `map/03-runtime-flows.md`: the request→level-1 flow row;
   - `docs/architecture/workflows/02-persona-work-cycle.md` rows 1–3 (submit now opens the gate);
   - `docs/product/approval-model.md`'s level-1 open description.
7. **Suite run.** `uv sync --extra dev --extra monitoring && uv run pytest` — report the real count
   (expected **691 passed**, unchanged; no new tests, K7).

## Evaluation Criteria

- `uv run pytest` exits 0 with **691 passed**.
- Live-browser pass against a dev server, each with the observed screen as the signal:
  - submitting a request in `RaiseRequestModal` lands on the dossier page with the level-1 card
    **already pending** — no description ever typed by anyone;
  - the "Describe the feature" textarea is gone; the footer button reads "Re-open the level-1
    decision" and is absent while the gate is pending;
  - with no LLM credentials configured, the card shows the "suggestion failed: … — ratify by hand"
    line above an empty proposed set, and the dossier page still renders normally;
  - signed in as an admin who raised the request with no PM slot assigned, the card shows the
    assign-a-Product-Manager message, not the generic waiting line; a second eligible viewer
    (a non-requester) sees the actionable card and can resolve it;
  - on a resolved gate, the re-open button creates a superseding pending gate and the card's
    decision actions return.
- `git diff --stat` shows the four docs files of Step 6 touched, and no file under
  `docs/constitution/specs/` other than this spec's own `spec-plan.md` Status line.

## Close the loop

Per [ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md):

- **One diary entry** for the whole session in
  [`docs/status/phase-b-implementation-log.md`](../../../../../status/phase-b-implementation-log.md)
  (spec lane — never also a stream ledger), naming stream `agent-context`, the spec, both task
  files, the evaluation signals above, the test count before/after, files touched, and where the
  decisions were recorded (ADR 0182).
- Flip this spec's `**Status:**` line to `built · <date> · …` naming what was and was not verified,
  then run `uv run python scripts/spec_status_rollup.py --write` — never hand-edit a generated
  block.
- `map/03` and `map/05` rows are updated in Step 6 — the docs-sync hook's named reconcile set is
  the checklist, not a suggestion.
