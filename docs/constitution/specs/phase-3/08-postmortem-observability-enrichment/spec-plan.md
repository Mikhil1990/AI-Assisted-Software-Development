# Spec Plan: Postmortem observability enrichment

**Phase:** 3 — Production Diagnostics & Remediation (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** A8 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) (wire `query_observability`
into the incident path)
**Depends on:** [phase-3/01](../01-incident-learning-agent/spec-plan.md) (`IncidentLearningAgent`,
`_parse_postmortem`, `IncidentRecord`) · [phase-3/06](../06-observability-connector-family/spec-plan.md)
(unit A6, `query_observability` and its adapters — built, no callers until this spec)
**Does not depend on:** [phase-3/03](../03-incident-alert-ingestion/spec-plan.md) (unit A2, the
inbound alert route — `not-built`, deferred, and this spec's whole point is not to wait on it)
**Governing ADRs:** [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md)
(read in full before this spec — the trigger, the frontmatter schema, and why no tenant/org
plumbing is added) · [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(push-triggered, pull-enriched, never polled) · [ADR 0072](../../../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md)
(A6 ships no receiver) · [ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(credential resolution stays inside each adapter — untouched by this spec)
**Status:** `built` · 2026-09-13 · pytest 660 passed, 12 skipped · unit A8 · stream `agent-context`.

---

## Start here

- **What this delivers, in one sentence:** `IncidentLearningAgent` makes one bounded
  `query_observability` call per postmortem that names a live provider, giving A6's built
  connector family its first production caller — with no inbound receiver, no live-alert route,
  and no dependency on A2.
- **Read before writing anything:** [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md)
  in full — it is this spec's own Mode A record, not background reading; the **Review Notes**
  below; `agent_core/agents/incident_learning.py` in full (both `_parse_postmortem` and `execute`);
  `agent_core/integrations/observability/base.py::query_observability` and
  `azure_monitor.py::query_azure_monitor` (the one adapter this spec verifies against);
  `agent_core/cli/_common.py::_tenant_env_for_cloud` (the precedent this task's `TenantEnvironment`
  construction mirrors); `agent_core/context/context_bus.py::IncidentRecord`.
- **Test baseline:** record `uv run pytest` before the first edit. Expected **at least 656 passed**
  (2026-09-09, cbm 0.10.8 onboarding regression note) — if your local count differs, say so before
  starting rather than absorbing it.
- **Task split — two tasks, dependency order:** `tasks/01` — the frontmatter fields, the enrichment
  call inside `IncidentLearningAgent.execute`, the `TenantEnvironment` construction, the blind-spot
  failure path, and `IncidentRecord.enrichment`. `tasks/02` — a fixture postmortem +
  `test_observability_readonly.py` coverage confirming the new call site does not add a mutating
  method name, plus the `map/` and doc reconciliation this spec's own docs_sync hook will name.
  Each task is independently mergeable; A8 is fully delivered (Azure Monitor) after `tasks/01`, and
  `tasks/02` only hardens and documents it.
- **Out of scope (named so a task does not drift into it):** any inbound webhook route or handler
  (unit A2, phase-3/03 — `not-built`, customer-driven, untouched by this spec); any scheduled or
  periodic call of `query_observability` (ADR 0068 — no component may poll, and this spec adds
  none); `org_id`/tenant-registry plumbing into any of the eight `ContextBus`-constructing call
  sites (ADR 0124 §2 rejects this explicitly); CloudWatch/GCP/Supabase fixture verification (their
  adapters need no new binding field and are already reachable through the same
  `observability_provider`/`observability_ref` fields — verifying them live is a cheap follow-on,
  not required to close G3.1); graph-assisted correlation (unit A9 — a separate unit, separate
  spec).

---

## Problem

A6 (`agent_core/integrations/observability/`) is built, fixture-tested, and read-only by
construction, and has exactly zero production callers — the audit's #1 gap by value (G3.1).
The obvious fix, wiring a live alert receiver to it, does not exist to wire: ADR 0072 settled that
A6 ships no receiver and the only live alert route is unit A2, which stays deferred until a
customer needs it. This spec closes G3.1 anyway, via the trigger `IncidentLearningAgent` already
has — reading `<repo>/incidents/*.md` on every run — rather than the trigger A2 would add.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Postmortem frontmatter can name an observability provider + reference | ✅ Built | `tasks/01` — `observability_provider`, `observability_ref`, optional `observability_binding` |
| 2 | `IncidentLearningAgent` makes one bounded `query_observability` call per such postmortem | ✅ Built | `tasks/01` — inside `execute`, once per postmortem, never a sweep |
| 3 | `TenantEnvironment` is built in-process from the postmortem's own fields — no org/tenant plumbing | ✅ Built | `tasks/01` — mirrors `_tenant_env_for_cloud` |
| 4 | A failed/absent enrichment call degrades to a blind-spot note, never an exception | ✅ Built | `tasks/01` — same mechanism as an unresolvable `files`/`commit` |
| 5 | `IncidentRecord.enrichment: Optional[dict]` carries the result, kept apart from `summary` | ✅ Built | `tasks/01` |
| 6 | Read-only grep test coverage extended to the new call site | ✅ Built (no extension needed — confirmed `incident_learning.py` is a caller, not an adapter; `_ADAPTER_MODULES` stays unchanged) | `tasks/02` |
| 7 | A fixture postmortem + fixture Azure Monitor response prove the path end to end, no live call | ✅ Built | `tasks/02` — `test_azure_enrichment_end_to_end_against_recorded_fixture` |
| 8 | Live alert route of any kind | — | **Explicitly out of scope** — unit A2, phase-3/03 |
| 9 | Scheduled/periodic enrichment | — | **Explicitly forbidden** — [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) |

## Existing System Fit

| Concern | Existing module | What you reuse |
|---|---|---|
| The call to make | `agent_core/integrations/observability/base.py::query_observability(provider, alert_ref, resolver=None, tenant_env=None)` | Called exactly as its docstring already describes for "a future caller" — this spec is that caller |
| The one adapter with a hard binding requirement | `agent_core/integrations/observability/azure_monitor.py::query_azure_monitor` | Raises `ValueError` if `tenant_env.azure.log_analytics_workspace_id` is absent — the reason `observability_binding` exists |
| `TenantEnvironment` construction without tenant plumbing | `agent_core/cli/_common.py::_tenant_env_for_cloud` | Same shape: build a minimal `TenantEnvironment(tenant_id="local", ...)` inline from data already in hand, no registry lookup |
| Existing degrade-on-failure pattern | `agent_core/agents/incident_learning.py:93-98` (`blind_spots` list) | Reuse verbatim — a failed enrichment becomes one more blind-spot line, exactly like an unresolvable `files`/`commit` |
| Postmortem → normalized dict shape | `agent_core/integrations/observability/base.py::ObservabilitySignal.to_postmortem_dict()` | Already produces `title`/`date`/`severity`/`summary`/`body`/`files` — the dict this task stores under `IncidentRecord.enrichment` |
| Credential resolution (untouched) | `agent_core/cloud_credentials.py`, `agent_core/secrets.py::SecretResolver` | Already wired inside every adapter (ADR 0079); this spec calls the adapter, never a credential function directly |
| Read-only test precedent | `tests/agent_core/test_observability_readonly.py` | Extend by adding this spec's new call site to whatever it already asserts about callers, if applicable — see `tasks/02` |

---

## Functional Behavior (proposed)

```
IncidentLearningAgent.execute(context)          # unchanged trigger: reads <repo>/incidents/*.md
  for each postmortem:
    parse frontmatter                            # unchanged
    correlate against modified/related files     # unchanged
    if not matched: continue                     # unchanged
    if observability_provider present:
      build TenantEnvironment in-process from observability_binding (if any)
      try: query_observability(provider, ref, tenant_env=...) -> ObservabilitySignal
           record.enrichment = signal.to_postmortem_dict()
      except Exception as exc:                     # ADR 0124 §3: never propagate, always degrade
           append one line to context.metadata["incident_blind_spots"]
    append record to context.past_incidents      # unchanged
```

Nothing above is a loop over a provider's event stream or a scheduled call — one bounded query per
already-matched postmortem, on the same read that already happens every run.

---

## Contracts (proposed)

**Postmortem frontmatter** (extends the existing `title`/`date`/`severity`/`files`/`commit`
schema, all new fields optional):

```yaml
observability_provider: azure   # azure | aws | gcp — query_observability's existing `provider` values
observability_ref: <string>     # opaque, provider-interpreted; maps to query_observability's alert_ref
observability_binding: <string> # optional; read only when provider == "azure" (log_analytics_workspace_id)
```

**`IncidentRecord`** (`agent_core/context/context_bus.py`) gains one field:

```python
enrichment: Optional[dict] = None
```

No other type changes. `query_observability`'s signature, `ObservabilitySignal`, and every
adapter's contract are unchanged by this spec.

---

## Data Changes

None. No migration, no new table, no persisted state — `enrichment` lives only on the in-memory
`IncidentRecord` for the duration of one run, exactly like every other `ContextBus` field.

---

## Risks & Open Questions

- A postmortem author must know their provider's `alert_ref` shape (a KQL target string for
  Azure) to fill in `observability_ref` correctly — a documentation gap, not a code gap. Note it in
  whatever doc explains how to write a postmortem (if one exists) or in `incidents/README.md` if
  the repo being onboarded has one.
- `observability_binding` is read only for `provider: azure` today; if a future postmortem sets it
  for `aws`/`gcp` it is silently ignored (those adapters don't take a binding argument). Named here
  so it does not read as an oversight later.
- No `incidents/` directory exists in this repo, so this path cannot be verified end-to-end against
  real data — only against the fixture `tasks/02` adds. The same limitation A9's catalog entry
  already names for graph-assisted correlation.

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 1 | Frontmatter fields read into the parsed dict | `agent_core/agents/incident_learning.py::_parse_postmortem` (no change needed — `yaml.safe_load` already returns every key; confirm and note in the task) | `data.get("observability_provider")` etc. are available without a `_parse_postmortem` edit |
| 2 | Enrichment call + blind-spot degrade | `agent_core/agents/incident_learning.py::execute` | A postmortem naming a provider gets one `query_observability` call; a failure appends a blind spot and does not raise |
| 3 | In-process `TenantEnvironment` construction | `agent_core/agents/incident_learning.py` (new small helper, mirrors `_tenant_env_for_cloud`) | No import of `TenantRegistry`, no new CLI flag anywhere |
| 4 | `IncidentRecord.enrichment` field | `agent_core/context/context_bus.py` | `IncidentRecord(...).enrichment` defaults to `None`; existing constructions unaffected |
| 5 | Read-only grep coverage | `tests/agent_core/test_observability_readonly.py` (extend if it lists callers; otherwise confirm it already covers this by construction) | Test still passes; explicitly checked, not assumed |
| 6 | Fixture postmortem + fixture Azure response, end-to-end unit test | `tests/agent_core/test_incident_learning.py` (or new), `tests/fixtures/observability/azure/*` (reuse phase-3/06's fixture if shape matches) | `IncidentLearningAgent().execute(context)` on the fixture postmortem populates `enrichment`, no network call |

**File-count check:** ~2-3 files touched across both tasks — inside `99-execution-enforcement.md`'s
per-session limit.

---

## Decisions Required Before Implementation

*(none — all closed below and in [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md))*

## Verified Decisions

| # | Decision | Source |
|---|---|---|
| VD1 | A8 ships as postmortem-triggered bounded enrichment inside `IncidentLearningAgent`; it does not wait on A2, and adds no live alert route of any kind | [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md) §Decision, closing K1 for the new `IncidentLearningAgent` → `agent_core.integrations.observability` edge |
| VD2 | Frontmatter carries three flat optional fields — `observability_provider`, `observability_ref`, `observability_binding` — matching `files`/`commit`'s existing flat shape; `observability_binding` is read only for `provider: azure` | Session 2026-09-13, confirmed with the user over a nested-block alternative |
| VD3 | `TenantEnvironment` is constructed in-process from the postmortem's own fields, mirroring `_common.py::_tenant_env_for_cloud`; no `org_id`/tenant-registry plumbing is added to any `ContextBus`-constructing call site | [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md) §2, rejecting the tenant-registry alternative explicitly |
| VD4 | A failed or absent enrichment call is caught and appended to `context.metadata["incident_blind_spots"]`, never raised — the same degrade path an unresolvable `files`/`commit` already uses | [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md) §3, consistent with ADR 0122 §5's framing of this agent as fully non-fatal |
| VD5 | The enriched result lands on a new `IncidentRecord.enrichment: Optional[dict]` field, populated from `ObservabilitySignal.to_postmortem_dict()`, kept structurally apart from the human-authored `summary` | Session 2026-09-13, confirmed with the user over folding it into `summary` |
| VD6 | This spec verifies against the Azure Monitor adapter only; the dispatch is left generic enough that AWS/GCP need no further agent-side change, but live fixture verification for them is a follow-on, not a blocker | [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md) §5 |

---

## Constitutional Alignment

- `K1` — a new seam (`IncidentLearningAgent` → `agent_core.integrations.observability`) is opened
  and is recorded by [ADR 0124](../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md),
  not by this spec-plan alone.
- `N2` — no graph re-index required; this is a code change, not a docs/graph-only change.
- `A13`/`N3` — no adapter, credential path, or `SecretResolver` call site changes; this spec only
  adds a caller.
- `K7` — tests only where this spec's Evaluation Criteria name them (the fixture test and any
  extension of the read-only grep test).
- `N17` — this spec-plan and its ADR were written in Mode A, no code. `tasks/01`–`02` are Mode B.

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
