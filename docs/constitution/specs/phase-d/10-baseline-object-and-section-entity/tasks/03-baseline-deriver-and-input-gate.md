# Task 03: the `BaselineDeriver`, per-section prompts, and the input-gate

**Spec:** [The Baseline Object & the `Section` Entity](../spec-plan.md) — Implementation Plan steps D1–D3
**Governing ADR:** [0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(read in full) — with [ADR 0047](../../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§2 for why the gate has to exist.
**Depends on:** `tasks/01` steps 1–5 (built & verified 2026-08-29) — the table, `upsert_baseline_section`,
`POST /api/baseline/sections`, `agent-cli report-baseline`, the spool.
**Build this before** `tasks/01` step 6 and `tasks/02` — it is the producer both callers need.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → expected **142 passed** (runbook.md, 2026-08-29 after
`tasks/01`). `uv run alembic heads` → confirm the head (`0017_baseline_sections` unless a later
session moved it) and the next free revision for step D2. Any failure after your first edit is yours.

**2. There are no forks.** ADR 0048 closed them:
- The text producer is an **LLM pass in the runtime**, not deterministic template-fill, not any
  existing agent (none emit arc42 prose). ADR 0048 *Rejected alternatives*.
- It is a **thin helper**, not a seventh agent — no `agent_core/agents/registry.py` entry, no
  capability card, not a `ContextBus` stage. ADR 0048 §3.
- The gate is **input-digest**, two layers (runtime GET skip + backend no-op). Not "call the LLM
  every time and hope the text matches". ADR 0048 §2.

**3. Traps specific to this task:**
- **`codebase-map.json` is regenerated on every onboard.** If the slice you feed into the input
  document carries a timestamp, an unstable key order, or an absolute path, the `input_digest` churns
  and the gate never hits. Canonicalise: `json.dumps(doc, sort_keys=True, separators=(",", ":"))`,
  strip any `generated_at`/mtime field, relative paths only. Test it (criterion below).
- **`prompt_version` lives in the prompt file**, read at derive time — not a constant in
  `baseline_deriver.py` (which would drift). A frontmatter `version:` line or a first-line marker.
- **The `LLMClient` seam.** `BaselineDeriver.__init__(self, llm_client: LLMClient)`. Resolve it with
  `load_config(repo_root, agent="baseline_deriver")` at the call site (`tasks/01`/`tasks/02`), never
  inside the helper. No `claude` CLI assumption.
- **Both backends, both `db.py` import lists** for the `input_digest` column + the `upsert` signature
  change — same rule as `tasks/01`.
- **`report-baseline` already exists and is fail-open.** You are adding a *pre-draft* GET check to
  its caller path, and an `input_digest` field to its POST body — not rewriting it. The GET failing
  must fall through to "draft anyway", not abort.

**4. Do not add tests unless a criterion below names it.** Named here: the input-document
determinism test, and the "no LLM call on unchanged re-derivation" test. Run the full suite regardless.

---

## Steps

### D1 — the deriver and the prompts

1. **`agent_core/prompts/baseline/<section>/{system.md,user.md}`** for `01`, `03`, `12`, `11`, `10`.
   Each `system.md` starts with a `prompt_version` marker (frontmatter `version: 1` or a
   `<!-- prompt_version: 1 -->` first line — pick one, parse it). The prompt's job: turn the input
   document (handed in as JSON in the user message) into that arc42 section's prose. Explicit
   instruction: **arc42 narrative only — no pasted source, at most a short illustrative snippet**
   (ADR 0047 §3).

2. **`agent_core/baseline_deriver.py`:**
   - `assemble_input_document(section: str, *, product_understanding, product_rules_text, readme_text,
     codebase_map, change_impact=None, incident_records=None, feature_build_evidence=None) -> dict`
     — builds the per-section dict per the spec's *Functional Behavior* table (01/03/12 from the
     first four args; 11 from `change_impact` + `incident_records`; 10 from `feature_build_evidence`).
     Deterministic, no I/O beyond what's passed in.
   - `canonical_json(doc: dict) -> str` — `json.dumps(sort_keys=True, separators=(",",":"))`.
   - `input_digest(section: str, doc: dict, prompt_version: str) -> str` —
     `"sha256:" + sha256((canonical_json(doc) + "\n" + prompt_version).encode()).hexdigest()`.
   - `class BaselineDeriver` — `__init__(self, llm_client)`, `derive(self, section, doc) -> str`
     loads that section's prompts, calls the client, returns prose. Reuses whatever call shape
     `ChangeImpactAnalysisAgent` uses against `LLMClient`.
   - `PRODUCED_BY = {"01": "baseline-deriver:product-understanding", …, "11":
     "baseline-deriver:change-impact+incident-learning", "10": "baseline-deriver:feature-build"}`.

### D2 — the `input_digest` column and the backend no-op

3. **Migration `00NN`** (next free revision): add `baseline_sections.input_digest` — nullable text,
   no index needed, no backfill. `downgrade()` drops the column. Backend-neutral `op.*`.

4. **`upsert_baseline_section`** (both backends, both `db.py` lists): add keyword `input_digest: str |
   None = None`. New rule, applied **before** the content-hash rule:
   - existing row **and** its stored `input_digest` is non-null **and** equals the incoming
     `input_digest` → **return the row unchanged** (no version bump, no text write, whatever `text`
     was passed).
   - otherwise → the existing behaviour: INSERT `version=1` when absent; `version+1` +
     text/hash/`produced_by`/`input_digest`/`updated_at` when the content hash differs; when the
     content hash matches, still write `input_digest` (+ `updated_at`) but do **not** bump `version`.
   The `status='ratified'` guard from `tasks/02` still applies on top — this step never writes
   `status`.

5. **`POST /api/baseline/sections`** accepts `input_digest` in the body (optional) and passes it
   through. Same PAT dependency. Response unchanged (`{arc42_section, version, status}`).

### D3 — the digest GET and the runtime pre-check

6. **`GET /api/baseline/sections/digest`** — PAT auth (the `POST /api/runs` dependency), query params
   `repo_connection_id` + `arc42_section`, resolve `tenant_id` from the connection (404 if not the
   caller's), return `{input_digest, version}` for the row or `404` if none.

7. **`agent-cli report-baseline` caller path** — the command (or a helper it calls) now takes the
   assembled input document + section, computes `input_digest`, and:
   - GET the stored digest. Match → **skip**: print/return a "cached" result, make **no** LLM call,
     make **no** POST. Non-match or `404` → proceed. GET transport failure → proceed (fail-open).
   - On proceed: caller runs `BaselineDeriver.derive(...)`, then the existing `report-baseline` POST
     with `text` + `input_digest`.
   Keep the spool fail-open exactly as `tasks/01` built it.

---

## Evaluation Criteria

- [ ] `uv run alembic upgrade head` applies the `input_digest` migration on fresh SQLite **and** fresh Postgres; `downgrade -1` drops the column with no residue on both.
- [ ] `db.py` router resolves `upsert_baseline_section` with the new `input_digest` kwarg for both backends.
- [ ] `assemble_input_document("03", …)` called twice on the same inputs → byte-identical `canonical_json` → identical `input_digest` (**test ships here**). Changing one input field → different digest.
- [ ] Bumping a prompt's `prompt_version` changes that section's `input_digest` for unchanged inputs.
- [ ] `upsert_baseline_section(..., input_digest=D)` then again with the **same** `D` and *different* `text` → one row, `version` unchanged, text unchanged (backend no-op verified).
- [ ] `upsert_baseline_section(..., input_digest=D1)` then `input_digest=D2` with changed text → `version == 2`.
- [ ] `GET /api/baseline/sections/digest` without a PAT → `401`; with one, for an existing section → `{input_digest, version}`; for a section with no row → `404`; for another org's connection → `404`.
- [ ] A `BaselineDeriver` built with a **counting stub `LLMClient`**, driven twice over the report-baseline path with an unchanged input document: **exactly one** LLM call total (second run skipped on the digest GET match). Changed input document on the third run → a second LLM call. (**test ships here**.)
- [ ] `report-baseline` path with the digest GET endpoint unreachable → still drafts and POSTs (fail-open), exit `0`.
- [ ] `BaselineDeriver` is **not** in `agent_core/agents/registry.py` and has no capability-card entry (grep).
- [ ] `uv run pytest` — 142 + the 2 named tests, no regressions. Report the real number.
- [ ] A dated entry in `docs/status/phase-d-implementation-log.md` per §2.3.1 (steps D1–D3, criteria + signal, test count before/after, files touched, where `tasks/01` step 6 picks up).
