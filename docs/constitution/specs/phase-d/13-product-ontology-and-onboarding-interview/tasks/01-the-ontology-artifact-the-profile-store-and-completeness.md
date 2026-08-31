# Task 01: The authored ontology artifact, the `product_profile` store, and deterministic completeness

**Spec:** [The product ontology & the onboarding interview](../spec-plan.md) — Implementation Plan step 1 (Planned Scope 1–4)
**Governing ADR:** [0071](../../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) §1, §3, §4, §7
**Status:** built 2026-09-01 — see `docs/status/phase-d-implementation-log.md`
**Depends on:** nothing. **This task contains no LLM call** — build the schema and the store first, so `tasks/02`'s interview has something it cannot deviate from.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → expected **312 passed** (2026-08-31, after P7; higher if
phase-b/29 landed first). `uv run alembic heads` → take the **next free** revision, do not assume a
number.

**2. There are no forks.**
- **The ontology is authored by us**, not generated, not model-proposed (VD1). ADR 0071 § Rejected
  alternatives names both alternatives and why they lose.
- **Coverage is the full product knowledge model** (VD3), including fields nothing reads yet. Do not
  quietly trim it to what a workflow consumes — that is the option that was considered and rejected.
  Record the trimming pressure in the log if you feel it; do not act on it.
- **`product_profile_answers` mirrors `baseline_sections`.** Its column shape is decided by
  [ADR 0047](../../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md);
  copy it rather than designing a second versioned-record shape.

**3. Traps specific to this task:**
- **`agent_monitoring/db.py` re-exports every accessor by name, once per backend.** A store function
  missed in one import list breaks at import time for that backend only, and the suite may exercise
  the other (`A7`).
- **Both backends, one revision.** `db_sqlite.py` **and** `db_postgres.py` get identical signatures;
  a genuine dialect difference branches on `op.get_bind().dialect.name` *inside* the one revision.
- **Completeness is computed, never stored.** A cached column will go stale the first time the artifact
  version bumps (`A8`, VD7, Review Note 3).
- **`field_key` is permanent.** Design keys you can live with; a rename orphans answers (spec §Contracts).
- **A field whose home is `org_runtime_config` is still a field in the artifact** — it is asked, and the
  *answer* is written through in `tasks/02`. Do not omit it from the schema, and do not make the
  profile its authoritative home (Review Note 1).

**4. Do not add tests unless the Evaluation Criteria name them** (`K7`). They name four.

---

## Steps

1. **Author the ontology artifact.** A checked-in structured file (`agent_core/ontology/product_ontology.v1.json`
   or equivalent) with a top-level `version` and `categories[] → fields[]`. Each field:
   `key`, `label`, `question` (plain language, written for a non-technical reader), `type`
   (`string｜enum｜list｜bool｜secret_ref`), `required`, `consumed_by` (a workflow name or the literal
   `none (v1)`), and optional `enum_values`, `help`, `detectable` (whether `tasks/02` may propose it).

   Categories to cover, per VD3 — the full picture, not only what is read today:
   **Repositories & access · Build & test · CI/CD pipelines · Environments · Cloud accounts &
   infrastructure · Data stores · Observability & alerting · Ticketing & planning · Communication
   channels · Team, roles & personas · Product & business context · Compliance & constraints.**
   Fields that already have an authoritative home (cloud provider, secret-store binding, GitHub
   installation id, ADO org/project, repo list) are **included**, and each names that home in a
   `writes_through_to` value.

2. **Loader + validation.** `load_ontology(version=None) -> Ontology` — parses, validates structure,
   asserts `key` uniqueness across the whole artifact, and fails loudly on a malformed file at startup
   rather than at first use. Expose `Ontology.field(key)` and `Ontology.required_fields()`.

3. **Migration: `product_profiles` + `product_profile_answers`.** Columns exactly as the spec's
   §Data Changes. `UNIQUE(product_profile_id, field_key)`. Indexes on `tenant_id` and
   `product_profile_id`. `status` defaults to `'observed'`. `downgrade()` drops indexes then both
   tables. Template: `0017_baseline_sections.py`.

4. **Store functions (both backends, both `db.py` import lists):**
   - `create_product_profile(conn, org_id, *, id, name, ontology_version) -> dict`
   - `upsert_profile_answer(conn, org_id, *, id, product_profile_id, field_key, value, produced_by) -> dict`
     — same versioning rule as `upsert_baseline_section`: hash the normalized value; no row → INSERT
     `version=1`, `status='observed'`; hash differs → `version + 1`, `status` **unchanged**; hash
     identical → no write, return the row.
   - `get_product_profile(conn, org_id, product_profile_id) -> dict | None`
   - `get_profile_answers(conn, org_id, product_profile_id) -> list[dict]`
   - `ratify_profile_answers(conn, org_id, *, product_profile_id, category, ratified_by, against_version)`
     — the **sole** writer of `status='ratified'`, called only from the approvals-resolve path in
     `tasks/02`. `upsert_profile_answer(status=…)` must raise, exactly as
     `upsert_baseline_section` does.
   All take `org_id` as a **required positional**.

5. **Secret-shaped answers are rejected.** A field of type `secret_ref` stores a reference; the write
   path rejects a token-looking value with the same message class as
   `api.py::_validate_binding_reference`. Reuse that validator where the shape matches.

6. **Deterministic completeness.** `compute_completeness(ontology, answers) -> dict` — pure, no DB, no
   model: `{overall, by_category: {…}, missing_required: [field_key, …]}`. `overall` is
   required-answered / required-total. An `"I don't know"` answer state counts as **unanswered** and
   appears in `missing_required`.

7. **Read API.** `GET /api/ontology[?version=]` (any member), `GET /api/orgs/{org_id}/products/{product_id}/profile`,
   `GET /api/orgs/{org_id}/products/{product_id}/profile/completeness` — all org-scoped through the
   existing `_require_org_membership` dependency.

---

## Evaluation Criteria

- [ ] `uv run alembic upgrade head` applies on fresh SQLite **and** fresh Postgres; `downgrade -1`
      reverses with no residue on both.
- [ ] `db.py` router imports resolve for both backends after the new store functions are added.
- [ ] `load_ontology()` succeeds, and every field in the artifact has a non-empty `question`,
      a `type` in the allowed set, and a `consumed_by`. (test ships here)
- [ ] `field_key` values are unique across the whole artifact. (test ships here)
- [ ] `upsert_profile_answer` twice with the same value → one row, `version == 1`; with a changed value
      → `version == 2`, `status` still `'observed'`. (test ships here)
- [ ] `upsert_profile_answer(..., status='ratified')` raises. (test ships here)
- [ ] `compute_completeness` on an empty profile → `overall == 0.0` and `missing_required` equals the
      full required set; on a fully answered profile → `overall == 1.0`, `missing_required == []`.
- [ ] A `secret_ref` field given a token-looking value is rejected with a `422`.
- [ ] `GET /api/ontology` returns the artifact; a non-member gets `403`.
- [ ] `grep -rn "completeness" agent_monitoring/migrations/` returns nothing — completeness is computed,
      not stored.
- [ ] `uv run pytest` ≥ baseline, and the four new tests pass.
