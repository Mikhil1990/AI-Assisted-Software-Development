# Contract — request 09

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md only.
One page. The writer expands it into ADRs, specs and task files and never re-decides it; a gap or
conflict goes back to the decider.

**Date:** 2026-10-01 · **Statements covered:** #1–#2 (outcomes filled; read-back awaits the owner)

## Scenario (decider proposed — awaiting the owner's tick)

- **Scenario:** "I submit a request on a product with two repos, A and B, whose blocks both match the request text, and the brief names only A. I open the level-1 card and see A ticked and B unticked with the reason it was proposed. I approve, and only A gets a hand-off."
- **Shown on:** app.vyomgrid.com after deploy → the level-1 card on the request page / Approvals.
- **Walk:** (1) brief names A only → A ticked, B unticked "not in the brief — proposed because the request text matched <block>"; approve → one hand-off (A); (2) brief names A and B → both ticked; (3) brief failed or absent → every proposed repo ticked, labelled "the brief named no repos"; (4) brief names a repo no block maps to → that repo shown as a note only, never added; (5) request text matched no block (full-roster fallback) and the brief names A → A ticked, the rest unticked, both labels shown; (6) PM ticks B back on → approve → two hand-offs; (7) approve immediately after submit → blocked until the brief lands, as today.

## Hand-over outcomes (evidence UNKNOWN ×4, CONFLICTING ×2)

| Item | Outcome |
|---|---|
| U1 are the brief's `repos` ids, names or free text | Closed by C4: the prompt is given the product's repo names and code matches exactly; anything else is dropped to a note |
| U2 did the personalAgent request's brief hold one repo | Moot — A1 reproduces the shape on a stub; the production case is not needed to decide |
| U3 how often brief and dispatch disagree in production | Queued → `docs/status/backlog.md` row at write time (`agent-cli proddb`); not needed to decide |
| U4 which path produced the extra hand-off (keyword or no-match fallback) | Moot — C1 handles both (Walk 1 and 5) |
| X1 ledger folds #12 into B1 vs request 06 C9 puts it out | This request owns #12 (statements #1–#2); the ledger line is corrected by a dated entry at write time, no ADR |
| X2 level 1 "LLM-free, never reads the brief" vs brief is the only home of the model's repo list | No conflict once ordered: the join stays brief-blind (C2); the `open-dossier` job, already the place that refreshes the pending gate, writes the brief's repos beside it (C3). Review Note 8 bars the resolve path, not the job |

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | The brief **informs which proposed repos are ticked**; the keyword join's repo list stays the **ceiling**. A repo is ticked iff it is in the join's list **and** the brief names it. If the brief gives no usable repo, every proposed repo is ticked as today | #1, #2; ev :73-74 (finding), `level_1.py:161-163`, ADR 0177 "trim or restore, never invent" | Brief replaces the join's list (loses over-inclusion, ADR 0094 §1); brief auto-removes repos with no human tick (a human sits at every level-1 gate) | ADR (amends 0177 §1) |
| C2 | `compute_level_1_dispatch` is unchanged: no brief argument, no LLM, no new read | ev `level_1.py:3-8,97-99`; the gate opens before the brief exists (`_app.py:4971`) | Make the gate wait for the brief; call a model inside level 1 (re-opens 0177 §2 option c) | VD |
| C3 | The `open-dossier` job, in the same step that stores the brief and proposed personas, writes `brief_repos` (the brief's repos matched to connection ids) into the **pending** level-1 gate's `patch_data`. It never touches a resolved gate | ev `dossier.py:140-149,168-174,448` | A new job; a read of the brief at render time in the SPA | VD |
| C4 | The intake prompt is given the product's connected repo names and must choose only from them. Code matches each name to a connection exactly (case-insensitive). A name that matches none is dropped from `brief_repos` and kept as a note | ev UNKNOWN U1; `product_understanding.py:68` | Fuzzy or substring matching (the failure mode of the current join); accept free text | VD |
| C5 | A repo the brief names that the join did not propose is **shown as a note** on the card and never added to the set | ev `_helpers.py:5520-5528` ("never invent") | Add it to the set | VD |
| C6 | The card lists every proposed repo with a checkbox, ticked per C1. An unticked repo carries "not in the brief — proposed because the request text matched <block names>", or the existing "matched nothing — every repo proposed" label (ADR 0177 §2). When the brief gave no usable repo the card says so. The card always sends the ticked set as `ratified_repos` | ev `_helpers.py:5523-5528`, ADR 0177 §2 | A new gate field or a second approval for repos | VD |
| C7 | The API default is unchanged: `ratified_repos` omitted ⇒ the join's full list | ev `_helpers.py:5523-5524` | Default to `brief_repos` server-side (a silent drop for any non-card caller) | VD |
| C8 | Approval with the brief still being computed stays blocked by the existing guard; no new race handling | ev `dossier.py:140-149` | A second guard | VD |
| C9 | A dropped repo's hand-off is still withdrawn and never cut (existing behaviour); a PM re-tick restores it | ev `_helpers.py:5439-5447,5583-5604` | — | VD |

## Steps and acceptance criteria

| Step | Moves the scenario how | # | Acceptance — what must be true | Proven by |
|---|---|---|---|---|
| S1 job writes `brief_repos` | Walk 1–4 | A1 | A pending gate whose brief names A only has `patch_data.brief_repos` = [A's connection id] while `dispatch.repos` still lists A and B | stub-model `open-dossier` on a scratch DB, then `sqlite3` read of the approval's `patch_data` |
| | | A2 | A brief repo name matching no connection is absent from `brief_repos` and present in a `brief_repos_unmatched` list | same run, brief naming "nonexistent-repo" |
| | | A3 | A failed brief leaves `brief_repos` unset and the gate otherwise unchanged | same run with the brief call forced to fail |
| | | A4 | A resolved gate's `patch_data` is not changed by a re-run of the job | approve, re-run, compare `patch_data` |
| S2 card | Walk 1–6 | A5 | Walk 1 renders A ticked, B unticked with the "not in the brief" reason | owner watches on Shown on |
| | | A6 | Walk 2 and 3 render every repo ticked; 3 says the brief named no repos | owner watches |
| | | A7 | Walk 4 shows the unmatched name as a note and not as a checkbox | owner watches |
| | | A8 | Walk 5 shows both labels | owner watches |
| | | A9 | Walk 6: ticking B back on and approving yields two `repo_handoff` packets; Walk 1 yields one | `GET /api/dossiers/{id}` packets list, count by type |
| No-break | — | N1 | `compute_level_1_dispatch` source and its output on a fixed roster are unchanged | `git diff agent_monitoring/level_1.py` empty |
| | | N2 | `POST …/level-1` with `ratified_repos` omitted still cuts one hand-off per join repo | `TestClient` call, count packets |
| | | N3 | Walk 7: approval before the brief lands is refused as today | same call before the job finishes |
| | | N4 | Whole suite | `uv run pytest` — passed count not below the count recorded before the first edit |
| Demo | the scenario | A10 | Owner walks Walk 1–7 | demo on Shown on |

## Out of scope

- Level 1 reading or calling a model (C2), and changing the keyword join's matching — ADR 0177 §2 closed it.
- Level 2's behaviour inside a repo, and hand-offs already cut for approved dossiers.
- The production audit of brief-vs-dispatch disagreement (U3) — a backlog row, not a step.
- Design context (request 06), the checkable list (request 08), question routing (request 07).
