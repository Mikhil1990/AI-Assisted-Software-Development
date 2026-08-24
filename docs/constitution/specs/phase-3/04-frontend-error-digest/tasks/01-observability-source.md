> **STALE — 2026-08-24.** Spec Decision 1 (in scope now?) resolved to **hold**; decisions 2–6 below
> were never actually closed, despite this file being phrased as if they were pending confirmation.
> Do not implement from this file. When the spec reopens, re-run Mode A through decisions 2–6 and
> rewrite this file against the resolved text — see the spec's Review Notes.

# Task 01: Observability Source and Trend Detection

**Spec:** [Prod UX Error Digest](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** **Decisions 1 (is this in scope at all), 2 (which source), and 4 (what counts
as a trend)**

---

## Steps

1. Confirm Decision 1 before writing code. The spec is explicit that this *"requires a real
   production app with real traffic to be worth anything — the wedge has none."*
2. Add the observability client under `agent_core/integrations/`, exposing a window query:
   `get_errors(since, until) -> List[ErrorEvent]`. Coordinate the provider choice with
   [phase-3/03](../../03-incident-alert-ingestion/spec-plan.md) — they share the connector.
3. Credentials via `SecretResolver` only.
4. Group by error signature and rank by the trend definition from Decision 4 — **not raw
   count**, which is a Success Criterion.
5. Guard against sparse data: below a volume floor, report "insufficient data" rather than a
   trend. Noise dressed as signal is the stated risk.

---

## Evaluation Criteria

- [ ] Ranking is by trend, not raw count
- [ ] Sparse windows report insufficient data instead of spurious trends
- [ ] The connector is shared with the incident-ingestion spec, not duplicated
- [ ] No credential handling outside `SecretResolver`
