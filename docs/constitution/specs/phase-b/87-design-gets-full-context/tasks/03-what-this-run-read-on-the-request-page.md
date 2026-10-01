# Task 03 — "What this run read" on the request page

**Spec:** [phase-b/87](../spec-plan.md) · VD10 · contract rows A2–A11 · session B · no migration

## ⚠️ Before you start

- Session A's two task files are verified and logged.
- Read VD7 (labels and reasons), VD10 and Review Note 4.
- The panel renders **words only**. A state is never shown by colour alone (ADR 0162).
- **The phase picks the packet, not recency** (Review Note 4).
- Verify in a browser against the local stack, with session A's seeded request. The owner's live
  demo is `tasks/04`.
- No new test (K7). No commit (K8).

## Steps

1. In `agent_monitoring/frontend/src/types.ts`:
   - add a `ContextManifest` type (VD7's shape);
   - add `run_inputs_error?: {phase: string; reason: string; at: string} | null` to `Dossier`.
2. In `Dossier.tsx`, add `RunInputsPanel({ dossier, packets, phase })`:
   - **Which packet:** the newest `feature_spec` packet of any status whose
     `payload_json.context_manifest.phase === phase`.
   - **Rows:** VD10's seven rows in VD7's order, with the exact row texts.
   - A trimmed row adds `trimmed: kept <chars_kept> of <chars_total>`; a `none` row shows its `reason`.
   - **Footer:** `Read <date>, context <first 12 chars of context_version>`.
   - **Failure:** when `dossier.run_inputs_error?.phase === phase` and its `at` is newer than the
     packet's `created_at` (or there is no packet), render `This run did not start: <reason>` instead of
     the rows.
   - Render nothing when there is neither a manifest nor an error.
   - Heading: `What this run read`.
3. In the stage loop (`Dossier.tsx:3111-3150`), render the panel:
   - `<RunInputsPanel phase="analysis">` in the `analysis` stage;
   - `<RunInputsPanel phase="design">` in the `design` stage.
   - Extend `empty` so a stage with a panel to show is not "Nothing to show at this stage yet."
4. Run `npm run build` (or the repo's SPA build command) and serve the built SPA locally.

## Evaluation Criteria

All on the local stack, on the seeded request after a `--phase design` run (stub client). Screenshot
each one into the implementation log.

1. **(A2)** The Design step's panel shows `brief — v<n>, <chars> characters`, where `n` is the seeded
   brief's version.
2. **(A3)** It shows `intake answers — <n>, <chars> characters`, where `n` is the number of seeded
   answers.
3. **(A4)** It shows `learnings — <n> rows`, where `n` is the number of seeded learnings.
4. **(A5)** It shows `session digests — 1` on the seeded request. On a request with no session it
   shows `session digests — none: no sessions on this request`.
5. **(A6)** It shows `repo docs — <n> pages, <chars> characters`.
6. **(A7)** It shows `repo profile — <chars> characters`, with `chars` > 0 on the onboarded
   connection.
7. **(A8)** It shows `code facts — <n> files from the brief`, where `n` is the number of the brief's
   `touches` that exist in the repo.
8. **(A9)** On the over-cap request from `tasks/02` criterion 8, the repo-docs row shows
   `trimmed: kept 24000 of <Y>`.
9. **(A10)** On the request from `tasks/02` criterion 7, the Design step shows
   `This run did not start: Could not read this request's context …`. No spec is shown for it.
10. **(A11)** The Design step lists exactly seven rows, and none is blank: each has a count/size or a
    `none:` reason. The Analysis step of a request with a `level-2` packet shows its own seven rows,
    whose footer `context` differs from the Design step's.
11. The SPA build exits `0` with no TypeScript errors.
