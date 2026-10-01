# Spec Plan: Level 1 follows the brief's repo list — the brief pre-ticks the repo checkboxes, the keyword join stays the ceiling

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U47** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0241](../../../../decisions/0241-the-brief-pre-ticks-level-1s-repo-checkboxes-the-keyword-join-stays-the-ceiling.md)
(the brief pre-ticks level 1's repo checkboxes; the keyword join stays the ceiling) · amends
[0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) §1.
**Status:** `partial` · 2026-10-01 · unit U47 · decisions closed 2026-10-01 (read-back #1–#9 ✓); both sessions built, uncommitted, no migration, no new test (`tasks/01` session A verified A1–A4/N1–N3 on a scratch SQLite DB with a stub model; `tasks/02` session B, SPA only, `tsc` and `npm run build` exit 0, A5–A9 verified on a local stack with Playwright). **Open:** the owner's demo (`tasks/02` criterion 7 / A10, waits for a deploy the owner asks for) and the full `uv run pytest` (N4, owner runs it; baseline 691). **Not verified:** Postgres, a real model's choice of repo names, the Sign *button*'s production path.
**Request:** [09-level-1-follows-the-briefs-repo-list](../../../requests/09-level-1-follows-the-briefs-repo-list/request.md)

This spec moves the whole of request 09's scenario: *"I submit a request on a product with two repos, A
and B, whose blocks both match the request text, and the brief names only A. I open the level-1 card and
see A ticked and B unticked with the reason it was proposed. I approve, and only A gets a hand-off."*

The contract is request 09's [contract.md](../../../requests/09-level-1-follows-the-briefs-repo-list/contract.md):
C1–C9 and acceptance rows A1–A10, N1–N4. Nothing here re-decides it. Three gaps the contract left open
were answered by the owner this session (statements #3–#5) and are recorded as VD10–VD12.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| A | `tasks/01` | none | the intake prompt chooses repos from the product's `owner/name` list; the `open-dossier` job writes `brief_repos` / `brief_repos_unmatched` onto the **pending** level-1 gate; a re-opened gate carries the same two keys from the stored brief |
| B | `tasks/02` | none | the level-1 card ticks each proposed repo per ADR 0241, labels every unticked repo, shows the brief's other repos as notes, and always sends the ticked set as `ratified_repos`; the owner's demo |

Order is strict: A → B. Session A's Evaluation Criteria are verified and logged before session B starts.

**Test baseline:** CLAUDE.md §8 records `691 passed`. Not re-run in this writing session (owner
instruction, statement #6). The owner runs the full suite once at the end (owner preference). A session
records the count it finds before its first edit and says so if it differs. **No new test** (K7).

**Deploy:** pushing to `main` deploys app.vyomgrid.com, never without the owner asking (K8). The demo
(`tasks/02` last criterion) runs after a deploy the owner asks for.

**Postgres:** one store function is added (`refresh_level_1_brief_repos`, VD3) and one gains an optional
keyword (`create_level_1_decision_approval`, VD10), each in **both** `db_sqlite.py` and `db_postgres.py`.

**Lands after phase-b/88 and phase-b/89.** Four files this spec edits are already modified, uncommitted,
by those specs: `agent_core/agents/product_understanding.py`, `agent_monitoring/api/_helpers.py`,
`agent_monitoring/frontend/src/pages/Dossier.tsx`, `agent_monitoring/frontend/src/types.ts`
(phase-b/86 and /87 also touch them, already committed). Build on the tree as it is; never revert or
reformat another spec's hunk. `agent_core/cli/dossier.py`, `agent_monitoring/db.py`, `db_sqlite.py`
and `db_postgres.py` are clean at writing time.

---

## Problem

Correction-ledger finding #12: *"Level 1 ignores the brief's own repo list. The brief said only
personalAgent is touched; level 1 matched by keyword and cut a hand-off for both repos."*

- The level-1 gate opens at submission (`_app.py` intake route → `_helpers.py::open_level_1_for_dossier`)
  with `dispatch` from `level_1.py::compute_level_1_dispatch` — a keyword join, before any model runs.
- The card (`Dossier.tsx`, the "Scope and who signs off" card) seeds its repo checkboxes once per gate
  from `dispatch.repos`, all ticked, and sends `ratified_repos` only when the set changed.
- The brief's `touches.repos` is drafted later by the `open-dossier` job
  (`agent_core/cli/dossier.py::_compute_and_store_required_personas`) and stored on the dossier. Nothing
  on the level-1 path reads it. The prompt is shown each connection's raw `remote_url`, so the names it
  returns are free text with no defined match to a connection.

---

## Decisions Required Before Implementation

None open. Every decision is closed by the contract (C1–C9) or by the owner this session (statements
#3–#5). The owner's read-back was confirmed 2026-10-01 (statement #9).

---

## Verified Decisions

**VD1 (C1, ADR 0241).** The brief informs which proposed repos are ticked; the join's `dispatch.repos`
is the ceiling. A repo is ticked iff it is in `dispatch.repos` and in `brief_repos`. If no repo is in
both, every proposed repo is ticked (VD12).

**VD2 (C2).** `compute_level_1_dispatch` is unchanged: no brief argument, no LLM, no new read.
`agent_monitoring/level_1.py` is not edited at all.

**VD3 (C3).** The `open-dossier` job, in the same step that stores the brief and proposed personas
(`_compute_and_store_required_personas`, right after `set_dossier_feature_brief`), writes two keys into
the **pending** level-1 gate's `patch_data`, at the top level beside `dispatch`:
`brief_repos` (the brief's repos matched to connection ids, VD4) and `brief_repos_unmatched` (the names
that matched no connection). It is written only when the brief parsed (`brief is not None`). The write
is one new store function, `refresh_level_1_brief_repos(conn, org_id, dossier_id, brief_repos,
brief_repos_unmatched) -> bool`, in `db_sqlite.py` and `db_postgres.py` and exported through `db.py`,
mirroring `refresh_level_1_dispatch_personas` exactly: the dossier's newest `level_1_decision`, only if
`pending`, and the `UPDATE … AND status = 'pending'` guard in SQL. It never touches a resolved gate.

**VD4 (C4, owner #4).** A connection's **name** is `owner/name`: the last two path segments of its
`remote_url`, trailing `/` and `.git` stripped — the convention of the Product page's `repoLabel`
(`frontend/src/pages/product/repos.tsx`). It never carries a URL credential. The intake prompt is given
the list of the product's connected repo names and told to choose `touches.repos` only from it. One
matcher, `match_brief_repos(connections, names) -> (ids, unmatched)`, lives in
`agent_monitoring/api/_helpers.py` beside `open_level_1_for_dossier` and is the only place a name is
matched: exact, case-insensitive, whole string. A name that matches no connection goes to `unmatched`;
a name shared by two connections matches neither and goes to `unmatched`. No substring, prefix or
fuzzy match.

**VD5 (C5).** A repo in `brief_repos` that is not in `dispatch.repos` is shown on the card as a note and
never becomes a checkbox or part of `ratified_repos`.

**VD6 (C6).** The card lists every repo in `dispatch.repos` with a checkbox, ticked per VD1.
- An unticked repo carries *"not in the brief — proposed because the request text matched <block
  names>"*, the block names being the touched blocks that repo realizes (`dispatch.realizations` joined
  to `dispatch.blocks[].name`).
- In the no-match fallback the existing *"Matched nothing — every repo proposed"* label (ADR 0177 §2)
  stays, and an unticked repo carries *"not in the brief"* beside it.
- When the brief gave no usable repo the card says *"the brief named no repos"*.
- Each name in `brief_repos_unmatched` and each VD5 repo is a note, not a checkbox.
- The card **always** sends the ticked set as `ratified_repos` (today it sends only when changed).
- *Amended 2026-10-01 (owner, request 09 statements #11–#14; code review M4):* with **every** proposed repo
  ticked the card sends **no** `ratified_repos`, so the server keeps the full keyword match and its predicted
  touches lose no block that no repo realizes (and are not emptied when `dispatch.repos` is empty). Any narrower
  ticked set — the brief's untouched pre-ticks included — is still sent, so Walk 1 holds. Repos read as
  `owner/name` (from `GET /orgs/{org}/repos` via `repoLabel`), never a connection id or a URL; the ids stay the
  values sent (D4, L1). Server unchanged.
- The wording lives in `frontend/src/copy.ts`. No new server field: the reasons are built in the SPA
  from `dispatch` and the two `patch_data` keys.

**VD7 (C7).** The API default is unchanged: `ratified_repos` omitted ⇒ the join's full list
(`_approve_level_1_decision`). The server never defaults to `brief_repos`.

**VD8 (C8).** Approval while the brief is still being computed stays blocked by the existing
`required_personas_pending` guard (`level1_signers_pending` refusal). No new guard, no race handling.

**VD9 (C9).** A dropped repo's hand-off is withdrawn and never cut (`_withdraw_dropped_repo_handoffs`,
unchanged); a PM re-tick restores it.

**VD10 (owner #3 — re-opened gate).** A level-1 gate opened by `open_level_1_for_dossier` after the brief
exists (the "Re-open the level-1 decision" button) carries the same two keys: the opener reads the
dossier's stored brief (`db.get_dossier_feature_brief(...)["touches"]["repos"]`), runs it through
`match_brief_repos`, and stores `brief_repos` / `brief_repos_unmatched` at gate creation (an optional
keyword on `create_level_1_decision_approval`, both backends; absent ⇒ neither key written). That read is in
the opener, never in `compute_level_1_dispatch` (VD2). At submission the brief does not exist yet, so the
keys are absent and VD3 fills them.

**VD11 (owner #4).** See VD4 — `owner/name` is the name.

**VD12 (owner #5 — no usable repo).** A brief repo is usable iff it is matched (VD4) **and** in
`dispatch.repos`. When none is usable — brief failed, brief absent, every name unmatched, or every
matched repo outside the join — every proposed repo is ticked, the card says the brief named no repos,
and any matched-but-outside repo is shown as a VD5 note.

---

## Existing System Fit

| Piece | Where | Reused or changed |
|---|---|---|
| Keyword join | `agent_monitoring/level_1.py::compute_level_1_dispatch` | untouched (VD2) |
| Gate opener | `agent_monitoring/api/_helpers.py::open_level_1_for_dossier` | gains the VD10 read |
| Pending-gate refresh pattern | `db_sqlite.py` / `db_postgres.py::refresh_level_1_dispatch_personas` | copied for VD3 |
| Brief draft + store | `agent_core/cli/dossier.py::_compute_and_store_required_personas`, `db.set_dossier_feature_brief` | VD3 write added |
| Intake prompt | `agent_core/agents/product_understanding.py` (`touches.repos` line, repo input) | VD4 name list |
| Approve | `_helpers.py::_approve_level_1_decision` | untouched (VD7, VD8) |
| Withdraw | `_helpers.py::_withdraw_dropped_repo_handoffs` | untouched (VD9) |
| Level-1 card | `frontend/src/pages/Dossier.tsx` (scope card), `types.ts::Level1Dispatch`, `api.ts::approveApproval`, `copy.ts` | changed (VD6) |

## Blast radius

- **Server:** two key writes into an existing JSON column; one opener read; one prompt change. No route,
  table, column or packet key added (N9).
- **Card:** the seed, the labels, and the always-send of `ratified_repos`. The Approvals page does not
  render a level-1 card (its decide row excludes `level_1_decision`), so it is not touched.
- **Other callers of approve** (CLI, API without `ratified_repos`) see no change (VD7).

---

## Review Notes — regressions that pass a naive reading of the criteria

1. **`level_1.py` is not edited, not even a comment** (N1). The matcher goes in `_helpers.py`.
2. **No server default to `brief_repos`** (C7, N2). Only the card sends the trimmed set; an omitted
   `ratified_repos` still cuts one hand-off per join repo.
3. **A resolved gate is never rewritten** (A4). The pending check is in the SQL `UPDATE`, not only in
   Python — a gate approved between the read and the write must stay as it was.
4. **Never add a repo** (C5, ADR 0177 "trim or restore, never invent"). A brief repo outside
   `dispatch.repos` is a note, never a checkbox, never in `ratified_repos`.
5. **Exact match only** (C4). Substring, prefix, short-name-only or fuzzy matching is the failure mode of
   the join this fixes. A name shared by two connections matches neither.
6. **The card must re-seed when `brief_repos` lands.** Today it seeds once per `gate.id`, at a moment
   when the job has not finished; a builder who only changes the seed source still shows every repo
   ticked. Re-seed when the gate's `brief_repos` first appears, and never overwrite a PM's own edits
   after that.
7. **"Tick everything" is not a pass.** A card that ticks every repo satisfies Walk 2 and 3 but fails
   Walk 1 and 5 (A5, A8).
8. **Always send `ratified_repos`.** With today's "only when changed" rule, a card seeded to A-only that
   the PM approves untouched sends nothing, and the server cuts A and B.
   *(2026-10-01: narrowed by the VD6 amendment — only an all-ticked set is omitted; an A-only card still sends `[A]`.)*
9. **Reuse the guard** (C8). `required_personas_pending` already blocks approval until the job's call
   (which drafts the brief) lands. Do not add a second guard or a brief-specific wait.
10. **Both backends** for `refresh_level_1_brief_repos`. Same signature, same guard.
11. **Names never carry a credential.** Today's prompt input passes raw `remote_url`; the VD4 name is
    built from the last two path segments, which drops any userinfo (unit X3's `credential_in_url`).
12. **"Matched <block names>" uses the touched blocks the repo realizes.** The join does not say which
    blocks matched by keyword and which came in by seam closure; adding that would edit `level_1.py`
    (N1). Do not.
13. **A failed brief writes nothing** (A3): no empty `brief_repos: []` — that would read as "the brief
    named zero repos" instead of "no brief".

## Boundaries and deferrals (recorded, not decided here)

- Showing `owner/name` instead of the connection id on the card's checkboxes is not in the contract.
- The production audit of brief-vs-dispatch disagreement (contract U3) is a backlog row
  (`agent-cli proddb`), not a step.
- Level 2, hand-offs already cut for approved dossiers, and the keyword join's matching are out of scope
  (contract § Out of scope).

---

## Contract coverage

| Contract row | Acceptance # | Task file | Evaluation criterion # |
|---|---|---|---|
| C3, C4 | A1 | `tasks/01` | 1 |
| C4 | A2 | `tasks/01` | 2 |
| C3 | A3 | `tasks/01` | 3 |
| C3 | A4 | `tasks/01` | 4 |
| C1, C6 | A5 | `tasks/02` | 1 |
| C1, C6 | A6 | `tasks/02` | 2 |
| C5, C6 | A7 | `tasks/02` | 3 |
| C1, C6 | A8 | `tasks/02` | 4 |
| C6, C9 | A9 | `tasks/02` | 5 |
| Scenario | A10 | `tasks/02` | 7 |
| No-break | N1 | `tasks/01` | 5 |
| No-break | N2 | `tasks/01` | 6 |
| No-break | N3 | `tasks/01` | 7 |
| No-break | N4 | `tasks/02` | 6 |

14 rows, matching the contract's 14 acceptance rows (A1–A10, N1–N4).

**Route notes (wording, not meaning):** contract N2 says "`POST …/level-1` with `ratified_repos`
omitted"; `ratified_repos` is accepted by `POST /api/approvals/{id}/approve` on the level-1 gate
(`POST /api/dossiers/{id}/level-1` opens a gate and takes no repos), so N2 is checked there. Contract A9
says "`GET /api/dossiers/{id}` packets list"; that response carries no packet list, so A9 counts through
`GET /api/packets?subject_type=dossier&subject_id=<id>&type=repo_handoff`. Both reported to the decider.

## Constitutional Alignment

- No new service, datastore, table, column, route or packet key (N9), and no migration.
- The product-shape change (the brief pre-ticks the repo set) is carried by ADR 0241 (K1).
- Only a human decision ratifies (ADR 0035, ADR 0094 §2): the ticks are a seed the PM edits.
- The level-1 join stays LLM-free (ADR 0006, ADR 0094 §1).
- Both DB backends (store parity).
- No new test (K7).
