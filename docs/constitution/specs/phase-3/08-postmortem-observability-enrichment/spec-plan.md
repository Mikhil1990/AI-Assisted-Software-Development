# Spec Plan: Postmortem observability enrichment

**Unit:** A8 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) (wire `query_observability`

**Status:** `built` · 2026-09-13 · pytest 660 passed, 12 skipped · unit A8 · stream `agent-context`.

---

## Start here

The `IncidentLearningAgent` now enriches each postmortem that specifies an observability provider by making a single bounded `query_observability` call. This adds the first production caller for the observability connector family without waiting on the inbound alert route (A2) or adding any live alert route. A minimal `TenantEnvironment` is built in‑process from the postmortem fields, and the enrichment result is stored in a new `IncidentRecord.enrichment` field. Failures are recorded as blind‑spot notes rather than raising exceptions. This closes the G3.1 gap of a built but unused observability connector.

---

## Review Notes

Regressions that pass a naive reading of the Success Criteria — read these before reviewing.

1. **A postmortem naming a provider but missing `observability_ref` must degrade, not crash.**
   `query_observability` and every adapter raise `ValueError` for a missing/empty `alert_ref` — the
   task must catch that alongside `ImportError`, or a merely-incomplete frontmatter field takes
   down the whole `IncidentLearningAgent.execute()` call for every postmortem in the directory, not
   just the one with the typo.
2. **`observability_binding` must not be treated as required for every provider.** Only
   `query_azure_monitor` hard-requires a binding; a reviewer who adds a check demanding it for
   `aws`/`gcp` too has invented a constraint neither adapter has.
3. **`enrichment` populated with a stale/wrong signal is worse than `enrichment: None`.** If the
   task mis-maps `alert_ref`/`provider` (e.g. swaps which field feeds which parameter), the test
   suite can still pass green with a `None` dict on both branches if the fixture test only checks
   "not None" rather than checking specific field values from the fixture. Evaluation Criteria say
   "keys `to_postmortem_dict()` defines" — verify actual values against the fixture, not just
   dict-shape.
4. **Do not thread `org_id` in "just for this test."** A reviewer under time pressure may be tempted
   to add a quick `--org-id` flag to unblock a hosted-path test. That is exactly the alternative
   [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md)
   §Alternatives rejected for this spec — if it seems necessary, stop and treat it as a new decision,
   not a shortcut.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD2 | Frontmatter carries three flat optional fields — `observability_provider`, `observability_ref`, `observability_binding` — matching `files`/`commit`'s existing flat shape; `observability_binding` is read only for `provider: azure` | Session 2026-09-13, confirmed with the user over a nested-block alternative |
| VD5 | The enriched result lands on a new `IncidentRecord.enrichment: Optional[dict]` field, populated from `ObservabilitySignal.to_postmortem_dict()`, kept structurally apart from the human-authored `summary` | Session 2026-09-13, confirmed with the user over folding it into `summary` |

## Success Criteria

- A postmortem with no `observability_provider` field behaves byte-for-byte as it does today —
  verified by running the existing `test_incident_learning.py` suite unchanged and green.
- A postmortem with `observability_provider: azure`, a valid `observability_ref`, and a valid
  `observability_binding`, run against a recorded Azure Monitor fixture (no live call, no network),
  produces an `IncidentRecord` whose `.enrichment` is a non-`None` dict with the keys
  `to_postmortem_dict()` defines.
- A postmortem naming a provider with no reachable adapter/credential (simulate: no
  `azure-monitor-query` installed, or a missing `observability_binding`) produces an `IncidentRecord`
  with `.enrichment is None` and one new entry in `context.metadata["incident_blind_spots"]` — and
  `execute()` does not raise.
- `query_observability` gains no signature change; `git diff` against
  `agent_core/integrations/observability/` shows zero lines touched.
- No `org_id`, `tenant_id`, or new CLI flag is added anywhere — `git diff --stat` names only
  `agent_core/agents/incident_learning.py`, `agent_core/context/context_bus.py`, and test/fixture
  files.
- `uv run pytest` passes at or above the recorded baseline after each task.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
