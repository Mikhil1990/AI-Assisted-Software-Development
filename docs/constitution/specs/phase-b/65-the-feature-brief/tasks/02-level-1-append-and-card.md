# Task 02: Level-1's deterministic append, and the level-1 card (brief, dispatch, staleness)

**Spec:** [The Feature Brief](../spec-plan.md) — Implementation Plan step 2 · Session A, task 2 of 2
**Depends on:** `tasks/01` — its criteria are verified in full before this task starts (the
grouping rule). Uses `get_dossier_feature_brief` / `append_dossier_feature_brief` and the
intake-drafted brief.

## ⚠️ Before you start — address these first

**1. Two closed decisions govern every line here — do not re-open either:**

- **Level-1 stays LLM-free** ([ADR 0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §1/§2). The append is a deterministic record of the human resolution, written from the
  resolution's own strings — no model call anywhere in `_approve_level_1_decision` or the render.
- **One card for every viewer** ([ADR 0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  §4). No `persona ===` branch anywhere in the new JSX. What is expanded by default is the same
  for everyone.

**2. The dispatch is already stored — render it, never recompute it.** `patch_data.dispatch`
carries the full join output (`blocks`, `seams` with `consumers`/`consumers_state`, `realizations`,
`sections`, `repos`). Re-running `compute_level_1_dispatch` in a render path is a hosted-side
execution (ADR 0015) and a second authority (spec Review Note 5). Join the stored keys to
nothing — the dispatch rows are already display-shaped.

**3. The staleness line is text, derived at render time from rows the SPA already fetches** —
`sources[].version_read` vs the current baseline rows, plus `last_signed` where a signature
exists. No timer, no age band, no blocking edge, no fetch the page doesn't already make
([ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).

**4. `pytest` before starting: 691 passed + whatever `tasks/01` recorded** — inherit the real
number from `tasks/01`'s log entry, not from this spec.

---

## Steps

1. **The level-1 deterministic append** — in `_approve_level_1_decision`
   (`agent_monitoring/api/_helpers.py`), after the existing writes, append one entry via
   `append_dossier_feature_brief`: `{"gate": "level_1_decision", "text": <a deterministic
   sentence from the resolution's own data — the ratified persona set, the kind correction if
   `_record_work_kind_correction` fired, the ratified repos, the signer's name>, "appended_at":
   <now>}`. Best-effort (logged, swallowed — ADR 0195 §3); it must never fail or delay the
   approval it follows, and the resolve path must not read the brief before or after (spec
   Review Note 8).
2. **The level-1 card** (`agent_monitoring/frontend/src/pages/Approvals.tsx`, the `isLevel1 &&
   level1.dispatch` block) — keep the `request_text` / kind / raised-by lead and the suggested
   sign-offs section, then add, in order:
   - **The brief** (fetched via the dossier the approval already names — the same fetch the
     dossier page uses; skip-on-absent with an honest empty state that names the actor: the
     brief appears when the `open-dossier` run finishes, or `brief_error`'s text when it
     failed): the `meaning` prose, then `decisions_needed` as a question list with options
     rendered as text (never as controls — answering happens through the gates that exist).
   - **The dispatch**: touched blocks (name + purpose), seams (contract + identifier + consumer
     state, `consumers_message` carried through verbatim — "unknown consumers — human check"
     is never flattened), affected repos, and the over-inclusive note.
   - **The staleness line**: for each `sources[]` entry, drawn-from version vs current version
     and last-signed attribution, rendered as one text line.
   - A one-line header: "Feature brief v\<n\> — drafted by the product understanding pass,
     \<when\>".
3. **Copy** (`agent_monitoring/frontend/src/copy.ts` or the page's local constants, matching
   where the page's other headings live): the three new headings and the empty-state strings.
   Words carry the actor, never colour alone (ADR 0145); no HTML in rendered text (ADR 0113 §3).
4. **Verify:**
   - Scratch script (deleted after): resolve a seeded level-1 approval on a dossier with a
     stored brief → `get_dossier_feature_brief` shows `version` bumped and the appended entry
     naming the ratified personas; the resolve returns `approved` unchanged.
   - `npx tsc -b` exit 0; `npm run build` exit 0.
   - Real-browser walkthrough (the standing rule): a pending level-1 gate shows brief, dispatch
     and staleness; a dossier with `NULL` brief shows the honest empty state and the card is
     otherwise byte-identical to today's; the same card renders identically for an admin and a
     member.

## Evaluation Criteria

- [ ] `grep -n "compute_level_1_dispatch" agent_monitoring/frontend/src -r` → **no matches**
      (the render never recomputes the join).
- [ ] `grep -n "llm\|LLM\|client.call" agent_monitoring/api/_helpers.py | grep -i level_1` →
      no new matches; the append in step 1 is string assembly only.
- [ ] The scratch script shows the version bump and the appended entry; the resolve path's
      return value and the gate's `patch_data` are unchanged apart from the brief column.
- [ ] `npx tsc -b` → exit 0; `npm run build` → exit 0.
- [ ] The walkthrough shows: brief + dispatch + staleness on the level-1 card; the NULL-brief
      empty state naming the producer; identical rendering for admin and member (no persona
      branch — `grep -n "persona ===" Approvals.tsx` shows no new matches).
- [ ] `uv run pytest` → the inherited count, exit 0.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md`: task, Steps done, criteria
met/not-verified, pytest before/after, files touched, where `tasks/03` (session B) starts. **End
of session A — stop after this task's loop is closed; session B is a separate sitting.**
