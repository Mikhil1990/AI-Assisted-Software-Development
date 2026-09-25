# Task 04 — The focused question dialog, and the §01/§03 question counts

**Spec:** [phase-b/69](../spec-plan.md) · **ADRs:** [0205](../../../../../decisions/0205-a-question-reaches-its-person-as-a-focused-dialog-that-opens-on-their-next-visit-one-question-at-a-time.md), [0206](../../../../../decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) §3 · **Session:** C (stream `frontend-ux`) · **Depends on:** session A built (`blocking` on questions, intake questions exist) · **Migration:** none · **SPA only**


> **2026-09-25 — dialog half retired by [ADR 0211](../../../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md).** Do not build the self-opening dialog (VD10). Build only the §01/§03 question counts (VD11), with the "view" link going to the request page's `#waiting-on-you` section, not the Inbox. See the spec-plan note under Verified Decisions.

## ⚠️ Before you start

1. **Session A is built.** The dialog sorts by `blocking`, and the §01/§03 counts need intake
   questions to exist. Session B is not required.
2. **Read ADR 0205 in full.** These points are decided and not open for a build session:
   - **The dialog is not a second answer path** (Review Note 4). It posts to the same approve and
     reject routes with the same payload the Inbox card sends.
   - **The thread component is moved, not copied.** After this task there is exactly one
     implementation of the question thread.
   - **Admins are not prompted with other people's questions** (Review Note 6). The fetch is
     `assigned_to=me`, never the admin-widened list.
   - **Nothing polls.** One fetch per page navigation. **Later** is remembered only for this
     browser session (`sessionStorage`), never on the server.
3. Read this spec's VD10–VD11.
4. Read the code this task changes, all under `agent_monitoring/frontend/src/`:
   - `pages/Approvals.tsx`: `hasQuestionThread` (line 491), the thread render (~line 1022) and the
     answers wiring into the decision bar (~lines 1348–1362);
   - `App.tsx`: the authenticated shell, the `ToastProvider` wrappers (lines 195 and 255) and
     `<Outlet />` (line 160);
   - `pages/Dossier.tsx`: `FeatureBriefLead` (lines 405–421);
   - the server list route `GET /api/approvals` (`_app.py`, ~line 4022) and
     `_helpers.SECTION_ACCOUNTABLE_PERSONA` (`_helpers.py:1772`).
5. **Baseline:** `cd agent_monitoring/frontend && npm run build` (and the typecheck script if
   separate) pass before your first edit. Record the output.

## Steps

1. **Extract the thread.** Move the `planning_question` thread (question list, per-question
   answer inputs, the answers draft state and the approve-blocked rule) out of `Approvals.tsx` into
   `components/QuestionThread.tsx`. `Approvals.tsx` imports it and renders exactly what it rendered
   before. No behaviour change on the Inbox card.
2. **The dialog** (VD10). Add `components/QuestionDialog.tsx`, mounted once inside the
   authenticated shell in `App.tsx` (inside the `ToastProvider`, beside the `<Outlet />`). On each
   route change, it fetches `GET /api/approvals?assigned_to=me&status=pending`, keeps
   `type === "planning_question"`, drops ids held in `sessionStorage`, and sorts blocking first,
   then oldest. If any remain, it opens a modal with the first one: a heading naming the feature,
   the `QuestionThread`, and three actions: **Answer** (the same approve call the Inbox makes),
   **Send back** (the same reject call, reason required) and **Later** (write the id into
   `sessionStorage`, close). After Answer or Send back, the next question shows; when none remain
   the dialog closes. It uses the existing modal primitive, is keyboard reachable, and closes on
   Escape as Later.
3. **The §01/§03 cards** (VD11). In `FeatureBriefLead`, when the brief's `decisions_needed` items
   carry `persona`, replace the list with "*N questions open · M answered* — view", counting only
   questions whose `persona` is the section's accountable persona. "view" links to the Inbox
   filtered to this dossier. The counts come from the dossier's `planning_question` approvals
   (already fetched on the page, or one list call filtered by dossier). A brief whose items carry
   the old `for:` key renders its list as stored.
4. **Wording.** Any new user-facing strings go in the existing copy module beside
   `FEATURE_BRIEF`, in plain language with no code terms.
5. **Docs reconcile.** `docs/status/backend-ui.md` (the dialog), and whatever the `docs_sync` hook
   names.

## Evaluation Criteria

1. **It builds.** `npm run build` (and the typecheck) exit 0 (paste the tail of the output).
2. **One thread implementation.** `grep -rn "hasQuestionThread\|pqQuestions" src/ | grep -v
   QuestionThread` shows only the import and usage sites, and the answer-input markup exists only
   in `components/QuestionThread.tsx`.
3. **The dialog in a browser.** A Playwright run against a local `serve` with two pending
   questions assigned to the signed-in user (one blocking, one assumed) shows, with screenshots:
   - the dialog opens on navigation with the blocking question first;
   - **Later** closes it, and it does not reopen on the next navigation in the same tab;
   - in a fresh session it reopens, **Answer** resolves the question (the approval row is
     `approved` with the answer stored) and the next question shows.
4. **Admins see only their own.** Signed in as an admin with no questions assigned, while another
   member has one pending, no dialog opens (screenshot).
5. **The cards.** A dossier with two open and one answered product-manager intake questions shows
   "2 questions open · 1 answered — view" on §01 (screenshot). A dossier with an old `for:` brief
   shows its stored list.
6. **Nothing else moved.** `uv run pytest` count equals the last recorded baseline (no Python was
   touched). `git status` shows changes only under `agent_monitoring/frontend/src/` and docs.
