# Spec Plan: Whole-repo audit — critical promises only

**Status:** `built` · 2026-09-19 · unit U7 · tasks/01 and tasks/02 built 2026-09-19; no migration
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U7 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context`
**Depends on:** the existing audit (`agent_core/audit.py`, `agent_core/agents/audit.py`, `agent_core/cli/audit.py`), the per-run clone helper (`agent_core/cli/_clone.py::per_run_checkout`, built by R19 tasks/05), and the `audit_reports` table (migration `0013`, extended by `0030`).
**Governing ADR:** [0171](../../../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)
(read in full before any task). Also binding: [0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md),
[0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
[0122](../../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md),
[0160](../../../../decisions/0160-every-high-or-max-reasoning-effort-agent-gets-a-32000-token-ceiling-and-no-agent-runs-at-max.md),
[0163](../../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md),
[0166](../../../../decisions/0166-turning-an-agent-on-or-off-is-org-configuration-so-it-is-admin-only.md).

---

## Why this spec exists

The work is spec-driven — ADRs, specs, `product-rules.md` and the baseline sections say what must be
true — and nothing checks the code against them. Today's audit checks one graph-structural thing
(keystone degree ≥ 8, capped at 20) and narrates it; hosted, the command also reads the worker's own
filesystem instead of the customer's clone (workflow doc 01 row 4.8). This spec replaces the
one-check audit with a **whole-repo critical-promise audit**: one admin-initiated run reads the
product brain, extracts checkable promises from its stored documents, answers "does the code keep
it?" deterministically, and reports at most 10 broken promises — each with evidence, ranked, opened
by a limits line. A human reads the report and raises work requests **by hand**. No trigger, no
schedule, no auto-created work request, nothing queued or fired by the report.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| 1 | ~~How promises are extracted: patterns vs bounded LLM pass; document scope; superseded ADRs~~ | closed — ADR 0171 §2, VD1, VD2 |
| 2 | ~~How "does the code keep it?" is answered per promise type; unchecked promises~~ | closed — ADR 0171 §3, VD3 |
| 3 | ~~Exposure risks in v1~~ | closed — ADR 0171 §1 (user, 2026-09-19: **out of v1**) |
| 4 | ~~Report shape, citation format, cap, ranking, delta~~ | closed — backlog Q2.4 + VD4, VD5 |
| 5 | ~~Reasoning effort, token ceiling, truncation~~ | closed — ADR 0171 Consequences, VD6 |
| 6 | ~~Report `kind` and repeat-run storage~~ | closed — VD5 |
| 7 | ~~Who runs and reads it; the Agents-page switch~~ | closed — ADR 0171 §8, VD7 |
| 8 | ~~Sizing and session split~~ | closed — VD8 (user, 2026-09-19: two sessions) |

**No open rows.**

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **Promise extraction is a bounded, extract-only LLM pass cached by document content hash.** Inputs: ADRs whose `**Status:**` line reads Accepted (parsed — superseded excluded deterministically), spec-plan Verified Decisions tables, `product-rules.md`, and the drafted baseline sections (`BASELINE_SECTIONS`: 01, 03, 05, 10, 11, 12). The pass may only output promises that each name (a) their source document path and (b) a checkable claim phrased as a route / table / guard / "never"–"always" rule / env var; any other output is dropped in code. The extracted promise list is cached keyed on the hash of the document set, exactly as a baseline section's `input_digest` is; documents unchanged → no new extraction call → identical candidates. |
| **VD2** | **The audit agent keys stay cheap.** Two LLM calls, both on the low-effort narration class (`glm-5p3-flash`, `reasoning_effort: low` — class B in `config/local.json`): a new `audit_promises` key for extraction and the existing `audit` key for narration. Each gets an explicit `max_tokens` ceiling (8000, the measured class-D ceiling) — no inherited default — and a truncated/empty reply **raises** (ADR 0122), it never degrades to a partial report. |
| **VD3** | **Deterministic checkers per promise type, in the per-run checkout.** Route promise → present in `codebase-map.json`'s endpoints; table promise → present in the checkout's migration files; guard / never-always / env-var promise → matched against the checkout's files. Each checker returns keep/break plus the anchor. A promise with no applicable checker is recorded as **unchecked** and appears only in the limits line. The deterministic results (candidate set + per-promise verdict) are hashed into `fingerprint` — same candidates and verdicts → same fingerprint, run to run. |
| **VD4** | **Evidence rule enforced in code.** A finding carries `document` (path + section or line) and `code_anchor` (file path, endpoint or migration); before the report is written, code resolves both against the brain and the checkout and **drops any finding that fails to resolve**. Cap 10 findings (candidate set ≤ 20), ranked by the narration call, each with a one-line "why it is critical". The report's first line is the **limits line**: which of the six drafted baseline sections are empty and which promises were unchecked. |
| **VD5** | **Storage: existing table, new kind, no migration.** One `audit_reports` row per run with `kind="critical_promises"`, the fingerprint over deterministic results only, and the delta diffed against the previous row of the same kind (new / still broken / resolved lead-in, as today's `_format_audit_delta` does). `create_audit_report` / `get_latest_audit_report` already exist on both backends. `repo_connection_id` (migration 0030) names which clone was read. |
| **VD6** | **Reads the customer clone through `per_run_checkout`, never `/app`.** The hosted run resolves the product's repo connections and reads only inside the yielded temp checkout; the CLI path keeps `--repo-path` for local use. This is row 4.8's fix for the audit command only. |
| **VD7** | **Surfaces.** `POST /api/orgs/{org_id}/products/{product_id}/audit` (admin-gated via `_require_org_admin`) enqueues a hosted job the way `enqueue_reindex_job` does — never through `ALLOWED_HTTP_JOB_ACTIONS`; `GET …/audit/reports/{id}` returns the report; the Product page gets the **Run audit** button (admin-only; members see state in words, ADR 0166 §2 pattern), a report screen renders it (and Home's "what was found" links it, ADR 0163), and a `?format=markdown` download serves the human who takes findings into work requests by hand. Any org member may read; only admins run. |
| **VD8** | **Two grouped sessions, `tasks/01` → `tasks/02`, no migration.** Session 1 = promise extraction + deterministic checkers + evidence rule + per-run clone + CLI/storage (task 01). Session 2 = hosted-job route + report route + Product-page button + report screen + markdown download (task 02). Each task's Evaluation Criteria are verified in full before the next starts. |
| **VD9** | **Documents come from the stored doc mirror** (user, 2026-09-19). The ADRs, spec-plan Verified Decisions and `product-rules.md` are read from `doc_mirror_files` (`get_doc_mirror_files`) for the run's repo connection — the brain's verbatim copy from the last repo read — and baseline text from `baseline_sections`. Code is still read only from the `per_run_checkout` yield (VD6). A local `--repo-path` run, which has no mirror, reads the same document scope from that path's own files. |
| **VD10** | **The promise cache lives in `wiki_pages`** (user, 2026-09-19): one org row, `scope="audit"`, `page_key="critical_promises"`, `origin="compiled"`, `body_md` = the extracted promise list as JSON, `input_digest` = hash of the document set plus the extraction prompt's `prompt_version`. No new table. `tasks/02` must hide `scope="audit"` from `GET /api/wiki` so the cache row never shows as a wiki page. |

## Out of scope — stop and say so if a diff reaches these

- Any exposure-risk check (secrets, unauthenticated routes, tenant scoping, CORS) — own future unit, own ADR.
- A trigger, schedule, or scheduler wiring (phase-4/03 stays as it is); anything that queues a work request from the report.
- The other three row-4.8 commands (`infra-audit`, `pipeline-audit`, `sre-digest`).
- Ontology/deployment questions (backlog item 3), the `cloud_change` gate (backlog item 1), sections 02/04/06/07/08/09 drafting agents.
- Any migration, in any session. `audit_reports` needs nothing.

## Review Notes — the regressions a naive reading passes

1. **The extraction pass must never judge or rank.** A promise that survives it names document + claim; code, not the prompt, drops the rest. An extraction output without both is a bug, not a finding.
2. **Cache keyed on document-set content hash.** Re-running with unchanged documents must not fire an extraction call; a changed ADR/spec/section must. A per-run LLM extraction breaks the fingerprint promise.
3. **A truncated LLM reply raises.** An empty `content` with `finish_reason=length` (ADR 0122's exact failure) must surface as a failed run, never an empty report or a silently shorter one.
4. **The hosted run must not read the worker's filesystem.** Every file the checkers touch lives under the `per_run_checkout` yield; a path outside it is the row-4.8 defect reappearing.
5. **Findings with unresolvable citations never appear** — including the narration call's output. Dropping happens in code before storage.
6. **Unchecked promises and empty sections go in the limits line, not the findings list** — the cap of 10 counts findings only.
7. **The run route is admin-gated and the job is enqueued like `enqueue_reindex_job`** — a member 403, and no new entry in `ALLOWED_HTTP_JOB_ACTIONS`.
8. **The delta keys on `kind="critical_promises"`** — it must not pick up a `compliance`/`infra`/`pipeline`/`reliability` row, and the old keystone check's rows must be untouched.
9. **Both DB backends** — only `monitoring_db` store functions; no backend-specific SQL.
10. **No tests added** (K7) — verification is via the existing suite plus named commands in the task files.

## Start here

**One grouped session at a time: `tasks/01` → `tasks/02`** (the spec names the group; no migration, so the one-migration limit holds trivially).

| Session | Task | Stream | Delivers |
|---|---|---|---|
| 1 | [tasks/01](tasks/01-promise-extraction-and-checkers.md) | `agent-context` | extraction (cached) + checkers + evidence rule + per-run clone + CLI/storage |
| 2 | [tasks/02](tasks/02-run-route-and-report-screen.md) | `agent-context` | hosted-job run route + report route + button + screen + markdown download |
