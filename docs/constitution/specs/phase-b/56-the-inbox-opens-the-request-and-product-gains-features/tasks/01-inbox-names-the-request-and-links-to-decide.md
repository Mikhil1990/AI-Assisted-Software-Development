# Task 01 — The Inbox names its request and links out: every request-bound gate decides on the request page

**Spec:** [phase-b/56](../spec-plan.md) · **Session:** one session, two grouped tasks — this is task 01
**Governing ADRs:** [0184](../../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §3, [0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1
**Depends on:** spec phase-b/55 built (the heading is on every card).

## ⚠️ Before you start

- **Spec phase-b/55 must be closed first** — its heading is what every card here renders. If it
  isn't built, stop and schedule it first.
- The kept, uncommitted sketch in `pages/Approvals.tsx` (66 lines: the level-1 summary + link) is
  **design input, not done work** (ADR 0182's session decision). This task generalises its shape and
  may replace it outright. It is untested and not type-checked — do not build on it as-is.
- **Every criterion involving the SPA is verified in a real browser against a live dev server**,
  signed in **as each persona**: plain member, PM slot holder, admin who is not the requester, admin
  who IS the requester (deadlock), and the requester. The phase-b/54 lesson — the page passed, the
  path around it failed. Recipe: scratch DB (`AGENT_MONITORING_DB_PATH`), dummy
  `AGENT_MONITORING_OIDC_*` + 32+ byte `AGENT_MONITORING_SESSION_SECRET`, cookies from
  `auth.create_session_token`, `.venv/bin/agent-cli serve --port 8000` + `npx vite --port 5173`,
  Playwright chromium, base `/app/`.
- The 18 backend-producible approval types (audit 2026-09-21, `_helpers.py:1241–1320, :1657`) are
  the checklist for criteria 4–5: `level_1_decision`, `section_ratification`, `profile_ratification`,
  `seam_change`, `drift_check`, `planning_question`, `ux_intent`, `security_review`, `ui_review`,
  `cloud_change`, `feature_build_pr`, `code_correction_patch`, `feature_spec_build`,
  `policy_guardrail`, `pr_review`, `feature_scope`, `feature_spec` (legacy), `test_coverage`.
- **Request-bound = the approval carries a `dossier_id`.** Only `profile_ratification` and
  `policy_guardrail` are not. Moving the buttons moves nothing server-side: the resolve routes and
  their ADR 0151 checks are unchanged. No migration, no new tests unless asked (K7), no commit/push
  (K8), land on `main` (N18).

## Steps

1. **Request page, per-gate controls (VD5):** verify (and complete where missing) that every
   request-bound gate type is resolvable **on the request page** with its artifact shown (ADR 0113
   §1): the level-1 ratify controls (already there, ADR 0182 §2), `planning_question`'s answer
   threads (move the Inbox card's thread UI), `ui_review`'s approve-opens-`feature_build_pr` chain,
   `section_ratification`'s section text + delta, `seam_change`, `drift_check`, `security_review`,
   `cloud_change`, `feature_spec_build`, `code_correction_patch`, `feature_build_pr`, `pr_review`,
   `feature_scope`, `ux_intent`, `test_coverage`, legacy `feature_spec`. The page gates every
   control behind `canAct`/`canResolve` (ADR 0151) — unchanged.
2. **Inbox card, request line (VD4):** every card, all 18 types, renders the request line — the
   request's heading (phase-b/55's read shape) and kind, the requester by name, what is being
   decided, who is next — parsed from the stored payload (the sketch's pattern). Unparseable or
   missing payload → the card still renders with a "summary unavailable — open the request" note
   and the link; never silent buttons (Review Note 3).
3. **Buttons out, link in (VD5):** for every **request-bound** type, replace the card's decision
   buttons with "Open the request to decide" → the request page (level-1 → `#scope`; each other
   type → its gate's section). `profile_ratification` and `policy_guardrail` keep their in-place
   controls and gain "Not tied to a request" in the request line. `DecisionActions`' other verbs
   (urgency, hold, kill) stay available in the card's menu where they exist today.
4. **Server truth-check:** confirm the level-1 approve from the Inbox is gone — no UI path sends
   `POST /api/approvals/{id}/decision` with `approve` for a request-bound level-1; the only approve
   path is the page's `POST /api/approvals/{id}/approve` with `ratified_personas`/`ratified_repos`
   (ADR 0177 §1). The route's server checks were always authoritative; nothing changes there.
5. Run the full suite and the type check; verify the checkpoint criteria; only then start task 02.

## Evaluation Criteria

All verified in the live browser, per persona, with the real screens observed:

1. **Plain member, level-1 pending:** the Inbox card shows the request's heading ("Bug: …"), kind,
   the requester's display name, and "Open the request to decide"; no Approve/Send-back buttons on
   the card; clicking opens the request page scrolled to the scope gate, read-only for them
   (`canAct` false — no controls, no blank page).
2. **PM slot holder, level-1 pending:** the card routes to the page; the page shows the full scope
   card — request text, kind, suggested sign-offs, repo set (ADR 0177) — and the decision controls;
   approving there sends `ratified_personas` (and `ratified_repos` when changed) and resolves the
   gate. Approving blind from the Inbox is impossible (criterion 4).
3. **Admin who IS the requester** (deadlock org, no PM slot): the card routes to the page, which
   shows the ADR 0182 §4 deadlock message; the Inbox card shows no actionable buttons.
4. **Server truth-check (step 4):** with the dev server logging requests, acting on every
   request-bound card produces **no** `POST /api/approvals/{id}/decision` call — only navigations;
   the page-side approve calls `POST /api/approvals/{id}/approve`.
5. **All 18 types audited in the browser, one pending example each** (seed the scratch DB): every
   card shows the request line (or "Not tied to a request" for the two product-level types, whose
   in-place controls still work); none falls to a bare "This needs your decision" with buttons —
   including `feature_scope`, `ux_intent`, `test_coverage`, `pr_review`, `feature_build_pr`,
   `feature_spec`.
6. **Unparseable payload:** an approval row whose `patch_data` is not the expected shape renders the
   card with the "summary unavailable" note and the link — never buttons, never a crash.
7. `npx tsc --noEmit` clean; the existing suite passes with real counts reported.

## Close the loop

Diary entry lands once, at the end of task 02, in `docs/status/phase-b-implementation-log.md`
(spec lane, stream `frontend-ux` named). Do not commit (K8).
