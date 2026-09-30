# Task 03 — the AI pass: folder pages, entry-point lines, contracts, workflows

**Spec:** [phase-b/84](../spec-plan.md) · ADR 0231 amendment, ADR 0233 §1–§2, §4 · VD1, VD2, VD4, VD9, VD10, VD11, VD16, VD18, VD20 · session B · no migration

## ⚠️ Before you start

- Session A is done and its log entry is written.
- The model key is `repo_docs`, class B, `glm-5p3-flash`, `reasoning_effort` `low`, `max_tokens` 8000
  (VD9). This is decided; do not pick another class or ceiling.
- The pass reads with `is_readable_path` (VD4/VD9), **never** `CODE_SUFFIXES` — personalAgent's
  Android app is Kotlin (Review Note 3).
- Every page body goes through `assert_storable` before the write. The write is one transaction (VD11).
- AI writes on `first_read` and `new_repo` only in this task. The click is `tasks/05`.
- No new tests (K7); no commit or push (K8). New prompt pack only; no other agent's prompts (K9).

## Steps

1. **Config.** Add `repo_docs` to `llm.agents` in `config/local.json` and `config/config.example.json`
   with VD9's values, and add `repo_docs` to both files' class-B comment line.
2. **Prompt pack** `agent_core/prompts/repo_docs/`: `system.md` (the page rules of VD1, the "never in
   the repo docs" list of VD18, "no code blocks, no copied lines, no values", "every statement ends with
   its source path(s) in brackets", "say *not found in code* rather than guess") and one user template
   per call kind: `folder.md`, `entry_points.md`, `contracts.md`, `workflow_list.md`, `workflow.md`,
   `decisions.md`. Each template states its output shape as JSON (`summary`, `body_md`,
   `links: [{line_no, target_kind, target_path, target_name}]`).
3. **Selection (VD9).** `select_files(folder, map_data, clone_dir)` → ≤ 12 readable files, code files
   first by edge degree, each truncated to 8,000 chars; a per-repo budget of 150,000 chars across all
   calls. Folder pages past 40 keep their code skeleton with "what it does: not described (limit
   reached)" and are listed on the Overview.
4. **The calls.** `write_repo_docs_pages(conn, org_id, connection, clone_dir, map_data, *, only_pages=None)`
   builds the code pages (`tasks/02`), then: one call per folder page (fills *what it does* → `summary`,
   *what each file owns*, *its entry points*, *contracts it touches*, *not found in code*); one call
   for the entry-point one-liners **and the non-route rows** (commands, jobs, listeners, env vars —
   each a `name` link with its file); one contracts call (given VD20's other-repo contract keys); one
   workflow-list call over entry points + folder edges, then one call per listed workflow (≤ 10) with
   VD1's table; one decisions call only when records exist (the Changes lines). Merge into the code
   pages, `origin = "ai"` on AI-written pages.
5. **Check every link in code (VD2).** `file` → in the map's files; `route` → in `endpoints`; `class`
   → in `entities`; `name` → the name appears in the linked file's text read from `clone_dir`; a
   cross-repo contract link → the page exists. Resolved → `verified`, else `unverified`. A page whose
   output has no `file` link at all raises (VD11). Split `contracts` past ~300 lines into
   `contracts/<slug>` pages by top-level heading. Flag an ordering rule whose owner name appears in
   more than one file ("second copy in <path>").
6. **Loud failure (VD11).** Any exception (`LLMEmptyContentError`, `UnstorableText`, missing
   credentials, store error) → nothing written, step `repo_docs` = `error` with the reason, exit 1.
7. **Wire.** In `cmd_onboard_repo`'s `repo_docs` callback, `first_read`/`new_repo` call
   `write_repo_docs_pages` (instead of the code pages alone). `reread`/`webhook` unchanged from `tasks/02`.

## Evaluation Criteria

1. `uv run python -c "from agent_core.cli_config import load_config; from pathlib import Path; c=load_config(Path('.'), agent='repo_docs'); print(c.model, c.max_tokens, c.reasoning_effort)"` prints `accounts/fireworks/models/glm-5p3-flash 8000 low`.
2. A scratch hosted-style `first_read` of personalAgent with a real key exits 0 and every `folders/<path>` page with code files has a non-empty `summary` that is not `not described yet`; paste the `summary` of `backend/app` (or its nearest folder) and of one Android folder.
3. At least one stored `file` link targets a `.kt` path (`SELECT count(*) FROM repo_docs_links WHERE target_path LIKE '%.kt'` > 0).
4. `SELECT count(*) FROM repo_docs_links WHERE target_kind='file' AND status='unverified'` is `0`; the count of `unverified` `name` links is pasted into the log, with two examples.
5. No stored body contains a fenced code block (`SELECT count(*) FROM repo_docs_pages WHERE body_md LIKE '%```%'` is `0`), and `assert_storable` ran on every page (log line or counter pasted).
6. The contracts page for personalAgent's backend names the allowed event sources and links to the file that defines them (the EventSink case: `notification`, `whatsapp`, and whether `sms` is present at the commit read). Paste the lines.
7. Injected truncation (monkeypatch the client to raise `LLMEmptyContentError` on the third call): step `repo_docs` = `error` naming the truncation, zero pages written on a fresh connection (or versions unchanged on an existing one), exit `1`.
8. Run with the LLM key unset: step `repo_docs` = `error` ("no credentials"), exit `1`, the repo still shows as read.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`, including the per-call token counts
from the run (Review Note 9's evidence). Do not start `tasks/04` until all eight criteria are verified.
