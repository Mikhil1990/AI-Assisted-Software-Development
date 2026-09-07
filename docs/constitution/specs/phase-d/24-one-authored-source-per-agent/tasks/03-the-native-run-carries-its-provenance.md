# Task 03 — a native run carries the dossier and packet it was admitted against

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D14 · **Session:** B (this task alone) · **Governing ADR:** [0107](../../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) · **Migration:** **one** — `0048`

## ⚠️ Before you start

- **Session A (`tasks/01`+`02`) must be done first**, with every criterion of both verified.
- Read **ADR 0107 in full** — §1 (the two ids), §2 (optional, fail-open, and why that is not a
  contradiction of ADR 0101 §2), §3 (the chat confirmation stays a confirmation), §4 (the plugin never
  sees the work kind).
- Read the spec's **Review Notes 4, 5 and 6**. Note 5 is a tenancy hole, not a nicety.
- Read: `agent_monitoring/history.py::AgentRunRecord`; `agent_monitoring/api/_helpers.py::RunIngestRequest`;
  `agent_monitoring/api/_app.py::api_ingest_run` (`POST /api/runs`) and the `GET /api/runs` /
  `GET /api/runs/{run_id}` routes; `record_run_start` in **both** `db_sqlite.py` and `db_postgres.py`;
  `agent_core/cli/_main.py`'s `report-run` parser and `cmd_report_run` including the **spool** path;
  `agent_monitoring/migrations/versions/0047_dossier_work_request.py` as the migration template.
- Read Step 5 of `change-impact`, `code-correction`, `feature-build` and `feature-planning`'s
  `SKILL.md`, and `docs/decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md`.
- **This is the spec's only migration.** Do not add a second, and do not fold any of session A's work
  into this session.
- **VD9 is closed: the native path does not open a DB approval and does not mint packets** (Review Note
  6). If that starts to look easy while you are in this code, it is still out of scope.
- **VD10 is closed: no `SKILL.md` may read or branch on the work kind.**
- Record `uv run pytest` before your first edit.

## Steps

1. **Migration `0048`** — two nullable columns on `runs`: `dossier_id`, `packet_id`. Nullable is the
   decision (ADR 0107 §2), not a convenience. Verify it applies **and** downgrades cleanly against the
   existing baseline.

2. **The record and both backends.** `AgentRunRecord` gains the two optional fields;
   `record_run_start` in `db_sqlite.py` and `db_postgres.py` writes them. Existing callers that pass
   neither must be unaffected — default `None`, never `""`.

3. **Ingest.** `RunIngestRequest` gains `dossier_id: Optional[str]` and `packet_id: Optional[str]`.
   **Enforce tenancy (Review Note 5):** when a `dossier_id` is supplied, verify it belongs to the
   authenticated identity's org before it is stored, and reject with the shape the route already uses
   for a cross-org reference. `tenant_id`, `initiated_by` and `deployment_model` stay **server-stamped**
   — do not accept them from the caller (ADR 0044 Review Note 1). Do the same check for `packet_id` if
   the existing packet accessors make it cheap; if you do not, say so explicitly in the log and name
   why.

4. **Read models.** `GET /api/runs` and `GET /api/runs/{run_id}` return the two fields. No SPA work is
   required by this task; if you touch the SPA, say so and keep it to displaying what is now returned.

5. **`agent-cli report-run` gains `--dossier-id` and `--packet-id`**, both optional, passed through to
   the ingest body. **The spool path must carry them too** — a spooled run that loses its provenance on
   flush is the same orphan row this task exists to remove.

6. **The four skills' Step 5.** Each of `feature-planning` and `feature-build` passes the
   `--packet-id` / `--dossier-id` it admitted at Step 0. `change-impact` and `code-correction` pass
   them **only when the invocation had them** — they routinely run against a repo with no dossier, and
   that path must stay exactly as it is (Review Note 4).
   These are `SKILL.md` prose edits **outside** the generated rule blocks — reporting is mechanics, not
   behaviour (VD2). Confirm `--check` still passes afterwards.

7. **Bump the plugin version** and run `claude plugin validate claude_plugin --strict`.

8. **Docs.** `docs/status/plugin-packaging.md` — dated entry (additive, not breaking).
   `map/05-surface-map.md` §1 `report-run` row; `map/06-public-surfaces.md` — the CLI flags and the
   `POST /api/runs` field additions; `map/04-data-contracts.md` — the `runs` columns and the ingest
   contract. Reconcile whatever else `docs_sync` names.

## Evaluation Criteria

1. **The migration applies and downgrades.** Show `alembic upgrade head` from the pre-`0048` baseline
   and a `downgrade` back, both exit 0, and the two columns present then absent.
2. **The omitted case is unchanged — verify this first (Review Note 4).** `agent-cli report-run` with
   **neither** flag, from a repo with no dossier: same behaviour as before, **exit 0**, spool on
   failure. Show the command and its output, and show the stored row has `dossier_id` / `packet_id`
   `NULL` — not `""`.
3. **The supplied case joins.** Report a run with a `--dossier-id`, then show that dossier's runs
   retrievable by that id — the actual query and its rows. State explicitly whether this was exercised
   against a live hosted app or against the local backend, and do not describe the latter as the former.
4. **Cross-org is rejected (Review Note 5).** Report a run naming a `dossier_id` belonging to another
   org and show it is refused, with the status code and body. **A criterion-3 pass without this is not
   evidence** — an unchecked join key is a tenancy hole.
5. **The spool preserves provenance.** Force a spooled report with both ids (unset
   `AGENT_PLATFORM_API_URL`), inspect the spool file and show both ids present; flush it and show they
   arrive. A spool that drops them fails this criterion.
6. **Server-stamped fields are still server-stamped.** Post an ingest body attempting to set
   `tenant_id` / `initiated_by` / `deployment_model` and show they are ignored or rejected, not honoured.
7. **The work kind has not leaked into the plugin (VD10).**
   `grep -rniE "work.?kind|tech_debt|hotfix" claude_plugin/` → no match. Show the output.
8. **Session A's invariant still holds:** `uv run python scripts/render_agent_rules.py --check` → exit
   0 after the Step 6 edits. The reporting prose must be outside the generated blocks.
9. **`claude plugin validate claude_plugin --strict`** → passes, exit 0.
10. **`uv run pytest`** at or above the session-B baseline.

## Out of scope

Opening a DB approval on the native path, or minting packets there (VD9 / ADR 0107 §3, Review Note 6).
Passing the work kind to any skill (VD10). Stamping `prompt_hash` on native runs — ADR 0046 §1/VD10 and
ADR 0107's consequences keep it `None`. Touching admission (VD8). SPA screens beyond displaying the two
new fields. Adding tests (K7). The `set_dossier_primary_run_id` reverse join, which stays the
subprocess path's.

## Close the loop

**This is the last task of unit D14.** One dated entry in `docs/status/phase-d-implementation-log.md`
(ADR 0066), stream `agent-context` named in it: Steps by number, every criterion with its real signal,
pytest before/after, the migration named, files touched, `map/04` / `map/05` / `map/06` rows updated.
Then flip the spec-plan's `**Status:**` line to `built` with the date and the verified pytest count, and
let the Stop hook regenerate the rollup — **never hand-edit** `specs/README.md`, `not-built.md`,
`unit-catalog.md` or `CLAUDE.md` §8. State plainly any criterion across the three task files that could
not be verified and why — in particular whether anything was exercised against a live hosted app.
