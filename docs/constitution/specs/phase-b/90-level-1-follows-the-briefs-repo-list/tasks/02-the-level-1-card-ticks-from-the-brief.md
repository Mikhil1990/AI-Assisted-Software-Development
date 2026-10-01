# Task 02 — The level-1 card ticks from the brief

**Spec:** [phase-b/90](../spec-plan.md) · VD1, VD5, VD6, VD9, VD12 · contract rows A5–A10, N4 · session B · no migration

## ⚠️ Before you start

- Confirm `tasks/01` is logged verified in `docs/status/phase-b-implementation-log.md`. If any of its
  criteria is open, stop and say which.
- Read VD1, VD5, VD6, VD9, VD12 and Review Notes 4, 6, 7, 8, 12.
- **SPA only.** No server change, no new payload key: everything comes from `patch_data.dispatch`,
  `patch_data.brief_repos` and `patch_data.brief_repos_unmatched`.
- **The level-1 card is the "Scope and who signs off" card in `Dossier.tsx`** (the request page). The
  Approvals page does not render it.
- **phase-b/88 and /89 hunks are already in** `Dossier.tsx` and `types.ts`, uncommitted. Edit on top.
- Verify on a local stack (scratch SQLite, `agent-cli serve`, built SPA, Playwright) as phase-b/87
  session B did. Seed each Walk case's gate `patch_data` directly; screenshot each browser criterion
  into the implementation log.
- No new test (K7). No commit (K8).

## Steps

1. `agent_monitoring/frontend/src/types.ts::Level1Dispatch`: add
   `realizations: Array<{ repo_connection_id: string; block_key: string }>` (already in the payload,
   `level_1.py::_realization_public`). Add a `Level1GatePayload` type: `{ dispatch: Level1Dispatch;
   brief_repos?: string[]; brief_repos_unmatched?: string[] }`.
2. `agent_monitoring/frontend/src/copy.ts`: a `LEVEL_1_REPOS` block with `notInBrief: (blocks: string)
   => \`not in the brief — proposed because the request text matched ${blocks}\``, `notInBriefShort:
   "not in the brief"`, `briefNamedNone: "the brief named no repos"`, `briefOtherRepo: (r: string) =>
   \`the brief also names ${r} — not proposed, not added\`` and `briefUnmatched: (n: string) =>
   \`the brief names "${n}" — no connected repo has that name\``.
3. `agent_monitoring/frontend/src/pages/Dossier.tsx`, the scope card:
   - parse `brief_repos` / `brief_repos_unmatched` from the gate's `patch_data` beside `dispatch`;
   - `usable = dispatch.repos ∩ brief_repos`; seed `repoSet` to `usable` when it is non-empty, else to
     every `dispatch.repos` entry (VD1, VD12);
   - **re-seed** once when `brief_repos` first appears on a pending gate the PM has not edited yet; never
     overwrite a PM's edit after that (Review Note 6);
   - each unticked repo shows `notInBrief(<names of the touched blocks it realizes>)`, or, when `noMatch`,
     `notInBriefShort` beside the kept "Matched nothing — every repo proposed" label;
   - when `usable` is empty, show `briefNamedNone`;
   - each `brief_repos` id not in `dispatch.repos` shows `briefOtherRepo`; each
     `brief_repos_unmatched` name shows `briefUnmatched` — as text, never a checkbox (VD5).
4. `Dossier.tsx` approve call: always pass `[...repoSet]` as `ratified_repos` for a level-1 gate
   (Review Note 8). `api.ts::approveApproval` is unchanged — it already sends a given list.
5. `npm run build` and `npx tsc --noEmit` in `agent_monitoring/frontend/`.
6. Reconcile the docs the `docs_sync` hook names (`map/05-surface-map.md` level-1 card row) and the Help
   page if it describes the scope card's repo list.
7. Append the session's entry to `docs/status/phase-b-implementation-log.md`. Flip the spec's Status to
   `built` only when every criterion of both task files is recorded verified; otherwise `partial`,
   naming what is open.

## Evaluation Criteria

Criteria 1–4 are watched by the owner on Shown on (app.vyomgrid.com after a deploy the owner asks for);
before that, the builder records the same cases on the local stack with a screenshot each, labelled
"local — not the owner's watch".

1. **(A5)** Walk 1 renders A ticked, B unticked with the "not in the brief" reason. Gate: `dispatch.repos`
   = [A, B], `brief_repos` = [A]. A's box checked, B's unchecked, B's line reads "not in the brief —
   proposed because the request text matched <B's block names>". Also checked locally (Review Note 6):
   with the card already open on a gate that has no `brief_repos`, write `brief_repos` = [A] into the
   gate; after the next 3 s poll the card shows A ticked and B unticked, without a reload.
2. **(A6)** Walk 2 and 3 render every repo ticked; 3 says the brief named no repos. Walk 2: `brief_repos`
   = [A, B] ⇒ both checked, no "brief named no repos". Walk 3: no `brief_repos` key ⇒ both checked and
   "the brief named no repos" shown.
3. **(A7)** Walk 4 shows the unmatched name as a note and not as a checkbox. `brief_repos_unmatched` =
   ["nonexistent-repo"] and a `brief_repos` id outside `dispatch.repos`: both appear as text lines; the
   checkbox count equals `dispatch.repos.length`
   (`document.querySelectorAll('#scope input[type=checkbox]')` restricted to the repo list).
4. **(A8)** Walk 5 shows both labels. `dispatch.note` is the no-match note, `brief_repos` = [A]: A
   checked, the rest unchecked, "Matched nothing — every repo proposed" and "not in the brief" both
   visible.
5. **(A9)** Walk 6: ticking B back on and approving yields two `repo_handoff` packets; Walk 1 yields one.
   Two dossiers on the local stack, approved through the card: `GET
   /api/packets?subject_type=dossier&subject_id=<id>&type=repo_handoff` (spec § Route notes) returns
   1 packet for Walk 1 (approved as shown) and 2 for Walk 6 (B re-ticked). The approve request body
   (browser network log) carries `ratified_repos` in both.
6. **(N4)** Whole suite: `uv run pytest` — passed count not below the count recorded before the first
   edit of session A. Run by the owner if the owner has said tests run only at the end; record who ran it
   and the output line.
7. **(A10)** Owner walks Walk 1–7 — demo on Shown on. After a deploy the owner asks for, on
   app.vyomgrid.com, the level-1 card on the request page, the owner walks all seven steps of request
   09's [contract § Scenario](../../../../requests/09-level-1-follows-the-briefs-repo-list/contract.md):
   (1) brief names A only → A ticked, B unticked with the reason; approve → one hand-off; (2) brief names
   A and B → both ticked; (3) brief failed or absent → every repo ticked, "the brief named no repos";
   (4) brief names a repo no block maps to → a note only, never added; (5) no block matched and the
   brief names A → A ticked, the rest unticked, both labels; (6) PM re-ticks B → approve → two hand-offs;
   (7) approve immediately after submit → blocked until the brief lands. Recorded as a row in request
   09's *Checks and corrections* with the owner's words; the request is accepted only by the owner.
