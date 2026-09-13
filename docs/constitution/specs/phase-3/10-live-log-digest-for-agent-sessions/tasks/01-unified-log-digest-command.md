# A12 · tasks/01 — `agent-cli logdigest`: unified live-log + App Insights digest

## ⚠️ Before you start

- Read the [spec plan](../spec-plan.md) in full — **Verified Decisions VD1–VD6** and **Review Notes
  1–6** are the whole design; nothing here re-opens them.
- Read [ADR 0068](../../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched-never-polled.md)
  in full. If any step below looks like it needs a loop, a watcher or a schedule row, you have
  misread it — the command is one-shot (VD1).
- Read `agent_core/integrations/observability/base.py` and `azure_monitor.py` **in full** — note the
  `_KQL_TEMPLATE` parameterization discipline and that this module is the only place
  `azure.monitor.query` may be imported.
- Read `agent_core/cli/_main.py` and one small existing command module (e.g. `reporting.py`) for
  the house argparse + `set_defaults(func=...)` pattern.
- Record the baseline: `uv sync --extra dev --extra monitoring && uv run pytest`. Report the count
  before your first edit; it must be **unchanged** at close (K7 — no new tests).
- **No migration, no commit/push (K8), no branch (N18), no API/SPA/`agent_monitoring/` change.**

## Steps

1. **File parser (pure core).** New module `agent_core/cli/logdigest.py`. Add a module-level pure
   function, e.g. `parse_log_lines(lines: List[str], source_path: str) -> List[Dict[str, Any]]`:
   lines in, normalized records out per spec VD3/VD6 — timestamp parsing (ISO and
   `YYYY-MM-DD HH:MM:SS`), level-word detection, continuation/stack-trace folding into the
   preceding record, best-effort correlation/request-id extraction, unparseable lines kept as
   `level=unknown` with the raw line in `attrs`. No I/O in this function.
2. **App Insights window query.** In
   `agent_core/integrations/observability/azure_monitor.py`, add
   `query_azure_monitor_window(workspace_id, since, until, correlation_id=None, max_rows=200)`
   per VD2: **one fixed KQL template** unioning `AppExceptions`, `AppRequests`, `AppTraces` in the
   window, ordered by `TimeGenerated`, row-capped, parameters bound — never string-formatted into
   the query text. Reuse the module's existing severity mapping and `SecretResolver` wiring. Map
   rows to the same flat record shape the file parser emits (`source="appinsights"`, KQL columns in
   `attrs`). Do **not** touch `query_azure_monitor` or the frozen dispatch in `base.py`.
3. **CLI command.** Register `logdigest` in `agent_core/cli/_main.py`. Flags: `--file` (repeatable),
   `--since`/`--until` (optional, ISO; file entries outside the window are filtered only when both
   are given), `--provider azure` + `--workspace-id` (optional; without a resolvable workspace the
   run degrades per VD4), `--correlation-id` (optional filter for the App Insights half),
   `--max-rows` (default 200), `--out` (default `./logdigest-<UTCtimestamp>.jsonl`), `--md`
   (optional summary). Merge file + cloud records, sort by `ts`, write the JSONL file; print the
   output path and per-source record counts to stdout.
4. **Fixture + demo.** Create `tests/fixtures/logdigest/sample-pig-app.log` — a realistic live-test
   sample including stack traces, multi-line entries, at least one unparseable line, and one
   correlation id repeated across lines. Use it for your own verification runs.
5. **Docs + map.** Add the `logdigest` command to the CLI surface rows in
   `docs/constitution/product/map/` (01-feature-map and 03-module-graph — one row each: new module
   `agent_core/cli/logdigest.py`, edge to `observability/azure_monitor.py`), and a short usage note
   in `docs/help/` next to the onboarding/live-run material. If the `docs_sync` hook names other
   sections, reconcile those too.

## Evaluation Criteria — verify each with real output before closing

1. `uv run pytest` — exit 0, test count **unchanged** from the recorded baseline (K7).
2. `uv run agent-cli logdigest --file tests/fixtures/logdigest/sample-pig-app.log` — exit 0;
   the output file is valid JSONL (every line `json.loads` clean); records are timestamp-sorted;
   the unparseable line is present as `level=unknown`; the stack-trace lines are folded into their
   preceding record; the repeated correlation id appears on its records.
3. `uv run agent-cli logdigest --file <fixture> --md` — a markdown summary is written beside the
   JSONL, its record count matches.
4. With an Azure workspace configured: same command plus `--provider azure --window 30m` — records
   with `"source": "appinsights"` appear in the **same** file, merged in timestamp order with the
   file records; row count ≤ `--max-rows`. **If no workspace is configured:** file-only digest,
   warning on stderr, **exit 0** (VD4).
5. `--provider bogus` → `ValueError` naming the accepted providers (reused from
   `query_observability`'s dispatch, not a new message).
6. `grep -rn "azure.monitor" agent_core/ --include="*.py"` — matches **only**
   `agent_core/integrations/observability/azure_monitor.py` (A6's one-module line holds).
7. `grep -n "f\"" agent_core/integrations/observability/azure_monitor.py` (or equivalent review) —
   no query text is built by string interpolation (Review Note 3).

## Close the loop

Append the dated entry to `docs/status/<phase-3>-implementation-log` per the house rule for the
declared stream, reconcile every section the `docs_sync` hook names, and leave the spec-plan's
Status line flip (`built`) to the session that verifies all criteria above. Do not commit (K8).
