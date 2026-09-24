# Task 01 — Each brief entry shows under the card it belongs to, and still in the full log

**Spec:** [phase-b/72](../spec-plan.md) · **ADR:** [0210](../../../../../decisions/0210-the-dossiers-text-moves-by-appending-work-event-lines-composed-under-each-card-at-read-time-build-start-rides-the-run-report-path.md)
§2–§3 · **Session:** A (stream `agent-context`) · **Depends on:** nothing · **Migration:** none ·
**SPA only**

## ⚠️ Before you start

1. **Read ADR 0210 §2 and §3.** These points are decided and not open for a build session:
   - routing is by the entry's own `gate` value, never by re-deriving intent from its text;
   - the full, unfiltered "what happened so far" log **stays** — this task adds per-card filtering
     alongside it, it does not replace it;
   - `gate_question` routes to §03 unconditionally (today's only source is pre-spec).
2. Read this spec's VD1–VD2.
3. Read `agent_monitoring/frontend/src/pages/Dossier.tsx`: `GATE_STEP`/`SECTION_STEP` (~lines
   476–483), `FeatureBriefLogView`'s import from `Approvals.tsx`, the two current call sites
   (~line 775 inside `SectionCard`, ~line 1874 at the closing gate), and `_compose_feature_brief_log`
   in `agent_monitoring/api/_helpers.py` (read-only — this task does not touch it).
4. **Baseline:** `cd agent_monitoring/frontend && npm run build` passes before your first edit.

## Steps

1. **Add `GATE_SECTION`,** a `Record<string, string>` sibling to `GATE_STEP`/`SECTION_STEP`, mapping
   every `gate`/approval-`type` value the composed log can carry today to a dossier section `key`:
   `feature_spec`, `level_2`, `level_1_decision`, `gate_question` → `"03"`; `test_coverage` → `"10"`;
   `feature_scope` → `"01"`; any other existing approval `type` not already accounted for → omit it
   from the map (routing failure is silent, not an error — an entry with no mapped section simply
   does not appear on any card, but still appears in the full log).
2. **Filter per card.** In `SectionCard`, replace the unconditional
   `<FeatureBriefLogView entries={dossier.feature_brief_log} />` (current ~line 775) with entries
   filtered to `GATE_SECTION[e.gate] === section.key`.
3. **Leave the closing-gate instance (~line 1874) unfiltered** — it is the full log, unchanged.
4. **No new fetch, no new prop threading beyond what `SectionCard` already receives** — filtering
   is a pure function over `dossier.feature_brief_log`, which the card already has.

## Evaluation Criteria

1. **It builds.** `npm run build` (and the typecheck) exit 0.
2. **Routing is total for today's entries.** `grep -n "GATE_SECTION" agent_monitoring/frontend/src/pages/Dossier.tsx`
   shows the map covers `feature_spec`, `level_2`, `level_1_decision`, `gate_question`,
   `test_coverage`.
3. **Both views still exist.** `grep -c "FeatureBriefLogView" agent_monitoring/frontend/src/pages/Dossier.tsx`
   is at least 2 (one per-card call site inside `SectionCard`, one unfiltered at the closing gate).
4. **In a browser** (Playwright against a local `serve`), with screenshots, on a dossier whose brief
   has at least one `feature_spec` entry and one `test_coverage` entry: the `feature_spec` entry's
   text appears under §03 and not under §10 or §11; the `test_coverage` entry's text appears under
   §10 and not under §03; the full log at the closing gate (or wherever it renders) still shows
   both.
5. **No server change, no migration.** `git diff --stat` for this task touches only
   `agent_monitoring/frontend/src/**`. `uv run pytest` count equals the baseline recorded at the
   top of this session.
