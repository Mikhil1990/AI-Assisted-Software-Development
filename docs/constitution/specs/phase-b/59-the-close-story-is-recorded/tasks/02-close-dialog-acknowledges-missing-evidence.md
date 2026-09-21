# tasks/02 — the close dialog acknowledges missing evidence, and close

**Stream `frontend-ux` (the payload half is `agent_monitoring/api/_app.py`). No migration. Two
files plus the docs reconcile.** No new route, no new component file, no packet machinery.

## ⚠️ Before you start

- tasks/01's Evaluation Criteria are **all met and verified** — this task renders the record the
  close flow now writes and rides the parity path it wired.
- Read [ADR 0188](../../../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md)
  §3 in full, and the spec's §Review Notes 4, 5 and 8. **Closed, not choices:** summary +
  explicit acknowledgment + Evidence link (VD4) — not an inline declare-absent flow, not a silent
  summary; the tick never blocks a close that is otherwise legal (ADR 0039).
- Read `agent_monitoring/frontend/src/pages/Dossier.tsx`: the `CloseRequest` component (~`:1669`),
  the `Evidence` component's owed-list computation (~`:1266–1275`) — reuse its shape and its data
  sources, do not fork them (Review Note: one owed-list definition, two readers) — and the
  "What was learned" card (~`:1913`).
- Read `agent_monitoring/api/_app.py::api_close_dossier` and `_helpers.CloseDossierRequest` for
  the payload you are extending, and `fetchRequiredPackets` / the dossier yellow payload in
  `agent_monitoring/frontend/src/api.ts` for where the owed list comes from.
- **SPA verification tools for this task: `tsc -b`, `npm run build`, and a real browser
  walkthrough** (Review Note 8 — the standing owner instruction; pytest is the server's signal,
  owed once at the end of this session).

## Steps

1. **The payload.** `CloseDossierRequest` gains two optional fields: `acknowledged_missing_evidence:
   bool` and `owed_evidence: list[str]` (the human-readable owed lines the dialog showed). The
   route validates: when the close proceeds and `owed_evidence` is non-empty,
   `acknowledged_missing_evidence` must be true (`400` otherwise — this is the acknowledgment's
   record, not a block: the *dialog* requires the tick, the API only refuses to record a close
   that claims an acknowledgment it wasn't given). Both fields are written into the terminal
   experience entry's payload (Review Note 7 — inside the existing best-effort wrapper).
2. **The dialog.** In `CloseRequest`, when the dialog opens, fetch the owed list the Evidence card
   uses (`fetchRequiredPackets` + the dossier's yellow reasons, same shape). With a non-empty
   list, render between the warning line and the textarea: the owed lines ("Owed: …", Evidence
   card wording), a required checkbox labelled *"I know these documents are missing"*, and a link
   to the Evidence card (`#evidence` anchor) reading *"Declare an absence properly in Evidence"*.
   Close stays disabled until the reason is non-empty **and** (when owed is non-empty) the tick is
   set. An empty owed list renders nothing new — no extra click (Review Note 5).
3. **Send what was shown.** On submit, send `acknowledged_missing_evidence` and `owed_evidence` as
   the dialog displayed them — a point-in-time read from dialog-open, never a recompute at submit
   (Review Note 4).
4. **The record is visible.** After a close with an acknowledgment, the closed dossier's
   "What was learned" digest (rendered by tasks/01's section) shows the owed documents and the
   acknowledgment in the decision record — confirm in the browser, same session, not a reload of
   assumptions.
5. **Close the loop (§9).** Append the one dated entry to `docs/status/agent-context.md` (the
   stream ledger — not also frontend-ux; name this spec, the tasks, the criteria signals, the
   before/after pytest counts, and where the next session starts). Flip the spec's Status line to
   `built` with the real signals. Run `uv run python scripts/spec_status_rollup.py --write` then
   `--check` (exit 0). Reconcile the sections the `docs_sync` hook names for the touched files —
   at minimum `map/03`'s close row, `map/04`'s close-payload row, `map/05`'s dossier payload row
   (the digest body gains the section), and ADR 0188's consequence list is the checklist. Run
   `uv run pytest` once, at the end, and report the real counts.

## Evaluation Criteria

1. **The dialog asks only when something is owed.** Browser: a request with a missing required
   packet opens the close dialog → owed lines + required tick + Evidence link render, Close is
   disabled until reason + tick; a request with nothing owed shows no tick and closes with the
   reason alone.
2. **The acknowledgment is enforced at the right layer.** `POST /api/dossiers/{id}/close` with
   `owed_evidence` non-empty and `acknowledged_missing_evidence` absent/false → `400`; with it
   true → the close proceeds and the terminal experience entry's payload carries both fields
   (read the row back).
3. **It never blocks.** With owed evidence, ticking + a reason closes the request normally —
   same `200`, same dossier `status: "closed"`, pending gates resolved `kill` as today. Nothing
   about the acknowledgment changes the route's other effects.
4. **The record renders.** The closed dossier's "What was learned" shows the decision record with
   the close line, the killed gates and the owed/acknowledgment line — walkthrough screenshots or
   transcript lines as the signal.
5. **Typecheck + build.** `tsc -b` and `npm run build` in `agent_monitoring/frontend/` both exit 0.
6. **Suite.** `uv run pytest` run once at session end — report before/after counts; expected
   unchanged from the tasks/01 close-out (no tests added, K7).
7. **Docs closed.** The one stream-ledger entry exists (and no second diary entry anywhere);
   the Status line is flipped with real signals; rollup `--check` exits 0; the `docs_sync`
   sections are reconciled.
8. **Diff scope.** `git diff --stat` shows `_app.py` (payload only — no digest/close-logic change),
   `Dossier.tsx`, `api.ts` (only if the owed fetch needed a helper), the docs touched in Step 5 —
   nothing else.
