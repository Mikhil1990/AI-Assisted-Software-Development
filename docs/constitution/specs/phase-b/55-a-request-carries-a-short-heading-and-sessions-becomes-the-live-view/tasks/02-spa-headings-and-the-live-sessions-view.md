# Task 02 — SPA: the heading everywhere a request is named, and the Sessions list becomes the live view

**Spec:** [phase-b/55](../spec-plan.md) · **Session:** one session, two grouped tasks — this is task 02
**Governing ADRs:** [0183](../../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md) §1–§4, [0184](../../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §1
**Depends on:** task 01's Evaluation Criteria are met and verified **in full** before this file starts.

## ⚠️ Before you start

- Task 01 is done: `0062` landed, the intake fallback and the job pass verified. If any of task 01's
  criteria is unverified, stop and finish it first (CLAUDE.md §2: a group that reaches its last task
  with the first task's criteria unchecked has already failed).
- **Every criterion involving the SPA is verified in a real browser against a live dev server**
  (`.venv/bin/agent-cli serve --port 8000` + `npx vite --port 5173`, Playwright chromium, base path
  `/app/`) — not mocked `/api`. Signed in **as each persona**: plain member, PM slot holder, admin
  who is not the requester, admin who IS the requester (deadlock), and the requester. This is the
  lesson phase-b/54 paid for: criteria per persona, or the Inbox/surroundings regress exactly as
  they did there.
- The request page itself is **already correct** — do not "fix" it (ADR 0182 §2/§4 stand). This task
  adds the heading and the doors into the page; it does not touch `canAct`/`canResolve` logic.
- Scratch-DB + cookie recipe in task 01's Before-you-start. No new tests unless asked (K7); no
  commit/push (K8); land on `main` (N18).

## Steps

1. **Request page:** render the heading as the page's title line — `<Kind>: …` — above the request
   text, with no edit or regenerate control anywhere (VD2). A null-`title` (legacy) dossier renders
   the derived fallback — never blank (Review Note 1).
2. **Sessions list re-face (VD6):** each row shows the request's heading, the kind label, the stage
   (Request → Scope agreed → Sign-offs → Built → Closed, from the same data the stage strip uses),
   a "waiting on \<who\>" line (computed from the same server data `yourTurn()` uses — a person or
   a persona, e.g. "Waiting on the product manager" / "Waiting on Pat Patel"), and its age; rows
   newest first; a **"waiting on me"** filter (data-filtered, same list for every member — Review
   Note 7); the whole row links to `/orgs/:orgId/dossiers/:dossierId`. Replace the digest-preview
   list view and the repo/actor filters; the session detail keeps the digest for now (it moves to
   Features/the request page in spec phase-b/56).
3. **Empty and stuck states (ADR 0184 §1):** zero requests → an honest empty state ("No requests yet
   — raise one with + New request", pointing at the one primary action, ADR 0162). A request with a
   sent-back or dropped gate stays listed with its waiting-on line naming where it is stuck.
4. **Docs reconcile** (one fact, one place): `map/05`'s sessions + dossier rows (the live view, the
   `title` column, the read shape), `map/03`'s intake flow row (the fallback heading), `map/01`'s
   feature-map rows for Sessions, and `docs/status/frontend-ux.md` gets no entry here (the diary
   entry below is the one write). Then flip this spec's `**Status:**` line and run the rollup:
   `.venv/bin/python scripts/spec_status_rollup.py --write`, confirm `--check` is clean.
5. Append **one** dated diary entry to `docs/status/phase-b-implementation-log.md` (spec lane,
   naming stream `frontend-ux`): spec, task files, steps done, criteria met/verified with signals,
   test counts before/after, files touched, decisions this session made and where they are recorded,
   where the next session starts. Never rewrite an earlier entry; never hand-edit a generated block.

## Evaluation Criteria

All verified in the live browser, signed in as each persona named, with the real screens observed:

1. **Requester submits a request** (kind `bug`, text ≥ 12 words): the redirect lands on the request
   page showing the fallback heading "Bug: …" immediately — before the job runs. Held job
   (`AGENT_ORCHESTRATOR_MAX_WORKERS=0`): the heading stays the fallback; release the job: the
   heading is replaced and the page shows the LLM words (or, with no credentials, the fallback plus
   the recorded `heading_error` note — the page never blocks or blanks).
2. **Plain member** opens Sessions: every row shows heading + kind + stage + "waiting on …" + age;
   zero rows show `Dossier <8 chars>` or a raw PR URL as a title; clicking any row lands on that
   request's page (`/app/orgs/<org>/dossiers/<id>`), which renders read-only (no decision controls
   for them, no blank page).
3. **PM slot holder** sees the same list, plus their "waiting on me" filter isolates the row whose
   gate waits on them; the row's waiting-on line names the product manager (them, by name —
   ADR 0181's display name, never a bare email).
4. **Admin who IS the requester** (deadlock org, no PM slot): the Sessions row still renders the
   waiting-on line ("Waiting on the product manager"), and the request page still shows the ADR 0182
   §4 deadlock message — the heading changes nothing about the bar (Review Note: the deadlock stays
   visible).
5. **Legacy request** (row created before `0062`, title null): renders the derived fallback heading
   on the request page and in its Sessions row — never a blank heading (Review Note 1).
6. A request whose `open-dossier` run ended `succeeded` still shows its human waiting-on line in
   Sessions — never "done" (Review Note 6).
7. `npx tsc --noEmit` clean; `npm run build` clean.
8. Docs: the `map/` rows and this spec's Status line are updated; the rollup `--check` exits 0; the
   diary entry exists (one, in the phase-b log).

## Close the loop

The diary entry of step 5 is the session's one write (ADR 0066). The docs reconcile set of step 4 is
exhaustive for this task; anything the hook names beyond it is reconciled too. Stop after this task:
the spec is closed, do not start phase-b/56's work in this session.
