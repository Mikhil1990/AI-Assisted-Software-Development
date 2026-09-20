# tasks/01 — migration 0060, signature masking, signal store, loader, logdigest changes

**Stream `agent-context`. One migration (`0060`), both tables.** Touches
`agent_monitoring/db.py` + `db_sqlite.py` + `db_postgres.py` (store functions),
`agent_monitoring/migrations/versions/0060_*.py`, one new signature module
(`agent_core/logs/signature.py`), one new store/loader module (`agent_core/logs/store.py`),
and `agent_core/cli/logdigest.py` (classify, quiet, candidates, collapsed line, three new window
sources, profile overrides). No route, no SPA change (tasks/02).

## ⚠️ Before you start

- Read [ADR 0174](../../../../../decisions/0174-known-log-noise-is-remembered-per-product-and-only-a-new-or-returned-signal-becomes-an-incident-candidate.md)
  in full, and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** never-seen-only
  classification with the fixed-then-back exception (VD1, ADR 0174 §1/§3); signature = masked
  template + service + exception type + top frame, exact match (VD2); `signal_records` upserted by
  the run, `incident_records` never machine-written (VD3, VD4); two tables, one migration (VD11);
  no trend math, no snooze, no poller (VD12, ADR 0068).
- Read `agent_core/cli/logdigest.py` in full — you are extending it, and its VD contracts
  (phase-3/10: one-shot, degrade-with-note, unknown lines never dropped) still bind.
- Read the A6 family's existing window query (`observability/azure_monitor.py::
  query_azure_monitor_window`) and ADR 0126 before writing the three new provider window reads —
  the degrade-with-named-note pattern and the own-sign-in tier are that ADR's, generalised.
- Read `agent_monitoring/migrations/versions/0059_*.py` and its `0058` sibling for the migration
  file shape on both backends; read `db.py`'s store-function layer before adding to it.
- Read `agent_monitoring/wiki.py`'s scope filtering (phase-b/46 VD10 hid `scope="audit"` from
  `GET /api/wiki`) — tasks/02 hides `scope="log-profile"` the same way; in this task only *read*
  the profile row if present and feed its overrides to the parser.
- Confirm `git status` is clean or record the diff baseline; `uv sync --extra dev --extra monitoring
  && uv run pytest` and report the count (expected baseline: 691 passed). Do not add tests (K7).

## Steps

1. **Migration `0060`** — `incident_records` (the decided columns per VD4: id, org_id,
   product/connection ref, title, date, severity, files, summary, root cause, fix reference,
   `source` (`app`｜`mirror`), created_by, created_at, body in the incidents frontmatter shape) and
   `signal_records` (id, org_id, product/connection ref, masked_template, service, exception_type,
   top_frame, state (`shown｜known｜fixed`), first_seen, last_seen, last_shown_at, marked_by,
   fixed_reference, created_at/updated_at). Both tables tenant-scoped; unique index on
   (org, product, signature) for `signal_records`. Store functions in `db.py` + both backends only.
2. **The signature module.** `signature.py`: masking (numbers, GUIDs, quoted strings, file paths,
   timestamps → placeholders), the signature tuple (template, service, exception type, top frame),
   and the exact-match hash. Pure functions, no I/O — the file parser and every window query call it.
3. **The store/loader.** `store.py::upsert_shown(org, product, signatures, at)` (the run's
   bookkeeping), `load_signals(org, product)` → known/returned sets, and `load_incidents(org,
   product)` merging mirror rows + app rows with the title+date dedupe — the one loader every reader
   uses (VD10).
4. **Classification in `cmd_logdigest`.** After parsing/collapsing, classify each signature (VD1):
   `known` → excluded from the problems list, counted into the collapsed line; `fixed` + present →
   **returned** candidate; not in the store → **new** candidate. Then upsert shown/last-seen for
   everything displayed. No rate math anywhere.
5. **The digest output.** "New or returned after fix" section on top (candidates); the collapsed
   known count line ("N events across M known signals (quieted) — detail in the JSONL"); JSONL keeps
   every record including known ones (VD8). `--all` and unknown-line behaviour unchanged.
6. **Provider window reads.** `query_cloudwatch_window`, `query_gcp_logging_window`,
   `query_log_analytics_window` — one bounded read-only query each, own-sign-in credential tier
   (ADR 0126 pattern), records normalised to the digest record shape, signatures through step 2.
   Failure → named note in "Read this first", exit 0 (VD7, Review Note 7).
7. **Profile overrides.** Read the product's `scope="log-profile"` wiki row if present; apply parser
   overrides (line-start regex, extra JSON keys, severity remap) and carry watch terms as a
   `profile_matched` flag on records. Absent profile → today's generic behaviour byte-for-byte.

## Evaluation Criteria

Verify with a scratch fake-run script against a temp DB (two runs required — Review Note 3). Real
output, not belief.

1. **Baseline unchanged.** `uv run pytest` before and after gives identical counts (no tests added). Report both.
2. **Migration is one, on both backends.** `alembic` upgrade on SQLite and the Postgres test backend
   creates exactly two tables; downgrade removes them.
3. **Masking holds.** Two lines differing only by an order id/GUID classify as **one** signature; a
   changed exception type or template classifies as **two**.
4. **First-run flood decays.** Run 1 over a noisy fixture: everything warning-or-worse displayed and
   recorded shown. Run 2, unchanged fixture: **0** new candidates, known count line present.
5. **Fixed-then-back fires; known never does.** Mark a fixture signature `fixed` → next run shows it
   as returned; mark another `known`, multiply its occurrences ×100 in the fixture → it stays quiet
   (collapsed line only, never a candidate).
6. **`incident_records` untouched by runs.** Two digest runs → **0** rows added to `incident_records`.
7. **Degradation.** Window query with no sign-in/SDK → exit 0, named note in the `.md`'s
   "Read this first", file half intact.
8. **Absent profile = today.** No profile row → output identical (modulo timestamps) to the current
   `logdigest` on the same fixture.
9. **No poller.** No schedule row, timer or recurring job introduced — `grep` the diff for `schedule`
   hits nothing new.
10. **Diff scope.** `git diff --stat` shows only the files named in the header, plus the `map/` docs
    the `docs_sync` hook names.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (Steps 1–7 done, each criterion
with its signal, test counts, files, where tasks/02 starts). Update the `map/` rows the `docs_sync`
hook names (`map/03` data contract for the two tables, `map/02` module edges for `logdigest` and the
new modules). Do not flip the spec Status line — tasks/02 owns it.
