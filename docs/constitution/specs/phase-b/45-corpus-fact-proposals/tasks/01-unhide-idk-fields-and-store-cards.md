# tasks/01 — un-hide "I don't know" fields and store their proposals as question cards

**Stream `agent-context`. No migration. One file: `agent_core/cli/onboard.py`.** No new module, prompt,
config entry or agent key.

## ⚠️ Before you start

- Read [ADR 0167](../../../../../decisions/0167-a-field-the-owner-marked-i-dont-know-gets-a-cited-proposal-from-the-mirrored-docs-on-the-understanding-run.md)
  in full, and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** a question
  row not an `auto` row (VD2); `cross_repo`/`new_repo` only (VD1); `detect_answers` untouched (VD6).
- Read `agent_core/cli/onboard.py::run_understanding` in full — `existing_answers` (~`:791`),
  `_store` (~`:799`), the three moment branches. Read `agent_core/onboarding_interview.py::_run_loop`
  for what `existing_answers` controls (`remaining`) and the shape of a proposal
  `{fact_key, value, evidence}` — **do not edit it**.
- Read `agent_monitoring/db_sqlite.py::upsert_profile_answer` (~`:2878`): an `auto` write over a
  non-`auto` row is a silent no-op — this is *why* Step 2 exists.
- Read `agent_core/ontology/loader.py` for `UNKNOWN_ANSWER`, `Field.label/type/enum_values/asked`.
- `git status`: the uncommitted prompt-pack edits (Review Note 8) must be committed by the user or
  listed as the diff baseline before you edit `cli/onboard.py`.
- Record the test baseline first. Do not add tests (K7).

## Steps

1. **Un-hide.** Where `existing_answers` is built, keep the current dict for the `repo` moment. For
   `moment in ("cross_repo", "new_repo")` build `idk_keys = {k for k, v in existing_answers.items() if v == UNKNOWN_ANSWER}`
   and pass the pass a copy of `existing_answers` **without** those keys. Keep the full dict for
   anything else that reads it. (Nothing else in the function changes.)
2. **Split in `_store`.** For each proposal in `result.proposals`: if `p["fact_key"] in idk_keys`,
   route it to a new small local helper `_proposal_to_question(...)`; otherwise the existing
   `ingest_profile_answer(... produced_by="auto" ...)` call, unchanged.
3. **The helper** returns a question dict or `None` and applies, in order: skip if the field type is
   `parts` or `secret_ref`, or the value is empty / not a string; for an enum field skip unless
   `value in field.enum_values` and `value != "other"`; skip unless `p["evidence"]` contains the `path`
   of at least one document in the corpus the pass was shown (take the paths from `product_evidence`
   for `cross_repo`/`new_repo`, `repos[].docs[].path`); build `question = f"We read {field.label} as “{value}”. Is that right?"`;
   skip if that exact text is in `asked_questions` (any status) or already added this run; skip if an
   `open` question with the same `fact_key` exists. Return `{"moment": moment, "question": question,
   "options": [value], "fact_key": fact_key, "evidence": p["evidence"], "source_repo_ids": [], "prompt_version": <interview prompt version>}`.
   Take the version from `load_interview_prompt()[2]`. Log each drop at debug.
4. **Create.** Collect the helper's results with `result.questions` and write them in the existing
   `monitoring_db.create_product_questions` call. Wrap the conversion in `try/except Exception` that
   only `logger.warning`s and continues (the other proposals must still store).

## Evaluation Criteria

Use a scratch script in the session scratchpad with a fake `LLMClient`, a temp DB, one product, one
connection, a mirrored `docs/stack.md` saying `Android client in Kotlin. Backend in Python + FastAPI`,
and `primary_language` answered `unknown=True`.

1. **Baseline unchanged.** `uv run pytest` before and after gives identical counts (no tests added). Report both.
2. **One card, cited.** `run_understanding(..., "cross_repo")` with a fake reply proposing `primary_language: "Kotlin"`, evidence `docs/stack.md` → `list_product_questions` gains **exactly 1** row: `fact_key='primary_language'`, `status='open'`, `options_json` one element, `evidence` containing `docs/stack.md`.
3. **The IDK row is untouched.** `product_profile_answers` still has `primary_language` with `value_json` `"__unknown__"`, unchanged `version`, and **0** rows with `produced_by='auto'` for it.
4. **Second run adds none.** Re-run identically → **0** new questions.
5. **Dismissed stays gone.** Dismiss the card (`answer_product_question(dismiss=True)`), re-run → **0** new questions. Change the fake reply to `"Python"` → **1** new card.
6. **Checks bite.** A reply citing a path not in the corpus, one proposing `"other"` for an enum field, and one for `parts` each produce **0** cards.
7. **Other fields unchanged.** A never-answered field proposed by the fake reply is still stored as an `auto` row exactly as before; a field with a real answer is not re-offered (`remaining` excludes it).
8. **`repo` moment unchanged.** `run_understanding(..., "repo", ...)` with the same setup creates **0** cards and offers no IDK field.
9. **Digests don't move.** §01/03/12 `input_digest` before/after the `cross_repo` run are byte-identical.
10. **Failure isolation.** Make the helper raise for one proposal → a warning is logged and another (non-IDK) proposal in the same reply still lands as an `auto` row.
11. **Diff scope.** `git diff --stat` for the session adds changes to `agent_core/cli/onboard.py` **only** (beyond the pre-existing uncommitted files you recorded as baseline).

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (Steps 1–4 done, each criterion
with its signal, test counts, files, where tasks/02 starts). Update the `map/` rows the `docs_sync`
hook names for `cli/onboard.py`. Do not flip the spec Status line — tasks/02 owns it.
