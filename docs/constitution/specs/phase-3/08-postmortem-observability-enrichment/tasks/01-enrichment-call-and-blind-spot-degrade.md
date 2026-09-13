# A8 · tasks/01 — Enrichment call, in-process TenantEnvironment, blind-spot degrade

## ⚠️ Before you start

- Read [ADR 0124](../../../../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md)
  in full and the spec plan's **Verified Decisions** (VD1–VD6) and **Review Notes** 1–4.
- Read `agent_core/agents/incident_learning.py` **in full** — both `_parse_postmortem` and
  `execute`. Read `agent_core/integrations/observability/base.py::query_observability` and
  `azure_monitor.py::query_azure_monitor` in full — note exactly which arguments raise
  `ValueError` and under what condition. Read `agent_core/cli/_common.py::_tenant_env_for_cloud`
  — your `TenantEnvironment` construction mirrors its shape, not the tenant-registry path.
- **This task adds no CLI flag, no `org_id`, no tenant-registry lookup, and no inbound receiver.**
  If you find yourself importing `TenantRegistry` or adding an argparse flag to any file under
  `agent_core/cli/`, stop — that is the alternative ADR 0124 rejected, not a shortcut available here.
- Record the `uv run pytest` baseline before the first edit.
- K7: you may add/extend the unit test named in Evaluation Criteria below — it is an acceptance
  criterion, not net-new coverage. No other tests without asking.

## Steps

1. In `agent_core/agents/incident_learning.py::execute`, after a postmortem's `matched` files are
   found non-empty (the existing `if not matched: continue` guard already sits above the insertion
   point — enrichment applies only to postmortems already correlated to this diff, exactly like
   every other field on `IncidentRecord`), read `data.get("observability_provider")` and
   `data.get("observability_ref")`. If either is absent or empty, skip enrichment entirely — the
   record is built exactly as it is today.
2. When both are present, build a `TenantEnvironment` in-process. Add a small module-level helper,
   e.g. `_tenant_env_for_observability(provider: str, binding: str) -> Optional[TenantEnvironment]`,
   mirroring `_tenant_env_for_cloud`'s shape: for `provider == "azure"`, return
   `TenantEnvironment(tenant_id="local", cloud_provider="azure", azure=AzureEnvironment(log_analytics_workspace_id=binding or None))`.
   For `aws`/`gcp`, return a `TenantEnvironment(tenant_id="local", cloud_provider=provider)` with no
   binding field set (neither adapter needs one — confirm this by re-reading `cloudwatch.py` and
   `gcp_errors.py` before assuming otherwise). For any other provider string, return `None`, which
   is not an error case — `query_observability` itself will raise the descriptive `ValueError`.
3. Call `query_observability(provider, ref, tenant_env=tenant_env)` inside a `try`/`except
   Exception as exc` block — ADR 0124 §3 requires enrichment failure to always degrade to a blind
   spot, never propagate, and adapters raise their SDK's own exception types (e.g. Azure
   `HttpResponseError`, botocore `ClientError`), not just `ValueError`/`ImportError`. On success, set
   `record.enrichment =
   signal.to_postmortem_dict()` (build the `IncidentRecord` with this field populated, or set it
   after construction — either is fine, `IncidentRecord` is a pydantic model). On failure, append
   `f"postmortem '{title}' ({postmortem_path.name}) named observability provider '{provider}' but "
   f"enrichment failed: {exc}"` to the existing `blind_spots` list — do **not** let the exception
   propagate out of `execute()`.
4. Add `enrichment: Optional[dict] = None` to `IncidentRecord` in
   `agent_core/context/context_bus.py`, immediately after the existing `matched_files` field.
5. Confirm (do not skip this — it's a real check, not a formality) that `_parse_postmortem` needs
   no edit: `yaml.safe_load` already returns every frontmatter key into the `frontmatter` dict, so
   `data.get("observability_provider")` etc. are already reachable without touching the parser.

## Evaluation Criteria

- [ ] A postmortem fixture with no `observability_provider` field, run through
      `IncidentLearningAgent().execute(context)`, produces an `IncidentRecord` with
      `.enrichment is None` and an unchanged `context.metadata.get("incident_blind_spots", [])` —
      run the existing `test_incident_learning.py` suite unmodified and confirm it is still green
      (byte-for-byte behavior preserved for every postmortem shape that predates this task).
- [ ] A postmortem fixture with `observability_provider: azure`, a non-empty
      `observability_ref`, and `observability_binding: <fixture workspace id>`, with
      `query_azure_monitor` monkeypatched (or its underlying SDK call replaced) to return a known
      `ObservabilitySignal`, produces an `IncidentRecord` whose `.enrichment ==
      signal.to_postmortem_dict()` exactly (assert on the dict's actual values, not just
      `is not None` — Review Note 3).
- [ ] The same postmortem, with the monkeypatch instead raising `ValueError("no workspace")`,
      produces `.enrichment is None` and exactly one new string in
      `context.metadata["incident_blind_spots"]` naming the postmortem's title — and
      `execute()` returns normally (no exception reaches the caller).
- [ ] A postmortem with `observability_provider: azure` but an empty/missing
      `observability_binding` still calls `query_observability` (binding is optional at this
      layer; `query_azure_monitor` itself decides whether it's required) and degrades to a blind
      spot exactly as the previous bullet, rather than being skipped before the call.
- [ ] `git diff --stat` after this task names only `agent_core/agents/incident_learning.py`,
      `agent_core/context/context_bus.py`, and the test/fixture files added — confirmed by running
      the command and reading its output, not by memory of what was edited.
- [ ] `grep -n "TenantRegistry\|org_id\|--org-id" agent_core/agents/incident_learning.py` returns
      no matches.
- [ ] `uv run pytest` passes at or above the recorded baseline.

## Out of scope for this task (do not drift into it)

- Any inbound webhook route or handler (unit A2).
- Verifying against real AWS/GCP fixtures (VD6 — Azure only this task; `tasks/02` may add a fixture
  test but the dispatch itself needs no further agent-side change for those providers).
- `tasks/02`'s doc/map reconciliation and the consolidated read-only grep-test extension.
