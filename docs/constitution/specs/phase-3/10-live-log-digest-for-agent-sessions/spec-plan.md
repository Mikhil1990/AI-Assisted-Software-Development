# Spec Plan: Live log digest for agent sessions

**Phase:** 3 — Observability & incident track (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** A12 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-3/06](../06-observability-connector-family/spec-plan.md) / A6 (built) — its `azure_monitor.py` adapter and `ObservabilitySignal` schema are the only App Insights path this spec may use. Independent of A2/A3/A5 (all open, none startable here).
**Governing ADR:** [0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched-never-polled.md) — observability is push-triggered and pull-enriched, **never polled**. Read it before writing anything; §VD1 and Review Note 2 are where a task will look like it may build a poller and may not.
**Status:** `built` · 2026-09-13 · pytest 669 passed, 12 skipped · unit A12 · stream `deployment`.

---

## Start here

- **What this delivers, in one sentence:** during a live test of a real ("pig") application, a human
  or the coding agent runs **one command** — `agent-cli logdigest` — that reads the pig app's live
  log file(s) **and** the matching Application Insights window, normalizes both into **one JSONL
  digest at one path**, so the coding agent reads a single file and acts.
- **The problem, verified 2026-09-13:** a live test produces diagnostics in two disconnected shapes
  — local log files (free-form lines, stack traces, request ids) and App Insights (KQL, its own
  schema). Today an agent session must retrieve, parse and join both inline, and every session
  re-derives the parsing. There is no shared, normalized, one-path artifact.
- **What exists and must be reused, not rebuilt:**
  - `agent_core/integrations/observability/azure_monitor.py::query_azure_monitor` — the only module
    allowed to import `azure.monitor.query`; parameterized KQL, `ObservabilitySignal` out.
  - `base.py::query_observability` — frozen provider dispatch (`azure|aws|gcp|supabase`).
  - `agent_core/cli/_main.py` — the argparse registration point every `agent-cli` command uses.
- **What is emphatically NOT in scope, named so a task does not drift into it:**
  - **A daemon, file-watcher, tail -f loop, scheduler row or periodic poller.** ADR 0068 forbids
    the poller outright; the command is one-shot, invoked by a human or an agent session. **This is
    the single most likely drift in this spec.**
  - **Any write to the pig app, its cloud resources, or Log Analytics.** Read-only by construction.
  - **A second App Insights client** or a raw-KQL passthrough flag (Review Note 3).
  - **An API route, SPA page or `agent_monitoring/` surface.** The consumer is a coding agent
    session reading a file, not the hosted app (ADR 0030's product surfaces are untouched).
  - **Ingesting the digest anywhere** — it is a file on disk; nothing reads it into the platform.
  - **New pytest coverage** beyond the existing suite (K7). Verification is the fixture + real
    command runs below.

## Decisions Required Before Implementation

*All rows closed 2026-09-13 — none open. A task file must not re-ask any of these.*

| # | Decision | Status |
|---|---|---|
| D1 | Daemon/watcher vs one-shot command? | ~~One-shot `agent-cli logdigest`; ADR 0068 forbids a poller~~ (VD1) |
| D2 | Where does the App Insights read live? | ~~Inside the existing A6 `azure_monitor.py` adapter as a bounded window query — no second client~~ (VD2) |
| D3 | Raw KQL flag? | ~~No — one fixed, parameterized query template; timespan + optional correlation-id substring are the only parameters~~ (VD2) |
| D4 | Output shape? | ~~One JSONL file, one flat record schema, timestamp-sorted across both sources; optional `--md` human summary~~ (VD3) |
| D5 | Output location? | ~~`--out` path, default `./logdigest-<UTCtimestamp>.jsonl` in cwd — a plain file an agent session reads~~ (VD3) |
| D6 | Credentials? | ~~`SecretResolver` (federated-first per ADR 0079), lazy azure import behind the adapter — same as A6~~ (VD4) |
| D7 | New tests? | ~~No (K7) — fixture + real command runs are the signals; the file parser is still a pure module-level function so tests can be added later~~ (VD5) |
| D8 | Which sources in v1? | ~~Local log file(s) + Azure App Insights only. CloudWatch/GCP/Supabase windows are future work; the parser is provider-agnostic by design~~ (VD2) |

## Verified Decisions

- **VD1 — One-shot CLI, never a poller.** `agent-cli logdigest` runs once per invocation and exits.
  No daemon, no watcher, no schedule row, no loop. The trigger is the human or agent session that
  runs it (push-triggered in ADR 0068's sense).
- **VD2 — A6 is the only cloud path.** Add one function to the existing
  `agent_core/integrations/observability/azure_monitor.py` — e.g.
  `query_azure_monitor_window(workspace_id, since, until, correlation_id=None, max_rows=200)` —
  using **one fixed KQL template** over a union of `AppExceptions`, `AppRequests` and `AppTraces`
  within the window, ordered by `TimeGenerated`, row-capped. Parameters are bound/parameterized,
  never string-formatted into query text (mirrors the existing `_KQL_TEMPLATE` discipline). No new
  module, no new SDK import outside this adapter, no raw-KQL flag.
- **VD3 — One normalized output, one path.** Default output `./logdigest-<UTCtimestamp>.jsonl`
  (override with `--out`). One record schema for both sources, timestamp-sorted:
  `{"ts", "source" ("file:<path>" | "appinsights"), "level", "message", "correlation_id", "service",
  "exception_signature", "attrs"}` — `attrs` carries source-specific fields verbatim (raw line
  number for file entries; KQL column values for App Insights). `--md` additionally writes a
  human-readable summary beside it. The coding agent reads one file and acts.
- **VD4 — Read-only, credential-free by seam.** The command reads log files and queries Log
  Analytics; it writes only its own output file(s). Azure credentials resolve through
  `SecretResolver` (federated-first per [ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md));
  the azure SDK stays lazily imported inside the adapter. A missing workspace id or failed auth
  degrades to a **file-only digest plus a stderr warning, exit 0** — a live test must not hard-fail
  because the cloud half is unconfigured.
- **VD5 — No new tests (K7); pure core anyway.** The file parser is a pure module-level function
  (lines in, records out) so future tests are trivial, but the suite stays at its baseline. Real
  signals are the commands in the task's Evaluation Criteria.
- **VD6 — File parsing is generic and best-effort.** Handle common line formats (ISO or
  `YYYY-MM-DD HH:MM:SS` timestamps, level words, logger names), fold continuation/stack-trace lines
  into the preceding record, best-effort extraction of request/correlation ids from the line.
  Unparseable lines are kept as `level=unknown` records — never dropped, never crashed on.

## Review Notes — the regressions a naive reading produces

1. **Building a watcher.** `--follow`/tail-loop/inotify feels natural next to "live logs" and is
   forbidden (VD1). A task reaching for `time.sleep` in a loop has drifted.
2. **A second Azure client.** Importing `azure.monitor.query` anywhere but
   `observability/azure_monitor.py` breaks A6's one-module line. Extend that module.
3. **String-formatted KQL.** Interpolating timestamps/ids with f-strings into query text repeats
   the bug A6's parameterization exists to prevent. Bind parameters.
4. **Dropping unparseable lines.** A live test's ugliest lines are usually the interesting ones.
   `level=unknown` beats silence (VD6).
5. **Hard-failing without cloud config.** The pig-app file half alone is already useful; a missing
   workspace id is a warning, not an error (VD4).
6. **Routing through `agent_monitoring/`.** No API route, no SPA panel, no DB row — the output is a
   file consumed by a coding agent session (Start here, out-of-scope list).

## Evaluation summary (full criteria in the task file)

- `uv sync --extra dev --extra monitoring && uv run pytest` — exit 0, count unchanged from the
  recorded baseline.
- `uv run agent-cli logdigest --file <fixture>` — exit 0, valid JSONL, timestamp-sorted,
  unparseable lines preserved as `level=unknown`.
- Same command with `--provider azure --window 30m` against a configured workspace — App Insights
  records present in the same file with `source: "appinsights"`; with **no** workspace configured —
  file-only digest, warning on stderr, still exit 0.
- Unknown provider value → `ValueError` naming the accepted providers (reused from
  `query_observability`).

## Out of scope

CloudWatch/GCP/Supabase window queries · any daemon/poller/watch mode · raw-KQL flag · API/SPA
surface · ingesting the digest into the platform · uploading logs anywhere · new tests · a
migration · commit or push (K8) · any branch other than `main` (N18).
