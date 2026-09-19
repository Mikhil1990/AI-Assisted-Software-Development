# tasks/01 — promise extraction, deterministic checkers, evidence rule, per-run clone

**Stream `agent-context`. No migration.** New candidate-builder module beside the existing audit;
touches `agent_core/audit.py` (replaced reduction), `agent_core/agents/audit.py` (narration input),
`agent_core/cli/audit.py` (clone, storage, delta), one new prompt pack, one new agent key in
`config/local.json` + `config/config.example.json`. No new table, no route, no SPA change (tasks/02).

## ⚠️ Before you start

- Read [ADR 0171](../../../../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)
  in full, and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** extract-only
  cached LLM pass (VD1); low-effort keys with an explicit 8000 ceiling that **raise** on truncation
  (VD2); deterministic per-type checkers with an unchecked → limits-line rule (VD3); evidence dropped
  in code (VD4); `kind="critical_promises"`, no migration (VD5); `per_run_checkout`, never `/app` (VD6).
- Read `agent_core/audit.py` and `agent_core/cli/audit.py` in full — you are about to edit both. Read
  `agent_core/agents/audit.py` for the narration contract (it reads only `context.audit_findings` off
  the bus — keep that separation, map/02's row binds it).
- Read `agent_core/cli/_clone.py::per_run_checkout` — the hosted path must read **only** inside the
  yielded directory. Read `agent_core/context/codebase_map.py` for where endpoints/entities live on
  the map.
- Read `agent_monitoring/db.py`'s `create_audit_report` / `get_latest_audit_report` signatures (both
  backends) before writing storage code.
- Confirm `git status` is clean or record the diff baseline; `uv sync --extra dev --extra monitoring
  && uv run pytest` and report the count (expected baseline: 691 passed). Do not add tests (K7).

## Steps

1. **The promise record.** One typed shape for a promise: `id`, `document` (path + section or line),
   `claim` (one sentence), `promise_type` (`route | table | guard | env_var`), `target` (the route
   path / table name / rule text / var name to check). Everything downstream works on these.
2. **Extraction, cached.** New prompt pack `agent_core/prompts/audit_promises/` — its instructions say
   exactly what ADR 0171 §2 allows: output only promises that each name their source document and a
   checkable claim of one of the four types; nothing else. The builder gathers the document set
   (Accepted-status ADRs by parsing each `**Status:**` line, spec Verified Decisions tables,
   `product-rules.md`, the drafted baseline sections' stored text), hashes it, and checks the cache
   (store the cached list + hash in the existing product-scoped storage used for derived artefacts —
   reuse a mechanism, add no table). Cache hit → no LLM call. Cache miss → one `audit_promises` call;
   drop every output missing document or claim or type, in code, at debug log. `config`: new
   `audit_promises` key, `glm-5p3-flash`, `reasoning_effort: low`, `max_tokens: 8000` — and add the
   explicit `max_tokens: 8000` to the existing `audit` key (it inherits 4000 today). Both calls:
   a truncated or empty reply raises `LLMTruncatedError`-style — it never returns an empty report.
3. **The checkers.** Per `promise_type`, one deterministic function returning
   `kept: bool, anchor: str | None`: route → the map's endpoints; table → the checkout's migration
   files; guard / env_var → match against the checkout's files. Run inside the `per_run_checkout`
   block when the run is hosted; `--repo-path` keeps the local CLI path. A promise with no applicable
   checker → `unchecked`, never a finding.
4. **The candidate set and fingerprint.** Broken promises = candidates (≤ 20 — keep
   `MAX_CANDIDATES` as the ceiling; deterministic order: document path, then promise id).
   `fingerprint` = hash over the candidate list + verdicts, never the narrative.
5. **Narration, ranked and capped.** The narration call receives only the capped candidate set with
   its evidence and returns ranked findings, each with `document`, `code_anchor` and a one-line
   "why it is critical". In `cmd_audit` (and the future route's shared core), **code** resolves every
   citation against the brain and the checkout and drops any finding that fails; then cap at 10.
   The report's first line is the limits line: empty baseline sections + unchecked promise count.
6. **Storage and delta.** Store via `create_audit_report` with `kind="critical_promises"`,
   `repo_connection_id` when hosted, and build the delta against the previous row of the same kind
   (new / still broken / resolved), reusing the existing `_format_audit_delta` shape.

## Evaluation Criteria

Verify with a scratch fake-LLM script in the session scratchpad (temp DB, a test product with stored
baseline sections, a small fixture repo as the checkout). Real output, not belief.

1. **Baseline unchanged.** `uv run pytest` before and after gives identical counts (no tests added). Report both.
2. **Extraction drops the uncited.** A fake extraction reply containing one promise with document + claim and two without → the candidate list holds **exactly 1**.
3. **Cache fires.** Second run over unchanged documents → **0** extraction calls (count them in the fake); edit one ADR's text → **exactly 1** call, new candidates.
4. **Superseded excluded.** Mark the fixture's ADR `**Status:** Superseded by …` → its promise disappears from candidates on the next run.
5. **Checkers are right.** A route promise whose path is in the map's endpoints → `kept`; remove it → `broken` with the endpoint as anchor. Same for a table promise against the migrations dir.
6. **Truncation raises.** Fake reply with `finish_reason=length`, empty content → the run raises; `audit_reports` gains **0** rows.
7. **Evidence rule bites end to end.** A narration output citing a file not in the checkout → **0** rows carry it; the report shows the other findings.
8. **Cap and rank.** 15 broken candidates → the report holds **exactly 10**, each with a "why it is critical" line, limits line first.
9. **Unchecked → limits line only.** A promise of a type with no checker appears in the limits line and **nowhere else**.
10. **Fingerprint is stable.** Two consecutive runs, no input change → identical `fingerprint`; change a checkout file so a verdict flips → fingerprint changes and the delta line names the promise resolved/new.
11. **No `/app`.** Run with the hosted path on a fixture connection → every path the checkers read is under the `per_run_checkout` yield (assert in the scratch script).
12. **Both backends.** Same run against the Postgres test backend (if the suite's fixture covers it) — storage succeeds through `monitoring_db` only.
13. **Diff scope.** `git diff --stat` shows only the files named in the header, plus the map/ docs the hook names.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (Steps 1–6 done, each criterion
with its signal, test counts, files, where tasks/02 starts). Update the `map/` rows the `docs_sync`
hook names (`map/01` F18 audit row, `map/02` module edges). Do not flip the spec Status line —
tasks/02 owns it.
