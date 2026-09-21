# tasks/01 — `section_artifacts` and `session_id` on the dossier read

**Spec:** [phase-b/58 — the dossier page shows the work object](../spec-plan.md) · **Session:** A
(first of two, one grouped session) · **Stream:** `frontend-ux`
**Decides nothing** — ADR 0187 and the spec's Verified Decisions closed every question below; this
file executes them.

## ⚠️ Before you start

1. Read [ADR 0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
   in full, then the spec's §*Verified Decisions* VD1–VD5 and §*Review Notes* 1–4, 8, 9.
   A struck-through row in §*Decisions Required* is closed — never take the cheaper branch.
2. **No migration.** This task writes no store function, no schema, no `db.py`/`db_sqlite.py`/
   `db_postgres.py` change. If you find it needs one, you have found a gap in ADR 0187's premise —
   stop and raise it rather than editing through (K1's reasoning).
3. **Read-only route work.** `GET /api/dossiers/{dossier_id}` composes existing reads. No new
   route family (K3 avoided by extending the existing response), no LLM call in the handler.
4. **No test suite is run in this session** (owner's instruction 2026-09-21, spec VD10 —
   pytest is owed by the user, not by this task). Reference baseline at spec close: 691 passed.
5. Run `npx tsc -b` in `agent_monitoring/frontend/` after touching `types.ts` — the SPA half
   (tasks/02) starts only when this task's criteria are all verified.

## Steps

1. **Lift the prose diff into a shared helper.** Extract the delta route's `difflib.unified_diff`
   block (`agent_monitoring/api/_app.py:4111–4118`, including the split-without-line-ends
   behaviour and the `fromfile`/`tofile` version labels) into one helper in
   `agent_monitoring/api/_helpers.py` (e.g. `prose_diff(snap_text, snap_version, current_text,
   current_version) -> str`). Re-point the delta route at it. No behaviour change — the delta
   route's output is byte-identical for the same inputs.
2. **Compose the map.** In `api_get_dossier`, build `section_artifacts` for the five fixed keys:
   - `"01"`: `{"source": "request"}` — the request text and value estimate are already separate
     response fields; the entry only tells the SPA where the artifact lives (VD1).
   - `"03"`: `{"source": "packet"}` — the packet already rides the SPA's `fetchPackets` call; no
     text here.
   - `"12"`, `"11"`: `db.get_baseline_section(conn, org_id, dossier["product_id"], key)` →
     `{"source": "baseline_section", "text": row["text"], "version": row["version"],
     "last_signed": {...} | null, "prose_diff": str | null}`. The last-signed anchor is the
     newest resolved `section_ratification` for that section id with a non-null
     `section_text_snapshot` (`db.list_resolved_section_ratifications` — the delta route's own
     fallback order). `prose_diff` is present only when a snapshot exists **and** its version
     differs from the current one (step 1's helper). No snapshot → `last_signed: null`, no
     `prose_diff` (ADR 0187 §2's first-ratification branch).
   - `"10"`: `{"source": "build_evidence"}` — the evidence itself stays in the `test_coverage`
     gate's `patch_data`, already in `approvals`; do not recompute the PR lookup (Review Note 4).
   - A missing baseline row omits `text`/`version` rather than failing the route (VD4).
3. **Expose the bound session id.** Add `"session_id"` to the response, read from the same
   `db.get_session_by_dossier_id` call the route already makes for `digest_markdown` — extend the
   existing call, do not query twice. `null` when no session is bound (Review Note 8).
4. **Type the response.** Add the matching optional fields to `Dossier` in
   `agent_monitoring/frontend/src/types.ts` (`section_artifacts?`, `session_id?`), with the
   same "absent on older API responses" comment convention the surrounding fields use.
5. Run the frontend typecheck (criteria below). Backend only — no `Dossier.tsx` changes
   in this task.

## Evaluation Criteria

All verified with real signals before tasks/02 starts (**no test suite is run** — owner's
instruction 2026-09-21, spec VD10; the suite run is owed by the user, never claimed verified):

- `git diff --stat -- agent_monitoring/db.py agent_monitoring/db_sqlite.py
  agent_monitoring/db_postgres.py` is **empty** — no store change anywhere (named in the log with
  its output).
- `git grep -n "add_parser" agent_monitoring/api/_app.py` shows no new argparse wiring and no new
  route: the only touched route is `api_get_dossier` (and the delta route re-pointed at the
  helper). No new `/api/*` path exists.
- The throwaway TestClient round-trip (a verification script, deleted after — K7): seed
  an org + product + dossier with a `baseline_sections` row for `"12"` (version 2, known text) and
  one resolved `section_ratification` carrying `section_text_snapshot` of version 1 text;
  `GET /api/dossiers/{id}` returns `section_artifacts["12"]` with `text` == the stored row,
  `version == 2`, a non-null `prose_diff` containing a `-`/`+` pair from the seeded texts, and
  `last_signed.version == 1`. Deleting the snapshot's text (set `section_text_snapshot` NULL)
  makes the same response return `last_signed: null` and no `prose_diff`, with the route still
  200 — fail-open, never a 5xx (VD4).
- The same round-trip with no bound session returns `"session_id": null`; with a bound session,
  the id that `get_session_by_dossier_id` resolves.
- The delta route's behaviour is unchanged: the round-trip script's `GET
  /api/approvals/{id}/delta` response for the seeded approval matches its pre-refactor shape
  (`signed_version`, `current_version`, `prose_diff`, `current_artifacts`).
- `npx tsc -b` in `agent_monitoring/frontend/` exits 0.
