# Task 02 — the check: extract the claims, mark them, run at the end of setup and of Re-run understanding

**Spec:** [phase-b/85](../spec-plan.md) · ADR 0236 §1–§3 · VD1, VD2, VD3, VD4, VD6, VD7, VD8 · session A · no migration

## ⚠️ Before you start

- `tasks/01` is done and its log entry is written.
- The model key is `brain_claims`, class B, `glm-5p3-flash`, `reasoning_effort` `low`, `max_tokens`
  8000 (VD8, owner #36). This is decided; do not pick another class or ceiling.
- The audit's prompt pack `agent_core/prompts/audit_promises/` and `agent_core/audit.py` are **not**
  edited. That extractor cannot emit a where-claim, which is why this task writes its own pack. Import
  `_route_key` only.
- Code decides every mark; the model extracts and cites only (ADR 0236 §2). A stale or unverified
  link never makes a claim found.
- The step runs only in the two places VD6 names. It is not added to `run_understanding`,
  `derive_product_sections_from_inputs`, `_reread_stale_repos`, or the `reread`/`webhook` triggers.
- Nothing here writes `baseline_sections` or `approvals`. Returning signatures is `tasks/03`.
- No new tests (K7); no commit or push (K8). New prompt pack only (K9).

## Steps

1. **Config.** Add `brain_claims` to `llm.agents` in `config/local.json` and
   `config/config.example.json` with VD8's values, beside `audit_promises` (`:51`). Append one sentence
   to both files' `_class_B_narrating_bounded_deterministic_findings` line (`:38`): "brain_claims
   (unit U42, spec phase-b/85 VD8) extracts code claims from drafted sections and cites repo-docs
   lines; code decides every mark."
2. **Prompt pack** `agent_core/prompts/brain_claims/`:
   - `system.md` carries `<!-- prompt_version: 1 -->` and the shared rules: extract or cite only; never
     say whether the code keeps a claim unless citing lines; never invent a line id.
   - `extract.md` holds VD2: the kinds `name｜route｜where｜table`; `unit_key` and a verbatim `quote`;
     skip non-code statements and plan-worded lines. Output is a JSON list of
     `{kind, unit_key, quote, target}`.
   - `check.md` holds VD4. Input is the where-claims with ids and the candidate lines as
     `page_key:line_no — text`. Output is a JSON list of `{claim_id, verdict, cites}`.
3. **Module** `agent_core/brain_claims.py`:
   - `docs_fingerprint(conn, org_id, product_id)` (VD5).
   - `extract_claims(section_row, client)`: parse the reply, then check each `quote` against the unit
     body with `SECTION_SHAPES[section].parse`. Drops are counted in `limits_json.dropped`. Derive
     `claim_id` as VD5 says.
   - `mark_code_claims(claims, docs)` (VD3).
   - `candidate_lines(claim, docs)` and `mark_where_claims(claims, docs, client)` (VD4).
   - `check_brain_claims(conn, org_id, product_id)` (VD6's skip and reuse rules). It writes one row per
     section through `insert_section_claim_check`.
   - The model client is resolved once through `load_config(agent="brain_claims")` +
     `build_llm_client`. Missing credentials raise before any call.
4. **Loud failure (VD7).** Any exception for a section means no row for it. The function raises after
   the loop, naming each failed section and its reason. Sections already written stay written.
5. **Wire (a).**
   - Add an optional `check_brain_claims` kwarg to `RepoOnboarder.run` and `_finish`
     (`agent_core/agents/onboarding.py:467`). Call it after the `write_repo_docs` block (`:534-544`) in
     the same try/except shape, recording failures as step `brain_claims` = `error`.
   - In `cmd_onboard_repo`, build the callback only when `org_id` and `connection_id` are set and the
     trigger is `first_read` or `new_repo`, beside the `write_repo_docs` wiring (`onboard.py:384-441`).
     Exit 1 on a `brain_claims` error after the result prints, beside `repo_docs`'s (`:502-506`).
6. **Wire (b).** In `cmd_understand_product` (`onboard.py:999-1020`), after `run_understanding`
   returns, call `check_brain_claims`. On failure, print understanding's success line first, then
   `error: brain claims not checked: …`, and return 1.

## Evaluation Criteria

Run everything against a scratch SQLite DB. Seed it with the U41 session-C repo-docs rows for
personalAgent at `5b9fd8a` (19 pages) and one product whose §01/§03/§12 hold personalAgent's brain text:

- If the owner runs `uv run agent-cli proddb --keep-db <path>`, use the stored text.
- Otherwise use the §12 row quoted in finding A3 of `docs/status/product-brain-and-repo-docs-correction.md`,
  plus a §01 and a §03 drafted from personalAgent's mirrored docs.

The log says which source was used.

1. `uv run python -c "from agent_core.cli_config import load_config; from pathlib import Path; c=load_config(Path('.'), agent='brain_claims'); print(c.model, c.max_tokens, c.reasoning_effort)"` prints `accounts/fireworks/models/glm-5p3-flash 8000 low`.
2. **Acceptance (VD1).** With a real key, `check_brain_claims` gives §12 a `name` claim for `EventSink`
   marked `found` with a link to `…/collect/EventSink.kt`. It also gives a `where` claim whose quote
   covers pause and exclusions, marked `not_found`, with at least one cited line among `entry-points:13`,
   `folders/android/app:15`, `folders/android/app:14`, `folders/android/app:32`. Paste both claims'
   JSON.
3. **No false alarm.** At least one other claim that the personalAgent code backs is `found` (for
   example a backend route in §03 or `RoomEventSink`). Paste every claim's `(kind, quote, mark)` for all
   three sections. Name any `not_found` besides VD1's and say whether the code backs it. Each one the
   code backs is a defect to fix before this criterion passes.
4. A claim of kind `table` is `not_checked` with reason "repo docs don't link tables". A product with
   one connection whose repo docs step is `error` gives every claim `not_checked` with
   "repo docs not written for <repo>".
5. **Stale links don't count.** Set the `EventSink.kt` link's `status` to `stale` in a copy of the
   scratch DB and re-run. The `EventSink` claim is no longer `found`. Paste the mark.
6. **Invented citations don't count.** Stub the check call to cite `contracts:999`. The claim is
   `not_checked` with reason naming the missing line.
7. **Loud failure.**
   - A stubbed client raising `LLMEmptyContentError` on the second call writes no row for that section,
     and (b) exits 1, printing understanding's success line before the error.
   - With the key unset, (a) records step `brain_claims` = `error` "no credentials…", and
     `cmd_onboard_repo` exits 1 while the repo still shows as read.
8. **Skip and reuse.** A second run with nothing changed makes 0 model calls (a call counter on the
   stub). After changing one repo-docs page's `content_hash`, a run makes 0 extraction calls and at
   most 3 check calls, and adds one row per section under the new fingerprint.
9. **Where it runs.** `grep -n "check_brain_claims" agent_core/cli/onboard.py agent_core/agents/onboarding.py`
   shows only the `_finish` call, the `cmd_onboard_repo` wiring for `first_read`/`new_repo`, and the
   `cmd_understand_product` call.
10. **Neighbours untouched.**
    - Before and after criterion 2's run, `SELECT id, version, content_hash, input_digest FROM baseline_sections`
      is identical (paste both).
    - `SELECT count(*), sum(stale) FROM approvals` is identical.
    - `git diff --stat agent_monitoring/staleness.py agent_core/agents/product_import.py agent_core/audit.py agent_core/agents/audit.py agent_core/prompts/audit_promises` prints nothing.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. It includes every claim's mark from
criterion 3, the per-call token counts (Review Note 10's evidence), and the §12 text source used. Stop
after this task: session A ends here and `tasks/03` is session B.
