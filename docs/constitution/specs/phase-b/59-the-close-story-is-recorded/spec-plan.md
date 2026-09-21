# Spec Plan: The close story is recorded — the digest carries a decision record, a hand-close ships the full digest, and the close dialog acknowledges missing evidence

**Status:** `built` · 2026-09-21 · unit U11 · tasks 01–02 done in one grouped session; all criteria verified by scratch scripts + Chromium walkthrough + `tsc -b`/`npm run build` exit 0; pytest 689 passed, 12 skipped before and after (no tests added) · streams `agent-context` → `frontend-ux` · no migration
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U11 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context` → `frontend-ux`
**Depends on:** nothing — independently startable.
**Governing ADR:** [0188](../../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md)
(read in full before any task). Also binding: [0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
(the two-stage digest, unchanged), [0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(acknowledge, never block), [0186](../../../../decisions/0186-the-inbox-decides-in-place-again-and-an-admin-can-close-a-request-by-hand.md)
(the hand-close route), [0179](../../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md)
§4 (the live ledger stays the live view).

---

## Why this spec exists

A request closed without shipping is the case with the most to learn from, and its digest is the
blind one. The four digest sections draw only from the bound session's runs' `ContextBus`
(`agent_core/agents/session_digest.py:85–119`) — a session with no runs renders `_none recorded_`
four times, and the mandatory close reason, the sign-off trail, the send-backs and
approve-with-conditions notes feed none of it. The hand-close route
(`agent_monitoring/api/_app.py::api_close_dossier`) writes Stage 1 only — it never enqueues the
Stage-2 job and never materializes/indexes, so a killed request's digest stays the raw template and
never reaches the docs bridge. And the close dialog surfaces nothing about required packets that
are absent or unsigned — the declare-absent flow lives only inside the Evidence card.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| 1 | ~~The decision-record section: what is in it, headings, exact inputs, read from where~~ | closed — ADR 0188 §1 |
| 2 | ~~Manual-close Stage-2/materialization parity; `AGENT_REPO_ROOT`-unset behaviour~~ | closed — ADR 0188 §2 (user, 2026-09-21: full parity) |
| 3 | ~~Close-time evidence: inline declare-absent vs summary + acknowledgment vs silent~~ | closed — ADR 0188 §3 (user, 2026-09-21: summary + acknowledgment) |
| 4 | ~~Render while open (read-only "decided so far") or close-artifact only~~ | closed — ADR 0188 §4 (close artifact only) |

**No open rows.**

## Verified Decisions

Recorded in full in ADR 0188; restated here as the build contract.

| # | Decision |
|---|---|
| **VD1** | The digest gains a fifth body heading `## The decision record` after `Still open`, deterministic in Stage 1, never LLM-redrafted, preserved byte-identical through the Stage-2 splice. Contents, in order: (1) the close and its reason (terminal event `shipped`/`killed by hand`, who, when, why); (2) every resolved gate decision — gate, verb (`approvals.decision`), resolver, date, standing-in derived from `resolved_by ≠ assigned_to`, agent-decided from `patch_data.auto`, reason when `reject`/`kill`, conditions when `approve_with_conditions`; (3) the send-backs from `claims_json` meta `section_sent_back`. Empty subsections say `_none recorded_`. (ADR 0188 §1) |
| **VD2** | `session_digest.py` stays storage-free: the caller assembles the decision-record inputs and passes them into `render_digest` (the `context_jsons` pattern). The same inputs join `assemble_session_input_document`'s input document; the Stage-2 prompts and `prompt_version` are untouched. (ADR 0188 §1) |
| **VD3** | `api_close_dossier` delegates its session/digest half to `_close_bound_session_for_dossier` — Stage-1 write, materialize + index, Stage-2 enqueue, exactly the approved path. `AGENT_REPO_ROOT` unset is a fail-open skip with a logged warning line. (ADR 0188 §2, user's call) |
| **VD4** | The close dialog lists the owed required packets (the Evidence card's owed list, same data) and requires an explicit *"I know these documents are missing"* tick before Close enables when the list is non-empty, with a link to Evidence for a proper declare-absent. Never blocks. The acknowledgment + owed list ride the close payload, land in the terminal experience entry's payload, and flow into the digest's decision record. (ADR 0188 §3, user's call) |
| **VD5** | The decision record renders only on the closed dossier ("What was learned"); the live view stays the section cards + the merge-gate ledger (ADR 0179 §4). No open-request render — that boundary is U12's. (ADR 0188 §4) |

## Out of scope — stop and say so if a diff reaches these

- Any migration, new column, new table, new route family, new job action, new packet type.
- The Stage-2 prompts (`agent_core/prompts/session_digest/*`) and any `prompt_version` marker.
- Gate sequencing, the closing gate's preconditions, the merge-gate ledger (ADR 0179/0185 — untouched).
- The closing-gate path's own side effects (`_approve_dossier_gate` → benchmark, drift checks).
- Any live/open-request "decided so far" render, or the living learned-context object (U12).
- Recommendations (ADR 0062 — advice never enters the decision record).

## Review Notes — the regressions a naive reading passes

1. **`render_digest` is called by two paths with different data.** The standalone
   `POST /api/sessions/{id}/close` route and the digest PATCH path also render/keep digests; a new
   required parameter breaks them. The decision-record inputs are an **optional** parameter — a
   caller that passes none renders a record whose subsections each say `_none recorded_`, nothing
   worse.
2. **The kill path's close reason must not be read from only one place.** The route writes it into
   *each killed gate's* `approvals.reason` **and** the experience entry. Read the terminal event and
   reason from the experience entry first (it exists for both close kinds); fall back to the
   closing go/no-go approval's `reason` when the entry carries none (the approved path records none
   today). Do not read the killed gates' reasons as *the* close reason — they are per-gate rows.
3. **`splice_llm_body` must keep the record when the LLM draft is empty of headings** — the
   no-recognisable-frontmatter branch (`session_digest.py:231`) currently returns the draft bare;
   the decision record must still be appended, not spliced away.
4. **The owed list at close is a point-in-time read.** The dialog fetches required-packets/yellow
   data when it opens and sends the list it showed — the server records what the admin actually
   saw, never a fresh recompute at submit time.
5. **The acknowledgment tick is required only when the shown list is non-empty** — a request with
   nothing owed closes exactly as today, no extra click.
6. **A gate resolved by `hold` is not in the record as a decision** — it stays `pending`
   (ADR 0179 §2); a hand-close resolves it `rejected`/`kill`, and that resolution is what renders.
7. **Both DB backends** — only `monitoring_db` store functions are read; no new ones. The
   experience-entry payload write for the acknowledgment uses the existing
   `write_experience_entry`/`_record_experience_entry` best-effort wrapper (never blocks a close).
8. **pytest is not the SPA's signal** — tasks/02's SPA criteria verify with `tsc -b`, `npm run
   build` and a browser walkthrough, per the standing owner instruction (spec phase-b/58's
   precedent); the suite run is owed once, at the end of the session, as tasks/02's final criterion.

## Start here

**One grouped session: tasks/01 → tasks/02** (the spec names the group; no migration, so the
one-migration limit holds). Each task's Evaluation Criteria are verified in full before the next
starts. **Tests:** K7 — add none unless the user asks; verify with a scratch fake-LLM script /
scratch DB in the session scratchpad.

| Step | Task file | Stream | Touches |
|---|---|---|---|
| 1 | [tasks/01 — the decision record in the digest, and manual-close parity](tasks/01-the-decision-record-and-manual-close-parity.md) | `agent-context` | `agent_core/agents/session_digest.py`, `agent_monitoring/api/_helpers.py`, `agent_monitoring/api/_app.py` |
| 2 | [tasks/02 — the close dialog acknowledges missing evidence, and close](tasks/02-close-dialog-acknowledges-missing-evidence.md) | `frontend-ux` | `agent_monitoring/api/_app.py` (`CloseDossierRequest`), `agent_monitoring/frontend/src/pages/Dossier.tsx`, `docs/status/`, spec Status |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. Last recorded: **691 passed** (spec rollup, 2026-09-21); if yours differs, say so before
starting. **Environment note:** `~/.local/bin/uv` may be a broken symlink — use
`/home/mikhil-shetty/snap/code/current/.local/share/pipx/venvs/uv/bin/uv` or fix it first.
