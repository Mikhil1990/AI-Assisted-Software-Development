# Task 01: `baseline_sections` table, the ingest path, and onboarding derivation of 01/03/12

**Spec:** [The Baseline Object & the `Section` Entity](../spec-plan.md) — Implementation Plan steps 1–5 + step 6a
**Governing ADRs:** [0047](../../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(the object) · [0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(step 6a — the deriver).
**Status:** **steps 1–5 built & verified 2026-08-29**, **step 6a built & verified 2026-08-29** (see
the phase-d implementation log). **This task is complete.** Next is `tasks/02`.
**Depends on:** `tasks/03` (the `BaselineDeriver`, the input-gate, `GET /api/baseline/sections/digest`)
must be built and verified first. This task does **not** touch `approvals`, ratification, the read
API, or the SPA — that is `tasks/02`.

## ⚠️ Before you start — address these first

**0. Steps 1–5 are built (2026-08-29). Only step 6a is left, and it needs `tasks/03` done first.**
Everything below about the migration, the hash helper, the store fns, the ingest endpoint and
`report-baseline` is a record of what shipped — read it for context, do not re-implement it.

**1. Record the baseline.** `uv run pytest` → **142 passed** (2026-08-29, after `tasks/01` steps 1–5
and, if built, `tasks/03`). `uv run alembic heads` → confirm the current head. Any test failure after
your first edit is yours.

**2. There are no forks.** Where a step reads like a choice, the alternative is named and rejected in
[ADR 0047](../../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
*Rejected alternatives*. In particular:
- The version bump is **a content-hash check and nothing else** — no "is this material?" branch,
  LLM or heuristic (ADR 0047 §2).
- **Do not** build a second spooling mechanism — extend phase-b/13's `~/.agent-platform/spool/`.
- **Do not** add placeholder rows for sections without an agent (ADR 0047 §4).

**3. Traps specific to this task:**
- **`agent_monitoring/db.py` re-exports every accessor by name, once per backend** (see it near the
  top). A new store function that is missed in one import list breaks at import time for that backend
  only, and the tests may exercise the other.
- **Both backends.** `db_sqlite.py` **and** `db_postgres.py` get the same store functions with the
  same signatures. Migration `0017` uses backend-neutral `op.*`; a genuine dialect difference branches
  on `op.get_bind().dialect.name` **inside the one revision**, never a second revision.
- **`DOSSIER_SECTIONS = ("01","03","12","11","10")`** already exists in `db_sqlite.py` (~line 971).
  Reuse it (or a clearly-named alias) — do not define a second section-set constant.
- **Text normalization must be deterministic.** If `normalize()` is not stable, the hash churns on
  every re-derivation and generates noise for unit D3 later. Pin it and test it in this task.

**4. Do not add tests unless the spec's Success Criteria name them.** This task's criteria name two
(the hash rule, the normalization stability) — those ship here. Run the full existing suite regardless.

---

## Steps

1. **Migration `0017`: `baseline_sections`.** Columns exactly as the spec's § Data Changes table.
   `UNIQUE(repo_connection_id, arc42_section)`. Indexes on `tenant_id` and `repo_connection_id`.
   `status` defaults to `'observed'`. `downgrade()` drops the two indexes then the table. Template:
   `0007_dossier_persona_gates.py`.

2. **Normalization + hash helper.** A pure function `normalize_section_text(str) -> str` (collapse
   trailing whitespace, single trailing newline, strip any agent-run boilerplate the drafting agents
   prepend) and `section_content_hash(str) -> str` = `"sha256:" + sha256(normalize(...)).hexdigest()`.
   Put it where both backends and the API can import it (`agent_monitoring/`, not a backend module).

3. **Store functions (both backends, both `db.py` import lists):**
   - `upsert_baseline_section(conn, *, id, tenant_id, repo_connection_id, arc42_section, text, produced_by) -> dict`
     — computes the hash; **no existing row** → INSERT `version=1`, `status='observed'`;
     **existing row, hash differs** → `version = version + 1`, update `text`/`content_hash`/`produced_by`/`updated_at`,
     `status` **unchanged** (a re-derivation never changes ratification state — that is D3's concern,
     and D1 does nothing);
     **existing row, hash identical** → no write, return the row.
   - `get_baseline_sections(conn, org_id, repo_connection_id) -> list[dict]`
   - `get_baseline_section(conn, org_id, repo_connection_id, arc42_section) -> dict | None`
   All take `org_id` as a **required positional** (the D10 rule from phase-d/01 — no
   `Optional[str] = None`).

4. **`POST /api/baseline/sections` ingest.** PAT-authenticated via the same dependency
   `POST /api/runs` (phase-b/13) uses. Body `{repo_connection_id, arc42_section, text, produced_by}`;
   resolve `tenant_id` from the connection; call `upsert_baseline_section`. Idempotent — the same body
   twice yields one row, unchanged `version`. Returns the row `{arc42_section, version, status}`.

5. **`agent-cli report-baseline`.** Sibling of `agent-cli report-run`. Reads
   `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT`; both unset ⇒ spool silently. Fail-open: a
   network/auth failure appends to `~/.agent-platform/spool/baseline.jsonl` (or a `type` field in the
   existing `runs.jsonl` flush — pick whichever is the smaller change to phase-b/13's flusher) and the
   caller still exits `0`. `--flush-only` flushes the spool without a new section.

6a. **New onboarding step (needs `tasks/03`).** In `cmd_onboard_repo` / `RepoOnboarder.run`, after
   indexing and the product-rules step, add a `derive_baseline` step reported through the existing
   `on_progress` callback:
   - **Load LLM config** (`load_config(clone_dir, agent="baseline_deriver")`). **No credentials →
     the step fails and onboarding fails (exit 1)**, `on_progress("derive_baseline", "error", …)`,
     matching `cmd_open_dossier`'s section-11 hard-fail. This is a deliberate new dependency —
     onboarding is LLM-free today (Verified Decision D11, ADR 0048 §4).
   - Run `ProductUnderstandingAgent` (deterministic) against the clone; read `product-rules.md`,
     `README`, `codebase-map.json`.
   - For each of sections **01, 03, 12**: `assemble_input_document(section, …)` →
     `agent-cli report-baseline` path (which does the digest-GET skip check, then
     `BaselineDeriver.derive`, then the POST with `input_digest`) — all from `tasks/03`.
   - Standalone CLI use with no `--org-id`/`--connection-id` skips this step, same as the existing
     persistence skip (nothing to scope the baseline to).

---

## Evaluation Criteria

- [ ] `uv run alembic upgrade head` applies `0017` on a fresh SQLite **and** a fresh Postgres; `uv run alembic downgrade -1` reverses it with no residue on both.
- [ ] `db.py` router imports resolve for both backends after the new store functions are added.
- [ ] `section_content_hash(t) == section_content_hash(t + "\n\n")` and `== section_content_hash("  " + t)` — normalization is stable (test ships here).
- [ ] `section_content_hash(t) != section_content_hash(t + " and one more risk")` — a real change is detected (test ships here).
- [ ] Calling `upsert_baseline_section` twice with identical text → one row, `version == 1`, one INSERT.
- [ ] Calling it again with changed text → `version == 2`, `status` still `'observed'`.
- [ ] `POST /api/baseline/sections` without a valid PAT → `401`. With one → row created; same body again → `version` unchanged.
- [x] `agent-cli onboard-repo --org-id … --connection-id …` with **no LLM credentials configured** → onboarding exits non-zero, `onboarding_state` shows `derive_baseline: error`, **no** baseline rows. (scratch e2e PASS 4, 2026-08-29)
- [x] After `agent-cli onboard-repo --org-id … --connection-id …` **with** a model, against a small test repo: the DB has exactly **3** `baseline_sections` rows — `01`, `03`, `12` — all `status='observed'`, `version=1`, `ratified_against_version` NULL, `input_digest` non-null. (PASS 1)
- [x] Re-running that onboard with no repo change: still 3 rows, all `version=1`, and a counting stub `LLMClient` records **zero** new calls (digest GET matched — `tasks/03` gate). (PASS 2)
- [x] `agent-cli report-baseline` with `AGENT_PLATFORM_API_URL` unset writes `baseline.jsonl` and exits `0`; with a bad URL set, same (fail-open). (verified in `tasks/03`, unchanged)
- [x] Standalone `agent-cli onboard-repo` (no org) still works and writes no baseline rows (derive step skipped, not failed). (PASS 5)
- [x] Removing the `org_id` argument from any `get_baseline_section(s)` call site raises `TypeError`. (PASS 6)
- [x] `uv run pytest` — 144 passed before and after step 6a (no new committed tests — none named for 6a; K7), no regressions.
- [x] A dated entry appended to `docs/status/phase-d-implementation-log.md` per spec § 2.3.1.

**Note on the "section 03 only bumps" criterion (spec Success Criteria):** verified at the mechanism
level — the input document and digest are per-section, and PASS 2 shows an unchanged re-onboard bumps
nothing. PASS 3 changed the README, which legitimately feeds 01/03/12, so all three re-drafted; a
change scoped to only section 03's `dependencies` field would bump only 03. Not separately exercised.
