# Spec Plan: Repos in Settings, AI-led understanding on Product

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U3 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Streams:** `deployment` (session A), `agent-context` (sessions B–D), `frontend-ux` (session E)
**Depends on:** U2 ([phase-b/40](../40-the-understanding-journey/spec-plan.md), built 2026-09-15), G4
([phase-d/28](../../phase-d/28-product-scoped-baseline-derivation/spec-plan.md), built 2026-09-15), X1
([phase-b/38](../38-connect-repo-ux-and-docs-reconcile/spec-plan.md)) — the connect flow must keep working unchanged.
**Governing ADRs (read all three in full before any task):**
[0139](../../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) (Settings: declare, connect, read),
[0140](../../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md) (AI-led understanding, v3 must-know facts, skill files, GLM 5.3 Flash),
[0141](../../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) (parts tree; when understanding runs).
Also binding: [0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
[0071](../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) VD7 (completeness is a pure count),
[0119](../../../../decisions/0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md) (class D),
[0132](../../../../decisions/0132-any-reply-the-provider-marks-as-cut-off-raises-at-the-client.md) (cut-off replies raise),
[0135](../../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md),
[0138](../../../../decisions/0138-the-product-page-shows-one-product-vision-link-not-one-per-repo.md) (one vision link — may land in session E).

**Status:** `built` · 2026-09-18 · unit U3 · sessions A–E built 2026-09-16, session F (tasks/06) built
2026-09-18 — ADR 0141 amended 2026-09-18 to widen the parts-tree label vocabulary from four to eight
roles (`backend｜frontend｜database｜deploy｜docs｜tests｜config｜other`), no migration ·
[ADRs 0139](../../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md)/[0140](../../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)/[0141](../../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md), VD1–VD14 · six task files across six named sessions, three migrations (A, B, C).

---

## Why this spec exists

After U2 the Product page asks the v2 questionnaire as 12 categories × 43 rows, including typed repo
URLs and an installation id the connect flow already has; Settings and Product both talk about repos
and neither knows how many there should be; every GitHub push re-runs the costly product derivation.
The user reviewed it on 2026-09-15 (`product-tab-ui-ux-review.md`, then a screenshot) and decided the
three ADRs above. Evidence re-verified 2026-09-15:

| Claim | Signal |
|---|---|
| 24 of 43 v2 fields have `consumed_by: "none…"` | `python3` over `product_ontology.v2.json`: 19 fields name a consumer (listed in ADR 0140 §1) |
| Push re-runs derivation | `cli/jobs.py::cmd_reindex_push` → `api.enqueue_reindex_job` → `onboard-repo`; phase-d/28 VD2 runs `derive_product_sections_from_inputs` at the end of `cmd_onboard_repo`'s DB-direct branch |
| No folder list is stored hosted | `map/04` tables: nothing but `doc_mirror_files` (docs only) carries paths per repo; `block_realizations.path` only after an import |
| Interview loop is capped at 8 turns, fixed-ontology only | `agent_core/onboarding_interview.py` `_MAX_TURNS = 8`; returned `field_key`s validated against the ontology |
| Class D model | `glm-5p3-flash` (ADR 0119); `skill_compiler.py` / `packet_shape_review.py` pin the same slug |
| Latest migration | `0053_product_profiles_ontology_v2.py` → this spec uses `0054`, `0055`, `0056` (re-check the next free number at each session start) |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | `org_runtime_config.expected_repo_count` — nullable `INTEGER`, `CHECK (expected_repo_count >= 1)`, admin-only write through the existing runtime-config route shape; migration `0054`. Both backends (SQLite + Postgres) in the store. |
| **VD2** | "Every declared repo is read" = `count(repo_connections for org) >= expected_repo_count` **and** every connection's `onboarding_state.status == "succeeded"` at least once (`last_reindexed_at` not null). One pure function, server-side, returned on the existing Product journey payload as `repos: {declared, connected, read, all_read}`. The SPA never recomputes it. |
| **VD3** | Removing a repo cascades: `block_realizations` for that `repo_connection_id`, its `parts` items (by `repo_url`), its `product_questions` rows whose `source_repo_ids` is only that repo; cross-repo questions citing it are set `dismissed` with reason `repo removed`. Doc-mirror cascade unchanged. |
| **VD4** | `product_ontology.v3.json` is **exactly** ADR 0140 §1's table: 7 required (`parts`, `cloud_provider`, `deployment_model`, `observability_provider`, `ticketing_system`, `product_name`, `product_description`), 11 optional. `parts` item fields: `repo_url` (string), `path` (string, `""` = whole repo), `role` (enum of the four), `build_command`, `test_command` (strings, optional). Every field carries `consumed_by` naming a real reader. `deployment_model` carries an `option_labels` map (`A` → "Your infrastructure", `B` → "VyomGrid-hosted", `A-prime` → "Hybrid") — the loader validates it. |
| **VD5** | Migration `0055` is data-only: every `product_profiles.ontology_version` → 3; for each stored `repositories` answer, write a `parts` answer with one whole-repo item per entry (`path: ""`, role/build/test copied), `produced_by` preserved. `CURRENT_ONTOLOGY_VERSION = 3`. Drafting (`product_import._product_input_document`) passes only answers whose key is in the profile's version (ADR 0137 §4, kept). |
| **VD6** | Per-category `profile_ratification` approvals are **no longer created**; existing pending ones are left as-is (not deleted, not auto-approved — ADR 0035). The strip's *Confirmed* check uses ADR 0140 §5. `understanding.ts` changes only its inputs, not its four-stage shape. |
| **VD7** | Migration `0056`: `product_questions` (`id` PK · `tenant_id` · `product_id` · `moment` `repo｜cross_repo｜new_repo` · `question` text · `options_json` (2–5 strings) · `fact_key` nullable (a v3 key) · `source_repo_ids_json` · `evidence` text · `status` `open｜answered｜dismissed` · `answer_option` nullable · `answer_text` nullable · `answered_by` nullable · `prompt_version` · `created_at`/`answered_at`) and `product_profiles.last_understood_at` nullable timestamp. Both backends. |
| **VD8** | Answering a question with `fact_key` also writes `product_profile_answers` via the existing `ingest_profile_answer` (so write-through and its admin-only check in `org_runtime_config` keys apply unchanged). "I don't know" → `status answered`, `answer_option = null`, `answer_text = null`, and for a fact posts `unknown: true`. Dismiss is a person's action (`dismissed`, `answered_by` set). |
| **VD9** | Routes: `GET /api/products/{id}/questions?status=open` and `POST /api/products/{id}/questions/{qid}/answer` (`{option?, text?, unknown?, dismiss?}`), `require_org_identity` + CSRF; `POST /api/products/{id}/understand` (admin-only) enqueues `agent-cli understand-product --product-id`. Answered non-fact questions feed `_product_input_document` as a "Clarifications" block (question + answer, answered only). |
| **VD10** | Skill files: `agent_core/prompts/onboarding_interview/skills/{repos-and-parts,how-repos-connect,delivery,cloud,observability,ticketing,product-context,team-tools,data-and-compliance}.md` — nine files, each with `<!-- prompt_version: 1 -->`, sections *What is worth knowing* · *Where evidence usually is* · *Propose without asking when* · *Ask when* · *Good options look like*. The interview loads the files whose topic still has a gap or doubt; `system.md`/`user_template.md` are rewritten to drive the three moments and output strictly: `{"proposals":[{fact_key, value, evidence}], "questions":[{question, options, fact_key?, evidence, source_repo_ids}]}`. |
| **VD11** | Model: agent key `onboarding_interview` in class D, `accounts/fireworks/models/glm-5p3-flash`, `max_tokens` 12000, `_MAX_TURNS` 40. Every call goes through the `LLMClient` protocol (no concrete client). Proposals are always stored as `produced_by: "auto"` (never counted until a person confirms); a question's `fact_key` not in v3 is **dropped with a log line, never stored**; >5 options truncated to 5; <2 options → the question is dropped. |
| **VD12** | `cmd_onboard_repo` takes `--trigger first_read｜reread｜webhook｜new_repo` (default derived: no prior success → `first_read`; else `reread`). `webhook` and `reread` run the read + `onboarding_state` write only. `first_read` runs the per-repo pass; if it makes VD2 `all_read` true for the first time it then runs the cross-repo pass + `derive_product_sections_from_inputs`. A connection created after `all_read` was already true once is `new_repo`: per-repo pass → fits-the-product pass → derivation. `agent-cli understand-product` = cross-repo pass + derivation, no read. Every pass sets `last_understood_at`. |
| **VD13** | Folder report: onboarding writes `onboarding_state.steps.map_built.folders` = list of `{path, depth}` for depth 1–2, max 200, skipping names starting with `.` and `node_modules`, `vendor`, `dist`, `build`, `target`, `__pycache__`, `.venv`. Computed from the checkout, deterministic, no LLM. |
| **VD14** | Product page order: stage strip → **"Your repos"** status line (VD2, links to Settings while not all read) → **"Code changed since we last understood your product"** banner + admin *Re-run understanding* when any `last_reindexed_at > last_understood_at` → **Parts tree** → **Questions for you** (open questions, one card each: sentence, option radio buttons, Other text, I don't know, Dismiss) → Architecture description → Import → one Product vision link (ADR 0138). The profile category panel (`ProductProfilePanel.tsx` rows) and the *Parts of your product* block list are removed from Product; seams list stays. |

## Start here

| Session | Task file | Stream | Migration |
|---|---|---|---|
| **A — Settings: declare, connect, read** | `tasks/01` | `deployment` | **`0054`** `expected_repo_count` |
| **B — v3 must-know facts** | `tasks/02` | `agent-context` | **`0055`** data-only v3 move |
| **C — questions store + AI-led interview** | `tasks/03` | `agent-context` | **`0056`** `product_questions` + `last_understood_at` |
| **D — when understanding runs** | `tasks/04` | `agent-context` | none |
| **E — Product page: tree + questions** | `tasks/05` | `frontend-ux` | none |

Order is A → B → C → D → E (E reads everything before it; A is independent of B–D and may run first or in
parallel queue order). **Test baseline:** `669 passed` (§8). Test runs are owed by the user (the session prompts say so). No new tests unless the
user asks (K7). No commit unless asked (K8), never a branch (N18).

**Session prompts:** one per session, in [unit-catalog.md § U3](../../../../roadmap/unit-catalog.md) — that is the only copy.

---

## Review Notes

1. **Labels never filter reading.** Any diff that passes tree labels into indexing, `scan_root` or
   `build_map` is wrong (ADR 0141 §1).
2. **The AI never confirms.** A proposal is `produced_by: "auto"`; completeness must not count it
   (`loader.py` already skips `auto`). A test-looking "Confirmed" reached with no human answer is the
   regression to look for.
3. **Unknown fact keys from the model are dropped, not stored as free questions with a fake key**
   (VD11) — otherwise the v3 schema silently grows.
4. **A push must not reach the interview or derivation.** Check the `webhook` path end to end, not just
   the flag: `cmd_reindex_push` → job args → `cmd_onboard_repo`.
5. **Write-through admin checks survive.** A member answering a `cloud_provider` question must still get
   the 403 that `ingest_profile_answer` enforces today (U2 tasks/03).
6. **Removing a repo is destructive and warned twice** (on add, on remove) — VD3's cascade must not touch
   other repos' parts or answered cross-repo questions (those are dismissed, not deleted).
7. **No per-category sign-off is created any more, and none is deleted** (VD6).
8. **The connect flow (X1) is untouched** beyond dropping `scan_root` inputs already decided.
