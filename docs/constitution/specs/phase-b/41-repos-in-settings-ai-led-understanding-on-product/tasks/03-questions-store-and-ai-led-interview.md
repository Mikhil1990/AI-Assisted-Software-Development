# U3 · tasks/03 — Questions store, skill files, and the AI-led interview

**Session C.** Stream `agent-context`. One migration (`0056`).

## ⚠️ Before you start

- Read ADR 0140 §2–§4, the spec's VD7–VD11 and Review Notes 2, 3 and 5.
- **Closed:** GLM 5.3 Flash, class D, `max_tokens` 12000, 40 turns — generous on purpose, do not tighten.
  Skill files are prompt markdown, **not** ADR 0112 compiled skills and not plugin skills. The model
  proposes (`auto`) and asks; it never confirms and never invents a fact key. Questions are stored, not
  streamed.
- Read before editing: `agent_core/onboarding_interview.py` (whole file — it is being rewritten),
  `agent_core/prompts/onboarding_interview/{system,user_template}.md`, `agent_core/cli_config.py` model
  table (class D rows), `agent_monitoring/_helpers.py::ingest_profile_answer`,
  `product_import._product_input_document`, the store seam in `agent_monitoring/db.py`, and how
  `baseline_deriver.py` separates the network-free helper from the reporting glue (mirror it).

## Steps

1. Migration `0056_product_questions.py` per VD7 (table + `product_profiles.last_understood_at`), both
   backends; store functions `create_product_questions`, `list_product_questions(status)`,
   `answer_product_question`, `dismiss_product_questions_for_repo` (wire the call site tasks/01 left).
2. Routes per VD9 (`GET …/questions`, `POST …/questions/{qid}/answer`, admin-only `POST …/understand`
   returning the enqueued job id — the job's command is built in tasks/04; until then the route 501s with
   a plain message, **not** a silent no-op). Answer with `fact_key` goes through `ingest_profile_answer`
   (VD8) so the member 403 on write-through keys is unchanged.
3. Author the nine skill files (VD10) — real guidance, each ≤ ~80 lines, grounded in what this platform
   actually reads (e.g. `cloud.md` names the three providers and `deployment_model`'s meaning in plain words;
   `delivery.md` names where CI config lives: `.github/workflows`, `azure-pipelines.yml`, `.gitlab-ci.yml`, …).
4. Rewrite `system.md` / `user_template.md` for the strict output of VD10; bump their `prompt_version`.
5. Rewrite `onboarding_interview.py` as three entry points sharing one loop:
   `run_repo_pass(repo_evidence)`, `run_cross_repo_pass(product_evidence)`, `run_fit_pass(new_repo_evidence, product_knowledge)`.
   Evidence = `detect_answers` output, README(s), top-level config file names, the VD13 folder list, and
   (cross/fit) the stored answers, answered questions, blocks, seams and drafted section text. Loads only
   skill files whose topic has a gap. Applies VD11's guards. Returns proposals + questions; the caller stores
   them and sets `last_understood_at`. Network-free: an `LLMClient` in, data out.
6. Register agent key `onboarding_interview` in class D (`cli_config.py`), `max_tokens` 12000.
7. `_product_input_document`: add the "Clarifications" block from answered non-fact questions (VD9).
8. `understanding.ts` input from tasks/02 step 6: open-question count now comes from the journey payload.
9. Reconcile: `map/04` (`product_questions`, `last_understood_at`), `map/05` (three routes), `map/02` if a new
   module edge appears, `docs/architecture/blocks/` onboarding page, ADR 0069 class table is **not** edited
   (append a line to the log noting the new class D key instead — ADRs are append-only).

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Migration both ways, both backends' DDL | upgrade/downgrade/upgrade exit 0; `.schema product_questions` matches VD7 column list |
| 2 | Nine skill files, versioned | `ls agent_core/prompts/onboarding_interview/skills/*.md \| wc -l` → 9; `grep -L "prompt_version" …/skills/*.md` → no output |
| 3 | Guards hold | one-off script with a stub `LLMClient` returning: a question with `fact_key: "persona_owners"`, one with 7 options, one with 1 option → stored rows: 0 / 1 (5 options) / 0; log lines printed |
| 4 | AI never confirms | after a stub repo pass: `compute_completeness` answered count unchanged; proposals stored `produced_by = 'auto'` (SQL output) |
| 5 | Real model call works | one live repo pass against this repo on `glm-5p3-flash` → JSON parses, ≥1 proposal, questions each with 2–5 options (paste the stored rows); if no key is available, say so — criterion **not verified** |
| 6 | Answer route | answering a `cloud_provider` question as a member → 403 plain; as admin → 201 and `org_runtime_config.cloud_provider` updated; a non-fact answer appears in `_product_input_document` output |
| 7 | Understand route is honest | `POST …/understand` → 501 with a plain message (until tasks/04), member → 403 |
| 8 | Seams respected | `grep -rn "FireworksClient\|OpenAI(" agent_core/onboarding_interview.py` → no output |
| 9 | Suite | `uv run pytest` count ≥ baseline (list any updated interview tests), `npx tsc --noEmit` exit 0 |
