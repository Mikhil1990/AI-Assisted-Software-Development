# Task 01: the correspondence table, edge derivation, and the two read queries

**Spec:** [Correspondence Edges](../spec-plan.md) — the whole Implementation Plan (steps 1–8).
**Governing:** no new ADR. [ADR 0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
§2 (the input document + input-gate this rides), [ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md),
[phase-c/01](../../../phase-c/01-docs-bridge-index/spec-plan.md) (join-table posture).
**Depends on:** unit D1 ([phase-d/10](../../10-baseline-object-and-section-entity/spec-plan.md)) — built & verified. This task edits D1's derivation path and ingest endpoint.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → expected **≈212 passed** (post Track C R6–R10,
2026-08-30; [unit-catalog](../../../../../roadmap/unit-catalog.md)). `uv run alembic heads` → note the
current head (`0023_org_personas` at spec-writing time) and take the next free revision. Any test
failure after your first edit is yours to explain.

**2. There are no forks — the decisions are closed (VD1–VD7 in the spec plan):**
- Edge source is the **input document**, not prose-scanning (VD1). Do not touch
  `docs_bridge.resolve_file_mentions`.
- **File-level** paths only (VD2). No symbol column.
- Computation **folds into** `derive_and_report_baseline_section` (VD3). No new subcommand, no new
  endpoint for ingest, no new spool — the edge list rides the existing baseline report body.
- **API + store only** (VD4). `frontend/src/api.ts` gets type definitions; no component.
- **`structural` spine + `llm` enrichment**, tagged, `llm` filtered to input-document candidate
  files (VD5).
- Edges are **not versioned** (VD6); replaced wholesale per non-no-op re-derivation.
- Read endpoints are **cookie + org-membership** auth (VD7); ingest stays PAT.

**3. Traps specific to this task:**
- **The digest no-op path.** `upsert_baseline_section` returns the existing row unchanged when the
  incoming `input_digest` matches the stored one. In that case the handler must **not** call
  `replace_section_correspondence_edges` — identical input document ⇒ identical edges, and a needless
  rewrite is both churn and (for D3 later) a false change signal. Detect the no-op: compare the
  returned row's `version` / `updated_at`, or have `upsert_baseline_section` return a
  `(row, changed: bool)` tuple — check what `tasks/03` of D1 left it returning before changing the
  signature, and mirror both backends.
- **Sections 11 and 10 have thin file references.** Their input documents carry Change Impact
  narrative and test-run evidence, not a codebase-map slice — `structural_artifacts` for them may be
  a short list or empty, and the `llm` layer carries the weight. That is correct. Do not "fix" it by
  falling back to prose-scanning.
- **`llm` path injection.** A model asked for `realized_by` can return any string. Filter every entry
  to the set of file paths the input document actually contained before storing it. An entry not in
  that set is dropped silently.
- **Best-effort.** `_derive_dossier_baseline_section` already swallows derivation exceptions so a
  dossier still opens. Edge computation lives inside that same try/except reach — an edge bug must
  never fail `cmd_onboard_repo` or `cmd_open_dossier`.
- **Both DB backends, mirrored** (ADR 0007). Every store fn in `db_sqlite.py` has a `db_postgres.py`
  twin with identical SQL semantics, re-exported from `db.py`.

## Steps

### 1 — Table + migration
- `agent_monitoring/migrations/versions/00NN_section_correspondence_edges.py`, `down_revision` =
  current head. `upgrade`: `op.create_table("section_correspondence_edges", …)` per the spec's
  *Data Changes* table; `op.create_index` on `tenant_id` and on `repo_connection_id`; unique
  constraint `(repo_connection_id, arc42_section, artifact_path, source)`. `downgrade`: drop indexes
  then table. Backend-neutral `op.*` only.
- Verify: fresh `init_db` → table present, head is the new revision; `downgrade -1` removes it;
  `upgrade head` restores it. (Model on `0017_baseline_sections`.)

### 2 — Store functions (both backends + `db.py`)
- `replace_section_correspondence_edges(conn, org_id, *, repo_connection_id, arc42_section, edges)` —
  `edges` is `list[tuple[str, str]]` (`(artifact_path, source)`); `DELETE` all rows for
  `(tenant_id, repo_connection_id, arc42_section)` then `INSERT` the new set with fresh ids +
  timestamps. One transaction.
- `get_section_artifacts(conn, org_id, repo_connection_id, arc42_section) -> list[dict]` — `[{artifact_path, source}]`, ordered by `source, artifact_path`.
- `get_artifact_sections(conn, org_id, repo_connection_id, artifact_path) -> list[dict]` — `[{arc42_section, source}]`, ordered by `arc42_section, source`.
- Re-export all three from `db.py` in **both** backend blocks.

### 3 — `structural_artifacts` producer
- In `agent_core/baseline_deriver.py`, add `structural_artifacts(section, **kwargs) -> list[str]`
  taking the **same kwargs** `assemble_input_document` takes. It returns repo-relative file paths
  pulled from the same structures `assemble_input_document` already reads:
  - 01/03/12: `codebase_map` entity `file`s, endpoint `handler_file`s, and (03) dependency edge
    `to_file`s where present; plus any file named in `product_understanding` if that dict carries
    one.
  - 11: files named in the Change Impact `report` structure (`impacted_files` / equivalent) and any
    `IncidentRecord.files`.
  - 10: files in the Feature Build evidence (`changed_files` / test target paths) if present.
  - Dedupe, sort, drop `""`. Deterministic — no set iteration order leaking.
- Unit test: same kwargs → identical list twice.

### 4 — `BaselineDeriver.derive` returns text + `realized_by`
- New `@dataclass DerivedSection: text: str; realized_by: list[str]`.
- `derive` now instructs the model (via the prompt) to return a JSON object
  `{"prose": "...", "realized_by": ["path", ...]}`. Parse it: on success →
  `DerivedSection(prose, realized_by)`; on any `json`/shape failure → `DerivedSection(text=<raw
  response>, realized_by=[])`. Log the fallback at `warning`.
- `agent_core/prompts/baseline/{01,03,12,11,10}/system.md`: add the output-format instruction and a
  line that `realized_by` must be chosen **only** from the file list in the input document. **Bump
  the `<!-- prompt_version: N -->` marker** in each (deliberate re-derivation — ADR 0048 §2).
- Update every `derive` caller for the new return type (`derive_and_report_baseline_section`, any
  test).
- Tests: well-formed JSON parses; malformed JSON → fallback, no raise; `realized_by` with a
  non-candidate path is still returned by `derive` (filtering happens in step 5, not here).

### 5 — Assemble edges in `derive_and_report_baseline_section`
- After `derive`, build:
  - `structural = [(p, "structural") for p in structural_artifacts(section, **input_kwargs)]`
  - `candidates = set(structural_artifacts(...)) | <file paths present in the input document>`
    (compute the input-document file set once; it is the authoritative candidate list)
  - `llm = [(p, "llm") for p in derived.realized_by if p in candidates and (p, "structural") not in structural]`
  - `correspondence = structural + llm`
- Pass `correspondence` into the report body builder. Both call sites
  (`_derive_onboarding_baseline_sections`, `_derive_dossier_baseline_section`) keep their signatures.
- Keep it inside the existing best-effort wrapper.

### 6 — Ingest
- `agent_core/hosted_client.py::post_baseline_section` + the spool record: add `correspondence` to
  the body (optional; older spooled records without it are fine).
- `agent_monitoring/api.py::api_ingest_baseline_section`: after `db.upsert_baseline_section`, if the
  upsert **changed** the row (not an input-digest no-op — see Trap 3), call
  `db.replace_section_correspondence_edges(conn, identity.org_id, repo_connection_id=…,
  arc42_section=…, edges=[(e["artifact_path"], e["source"]) for e in body.correspondence or []])`.
  Unknown `source` values → reject the request `422` (only `structural`/`llm`).
- Verify with a `TestClient` script: POST with `correspondence` → rows in the table; re-POST with a
  matching `input_digest` → row count unchanged, no rewrite (check `updated_at`).

### 7 — Read endpoints
- `GET /api/orgs/{org_id}/repos/{repo_id}/baseline/{arc42_section}/artifacts` — cookie auth + org
  membership (copy the guard from `api_get_repo_baseline_section`); `404` when the section has no
  `baseline_sections` row; else `db.get_section_artifacts(...)`.
- `GET /api/orgs/{org_id}/repos/{repo_id}/correspondence?artifact_path=<path>` — same guard;
  `db.get_artifact_sections(...)`; `[]` + `200` when the path matches nothing; `422` when
  `artifact_path` is missing.
- `frontend/src/api.ts`: add `CorrespondenceEdge` / response types + two fetchers. **No component.**
- `tsc --noEmit` clean.

### 8 — Close the loop
- `map/04-data-contracts.md`: the `section_correspondence_edges` contract row.
- `map/05-surface-map.md`: the two `GET` routes + the extended `POST /api/baseline/sections` body.
- `map/02-module-graph.md`: `agent_core/baseline_deriver.py` → (via `cli` → `hosted_client` →
  `api` →) `agent_monitoring/db*` `section_correspondence_edges`.
- `docs/status/phase-d-implementation-log.md`: dated entry — steps done, per-criterion evidence
  (command + output), pytest before/after, files touched, Postgres/live-model caveats.
- `docs/status/agent-context.md`: dated entry — what shipped, **next session = D3 (`phase-d/12`) Mode
  B**, and the exact pytest baseline it inherits.
- Flip the spec-plan `**Status:**` line to `built` · `<date>` · unit D2 · tests `<N>` and let the
  Stop hook regenerate the derived views. **Do not hand-edit** `specs/README.md` / `unit-catalog.md`.

## Evaluation Criteria (measurable)

1. `uv run alembic upgrade head && uv run alembic downgrade -1 && uv run alembic upgrade head` — clean, exit 0, table absent then present (SQLite).
2. `structural_artifacts("03", **kw)` called twice on fixed inputs → **byte-identical** list.
3. `TestClient`: `POST /api/baseline/sections` with `correspondence=[{path:"a.py",source:"structural"},{path:"b.py",source:"llm"}]` → `SELECT count(*) FROM section_correspondence_edges WHERE arc42_section=…` = **2**; both `source` values present.
4. Re-`POST` the identical body (same `input_digest`) → row count still **2**, `updated_at` unchanged on all rows (no-op path took).
5. `POST` with a changed `input_digest` and `correspondence` dropping `b.py`, adding `c.py` → table for that section is exactly `{a.py, c.py}` — **replaced, not merged**.
6. `GET /api/orgs/{o}/repos/{r}/baseline/03/artifacts` → JSON list matching `SELECT … ORDER BY source, artifact_path`; a second call with a stopwatch/spy confirms **no `codebase-map.json` file open** in the request.
7. `GET /api/orgs/{o}/repos/{r}/correspondence?artifact_path=a.py` → contains `{"arc42_section":"03","source":"structural"}`. Missing param → `422`. Unknown path → `200 []`.
8. `BaselineDeriver.derive` with a stub client returning `"not json at all"` → `DerivedSection(text="not json at all", realized_by=[])`, no exception.
9. In `derive_and_report_baseline_section`, a `realized_by` entry `"/etc/passwd"` (not a candidate) is **absent** from the reported `correspondence`.
10. `POST /api/baseline/sections` with `correspondence=[{path:"x",source:"guess"}]` → `422`.
11. `uv run pytest` → ≥ baseline, new tests green. Real number reported in the log.
12. `map/04`, `map/05`, `map/02` updated; `tsc --noEmit` clean; implementation-log + agent-context entries dated.
