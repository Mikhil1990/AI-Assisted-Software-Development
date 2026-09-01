# Task 02: `RepoOnboarder` discovery wiring and the read API

**Spec:** [The documentation mirror](../spec-plan.md) — Implementation Plan steps 7–9
**Governing ADR:** [0075](../../../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
**Status:** Built and verified 2026-09-01 — see the phase-d implementation log.
**Depends on:** `tasks/01` (table, store, ingest endpoint, `report-docs-mirror`) — built 2026-09-01.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` before your first edit; compare against the count
`tasks/01`'s implementation-log entry recorded.

**2. There are no forks.**
- **Discovery stays inside recognized documentation roots.** `docs_bridge.DEFAULT_DOC_ROOTS +
  (top-level README*/CONTRIBUTING*/CHANGELOG*, any docs/ directory)` — do not read arbitrary source
  files "since they're already in the clone." That reopens the exact boundary ADR 0075 drew.
- **No consent/disclosure UI copy.** ADR 0075 Decision 6 named that as a separate, dated revisit
  trigger (before unit X1) — not this task.
- **No new reader.** Do not wire the mirror into `BaselineDeriver`, Product Understanding, or any
  drafting agent — nothing downstream depends on the mirror existing yet, by design (separability).

**3. Traps specific to this task:**
- **The discovery step runs on the already-materialized clone/checkout**, the same one
  `_build_docs_bridge` already reads, before `RepoOnboarder.run`'s `finally` deletes it — do not
  re-clone. Hang the new step off `RepoOnboarder._finish` (sibling of `derive_baseline`) or inside
  `materialize` if the sandboxed hosted path (unit X3, ADR 0070 §5) needs it to run inside the sandbox
  — check which span needs LLM-free/no-LLM-credential access; unlike `derive_baseline`, this step
  needs **no** LLM credentials, so it can run inside the sandboxed span same as `_build_docs_bridge`.
- **A file-size ceiling is required** — name a concrete number (e.g. skip a single file over a fixed
  size rather than blowing up the batch payload) and make it an Evaluation Criterion, not an
  afterthought.
- **Extension allowlist**, not a directory-only filter — a binary file dropped under `docs/` (an
  image, a PDF) must not be read as text.

---

## Steps

1. **Discovery function** in `agent_core/agents/onboarding.py` or a new small module: walk the
   qualifying roots, filter by extension allowlist (`.md`, `.mdx`, `.txt`, `.rst`), skip files over
   the size ceiling, return `[{"path": repo-relative str, "text": str}, ...]`.
2. **Wire into `RepoOnboarder`**: a new step (e.g. `"mirror_docs"`) reported through the existing
   `on_progress` callback, calling the discovery function then `agent-cli report-docs-mirror`
   (in-process call or subprocess, matching how `derive_baseline` is already threaded through) when
   org/connection scope is present; standalone CLI use (no org) skips it, same as `derive_baseline`
   and the existing persistence skip.
3. **`GET /api/orgs/{id}/repos/{repo_id}/docs-mirror`** — list view (`file_path`, `version`,
   `content_hash`, `updated_at`, no `text`).
4. **`GET /api/orgs/{id}/repos/{repo_id}/docs-mirror/{file_path:path}`** — one file including `text`.
5. **Close the loop**: `docs/status/phase-d-implementation-log.md` dated entry; update
   `docs/constitution/product/map/04-data-contracts.md` (the `doc_mirror_files` contract) and
   `05-surface-map.md` (the new routes); flip this spec's Status line to `built`.

## Evaluation Criteria

- [x] Onboarding a small test repo with a `docs/` directory and a top-level `README.md` → `GET
  …/docs-mirror` returns exactly the qualifying files, each `version == 1`. (verified via a scratch
  harness — `discover_doc_mirror_files` + the ingest + `GET` routes against a synthetic repo)
- [x] A binary file dropped under `docs/` is **not** present in the mirror after onboarding.
- [x] A file over the named size ceiling (1 MiB, `DOC_MIRROR_MAX_FILE_BYTES`) is **not** present;
  discovery still returns the rest (`stats["skipped_oversize"] == 1`).
- [x] Editing a mirrored file's content and re-reporting → that file's `version == 2`, others unchanged.
- [x] Deleting a mirrored file and re-reporting → it is absent from `GET …/docs-mirror` afterward
  (full-set reconciliation through `replace_doc_mirror_files`).
- [x] Standalone `agent-cli onboard-repo` (no org) writes no mirror rows — `report_docs_mirror` stays
  `None` unless `org_id and connection_id`, same guard as `derive_baseline`.
- [x] `GET …/docs-mirror/{file_path}` returns the current `text` for one file; a bad path → `404`.
- [x] `uv run pytest` — 364 passed, no regressions, no new tests (K7).
- [x] `map/04-data-contracts.md` and `05-surface-map.md` updated; implementation-log entry appended;
  spec Status line flipped to `built`.
