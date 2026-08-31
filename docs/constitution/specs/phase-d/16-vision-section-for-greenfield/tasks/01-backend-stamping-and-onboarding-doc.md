# Task 01 — server-side `produced_by` stamping and the onboarding prerequisite

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D5 · **Governing ADR:** [0076](../../../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md)

## ⚠️ Before you start

- Read the spec's **Start here** and **Review Notes** in full, and ADR 0076 §1 (storage decision) and
  §4 (dossier-open, so you know what you must *not* touch).
- **This task adds no migration and no new route.** If you find yourself reaching for
  `alembic revision` or a new `@app.post`, stop — you have drifted from VD1/VD2. The entire backend
  change is inside the existing `api_ingest_baseline_section` handler.
- Record `uv run pytest` before your first edit. Expected **≥334 passed**.
- Read `agent_monitoring/api.py::api_ingest_baseline_section` (search `POST /api/baseline/sections`)
  and `Identity`/`get_identity` (search `auth_source`) before writing anything — the branch you add
  keys off `identity.auth_source`, an existing field, not a new one.
- Read `agent_monitoring/db_sqlite.py::upsert_baseline_section` and its Postgres mirror once, to
  confirm for yourself that no change is needed there — `produced_by` and `input_digest` are already
  plain optional parameters it writes as given. This task changes what the API layer passes in, not
  what the store function does with it.

## Steps

1. **Auth-source branch in `api_ingest_baseline_section`.** Immediately after resolving `identity`
   (before the repo-connection lookup), for `identity.auth_source == "cookie"`:
   - overwrite `body.produced_by` (or the local variable passed to `upsert_baseline_section`) with
     `f"authored:{identity.email}"` — unconditionally, regardless of what the request body carried.
   - set the `input_digest` argument passed to `upsert_baseline_section` to `None` regardless of
     `body.input_digest`.
   - treat `body.correspondence` as empty for this call (skip the correspondence-edge write block
     entirely) regardless of what the body carried.
   - `identity.email` can be `None` in principle (see `get_identity`'s cookie branch — it reads
     `user["email"] if user else None`). If it is `None`, stamp `"authored:unknown"` rather than
     producing a `produced_by` value of `"authored:None"`.
   For `identity.auth_source != "cookie"` (PAT / `agent-cli`), change nothing — the function must
   behave byte-for-byte as it does today for that path.
2. **No coverage restriction.** Confirm (do not add a check) that `arc42_section` accepts any of the
   twelve arc42 section identifiers used elsewhere in the codebase (the same values
   `spec-ontology.md` § Section ownership lists, `"01"`–`"12"`) — `upsert_baseline_section` already
   has no coverage gate; this step is a verification, not new code. If you find an existing validator
   that *does* restrict `arc42_section` to the five derived-sections set, that is the bug this step
   exists to catch — fix it to accept all twelve, citing this task.
3. **Onboarding doc.** In `docs/status/deployment.md`, extend the onboarding sequence (the same
   section P7 extended) with the greenfield case: connect an empty/scaffold repository through the
   normal flow first (no code required for the connection itself to succeed), then author a vision
   section against that `repo_connection_id`. State plainly that `RepoOnboarder`'s derivation steps
   still run against the empty repo and will produce thin/near-empty derived sections where they have
   coverage (01/03/12) — this is expected, not an error, and does not block authoring a vision section
   for the same or a different arc42 number.
4. **Map update.** If `docs/constitution/product/map/` has a row for
   `POST /api/baseline/sections` (check `map/05-surface-map.md`), extend its description to note the
   auth-source-dependent `produced_by` stamping — a reader relying on the map should not be surprised
   by this branch.

## Evaluation Criteria

- `uv run pytest` passes at ≥ the recorded baseline.
- A test (existing suite conventions, `agent_monitoring` test module) that: authenticates as a cookie
  session, POSTs to `/api/baseline/sections` with `produced_by="fake-agent"` and `input_digest="x"` in
  the body, and asserts the stored row has `produced_by == "authored:<the test user's email>"` and
  that no `section_correspondence_edges` row exists for it.
- A test that the same request made with a PAT identity stores `produced_by` exactly as submitted
  (unchanged behavior) — a regression guard for the branch added in Step 1.
- A test that an authored write to arc42 section `"02"` (no built drafting agent) succeeds and returns
  `201`, with `version == 1`, `status == "observed"`.
- `git diff --stat` shows no new file under `agent_monitoring/migrations/versions/`.
- `docs/status/deployment.md` names the greenfield onboarding sequence explicitly (grep for "vision
  section" returns a hit in that file).

## Out of scope

Anything frontend (task 02). Any change to `cmd_open_dossier`, `BaselineDeriver`,
`recompute_section_staleness`, or the `section_ratification` approval-resolve path — all unmodified
per the spec's Review Notes.
