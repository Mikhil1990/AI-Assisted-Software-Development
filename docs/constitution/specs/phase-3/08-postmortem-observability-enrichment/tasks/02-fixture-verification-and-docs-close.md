# A8 · tasks/02 — Fixture end-to-end verification and the docs close

## ⚠️ Before you start

- `tasks/01` must be done and its Evaluation Criteria verified first — this task adds no new
  production code path, only a fixture-backed test proving `tasks/01`'s path end to end without a
  monkeypatch, plus the doc/map reconciliation every code-lane session owes (CLAUDE.md §9).
- Read `tests/agent_core/test_observability_readonly.py` in full before touching it. It
  parametrizes over `_ADAPTER_MODULES` — the adapter files themselves — not over callers.
  `agent_core/agents/incident_learning.py` is not an adapter and does not belong in that list;
  confirm this by reading the file rather than assuming it needs extending.
- Read `tests/fixtures/observability/azure/sample_query_result.json` (from phase-3/06) — reuse it
  if its shape fits a postmortem-enrichment scenario; only add a new fixture file if the existing
  one doesn't represent a plausible "checkout error spike" scenario.
- Record the `uv run pytest` baseline before the first edit (should match `tasks/01`'s closing
  count if no time has passed).
- K7: the fixture test named below is this task's one acceptance criterion. No other tests
  without asking.

## Steps

1. Add a fixture postmortem markdown file (e.g. under a test-only `tests/fixtures/incidents/` or
   inline in the test via `tmp_path`, matching however `test_incident_learning.py` already builds
   its fixtures — read that file first and follow its existing convention rather than inventing a
   new one) carrying `observability_provider: azure`, a realistic `observability_ref`, and an
   `observability_binding`.
2. Write one test that runs `IncidentLearningAgent().execute(context)` against that fixture with
   `azure_monitor.query_azure_monitor`'s underlying SDK call mocked to return the recorded raw
   response from `tests/fixtures/observability/azure/sample_query_result.json` (reuse phase-3/06's
   fixture and its `_map_response` — do not hand-roll a second raw-response shape), and asserts the
   resulting `IncidentRecord.enrichment` matches `ObservabilitySignal.to_postmortem_dict()`'s actual
   values from that fixture (title, severity, summary — not just presence).
3. Confirm `test_observability_readonly.py` still passes unmodified and does not need
   `incident_learning.py` added to its adapter list (per the Before-you-start note) — state this
   explicitly in the task's completion note rather than leaving it implicit.
4. Reconcile docs: update `docs/constitution/product/map/01-feature-map.md` (or wherever
   `IncidentLearningAgent`'s row lives) to note it now calls into
   `agent_core.integrations.observability`; update `docs/constitution/product/map/02-module-graph.md`
   if it tracks this edge explicitly. Follow whatever the `docs_sync` PostToolUse hook names for the
   files this task actually touches — that list is the reconcile set, not a suggestion.
5. Flip this spec-plan's **Status** line to `built · <date> · pytest <count>`.
6. Update `docs/roadmap/unit-catalog.md`: move A8 out of the open-units table into a closed detail
   note (mirroring how A10's closure was recorded), naming ADR 0124 and this spec.
7. Append one dated entry to `docs/status/phase-3-implementation-log.md` — this is a spec-lane
   unit (spec `phase-3/08`), and CLAUDE.md §9/§10 route a spec-lane diary entry to
   `docs/status/<phase>-implementation-log.md`, exactly where A6 (`phase-3/06`) and A7
   (`phase-3/07`) already logged, **not** the `agent-context` stream ledger — Mode A's session
   originally misfiled its own entry there and had to relocate it; don't repeat that. Cover both
   this task and `tasks/01` if not already recorded, naming files touched, the test count
   before/after, and anything left unverified (live AWS/GCP fixtures, per VD6).
8. Run `uv run python scripts/spec_status_rollup.py --write`.

## Evaluation Criteria

- [ ] The new fixture-backed test passes, asserting specific field values from the fixture
      response (not merely `is not None`) — matching Review Note 3.
- [ ] `uv run pytest -k test_observability_readonly` passes unmodified, and the task's own notes
      state explicitly whether `incident_learning.py` was added to `_ADAPTER_MODULES` (expected:
      no, and say why).
- [ ] `uv run pytest` passes at or above the `tasks/01` closing count.
- [ ] `git grep -n "Status:" docs/constitution/specs/phase-3/08-postmortem-observability-enrichment/spec-plan.md`
      shows `built` with today's date and the closing pytest count.
- [ ] `uv run python scripts/spec_status_rollup.py --check` exits 0 after the `--write` run (no
      further drift between the spec-plan's Status line and the generated tables).
- [ ] `docs/roadmap/unit-catalog.md` no longer lists A8 among the open units.
- [ ] Exactly one new dated entry appended to `docs/status/phase-3-implementation-log.md` for this
      spec (verify by reading the diff — not two entries, no entry left in `docs/status/agent-context.md`,
      and no `direction-wedge.md` line, since nothing here is a change of direction).

## Out of scope for this task

- Any change to `agent_core/agents/incident_learning.py`'s enrichment logic itself — that is
  `tasks/01`, already done and verified before this task starts.
- Live AWS/GCP fixture verification (VD6 — named as a follow-on, not required here).
