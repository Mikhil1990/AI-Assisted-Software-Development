# Task 03 — The surfaces show the whole sequence, count only the live step; full-suite close-out

**Spec:** [phase-b/57](../spec-plan.md) · **Session:** Session B (SPA surfaces + close-out) — this is task 03
**Governing ADR:** [0185](../../../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §8
**Depends on:** Session A (tasks 01–02) verified in full.

## ⚠️ Before you start

- **Session A's Evaluation Criteria must all be met and verified first.** A server that cannot be
  trusted to open one gate at a time cannot be rendered honestly by any surface.
- Closed decisions — never re-open them: the request page shows the **whole sequence**; upcoming
  steps show label, persona, and **"waiting for \<earlier step\>"**, read-only, **no controls**
  (Q6, ADR 0113 §1); the Inbox, badge counts, Home's "Needs you" and Activity fire and count
  **only the live step** (Q7); the admin-requester deadlock message still renders (ADR 0182 §4);
  grandfathered requests render exactly as today (Q2).
- **Every SPA criterion is verified in a real browser against a live dev server, signed in as each
  persona:** plain member, PM slot holder, admin non-requester, admin requester (deadlock), and the
  requester. The phase-b/54/56 recipe: scratch DB (`AGENT_MONITORING_DB_PATH`), dummy
  `AGENT_MONITORING_OIDC_*` + 32+ byte `AGENT_MONITORING_SESSION_SECRET`, cookies from
  `auth.create_session_token`, `.venv/bin/agent-cli serve --port 8000` + `npx vite --port 5173`,
  Playwright chromium, base `/app/`.
- **The close-out is this task's last step and gates the Status flip** — the product owner's
  standing instruction (2026-09-21): run the full test suite at the end of all tasks in Mode B.
  `uv` is broken — `.venv/bin/python -m pytest`. No new tests (K7), no commit/push (K8),
  land on `main` (N18).

## Steps

1. **Request page — the whole journey.** The request page renders every step of the stored order
   (and the fixed build chain) from the sequence helper's server payload: the live step with its
   artifact and sign controls (unchanged G13 page-mode — Review Note 12), upcoming steps as
   read-only rows — label, owning persona, "waiting for \<earlier step\>" — using the
   `StageStrip` vocabulary (`Dossier.tsx:1562`), skipped steps shown as skipped, never hidden.
   No sign control exists anywhere for a non-live step — there is no button to hide: the payload
   carries no control for it.
2. **One source, three surfaces.** `request_summary` (refactored in task 01),
   `featureStages`/`yourTurn` (`Dossier.tsx:1394,1421`) and the new sequence strip all read the
   one server payload. Sessions' stage and "waiting on" lines for a sequenced request come from
   the same helper output — a Sessions row and the request page strip cannot disagree.
3. **Counts only the live step.** For a sequenced request, the Inbox badge, Home's "Needs you",
   and Activity's waiting rows count and show only the live step — by absence of rows (task 02),
   verified per surface. The admin sees the live step in their Inbox regardless of whose turn it
   is (first substitute, ADR 0045 §5) and sees no other step.
4. **Both shapes everywhere.** Every surface renders a grandfathered request (no stored order)
   exactly as today — same cards, same counts, same controls. Verify a pre-ship request and a
   post-ship request side by side in the browser (Review Note 10).
5. **Deadlock honesty.** The admin-requester's level-1 step still shows ADR 0182 §4's deadlock
   message on the page; the sequence stays parked there.
6. **Docs and map reconciliation** — this task's slice: `map/03` rows for `Dossier.tsx` /
   `Approvals.tsx` / Home / Activity reads, `map/05` if the wire payload shape changed,
   `workflows/02-persona-work-cycle.md` (steps open in sequence; the live step is the only
   decidable one), `docs/product/approval-model.md` + `docs/product/hitl-decision-model.md`
   (gate lifecycle: opens when its turn comes), the `docs/help/` pages that describe the approvals
   flow. The `docs_sync` hook's list per edit is the reconcile set.
7. **Full-suite close-out (the standing Mode B instruction).** Run
   `.venv/bin/python -m pytest` — record before/after counts in the implementation log. Then, and
   only then, flip this spec's Status line to `built` (dated, tests counted), and run
   `.venv/bin/python scripts/spec_status_rollup.py --write` then `--check` (must exit 0).

## Evaluation Criteria

All verified in a real browser, as each persona named above, before the session closes:

1. **The strip:** opening a sequenced request shows every step in the stored order; exactly one is
   live with controls; upcoming steps are read-only with the waiting-on line; `not_required` steps
   show as skipped. As **plain member**: the page renders read-only, no 403, no blank (Review
   Note: ADR 0018/0037).
2. **No early controls:** for the persona of step 4 (of 5), the DOM contains no sign control for
   step 4 while step 3 is live — assert on rendered controls, not on visibility CSS.
3. **Counts:** with a sequenced request at step 3, the Inbox badge shows that one decision;
   Home's "Needs you" lists only its holder; Activity's waiting row names only it. After
   resolving step 3, step 4's holder sees the badge/Needs-you/waiting-row update **without any
   server-side change other than the resolve**.
4. **Admin substitute:** as admin non-requester, with the live step's slot unassigned, the admin's
   Inbox shows exactly that one step; resolving it advances the sequence (ADR 0045 §5 in order).
5. **Deadlock:** as admin requester, the level-1 step is live, barred, and the deadlock message
   renders on the page.
6. **Both shapes:** a grandfathered request's page, Inbox card, badge count and Home section are
   pixel-equivalent to the pre-change build for the same data (browser-verified, not assumed).
7. **Close-out:** `.venv/bin/python -m pytest` exits 0 with the count recorded in the log; the
   Status line is flipped; `.venv/bin/python scripts/spec_status_rollup.py --write && .venv/bin/python
   scripts/spec_status_rollup.py --check` exits 0 (no drift in specs/README, not-built,
   unit-catalog, CLAUDE.md §8).
8. **Reconciled:** every doc section the `docs_sync` hook named during this task is reconciled;
   `workflows/02`, `approval-model.md`, `hitl-decision-model.md` and the `docs/help/` approvals
   pages describe the sequenced flow; no `<!-- BEGIN GENERATED -->` block hand-edited.
