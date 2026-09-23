# Task 03 — A Claude Code session asks when it needs to, and learns the answer next time

**Spec:** [phase-b/69](../spec-plan.md) · **ADR:** [0204](../../../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) §3–§4 · **Session:** B · **Depends on:** session A (`tasks/01`, `tasks/02`) built · **Migration:** none

## ⚠️ Before you start

1. **Session A is built** and its implementation-log entry says so. This task relies on the
   `build` routing row, the `blocking`/`assumed_option` keys and the `asked_by` parameter.
2. **Read ADR 0204 §3–§4 in full.** These points are decided and not open for a build session:
   - **The ask route opens no second code path.** It calls `_open_planning_question_gates` with
     `replay_action=None` (VD7). The routing check, dedup and assignment chain all apply.
   - **A coding-tool token may ask, never answer.** The route has submit authority (ADR 0151).
     Answering stays a human action through the existing approval routes.
   - **Nothing polls.** The session reads `ready-work` at its start (Review Note 5).
   - **`answered_questions` does not use `_mine()`'s admin widening** (VD9). An admin sees only
     the answers to questions they asked.
3. Read this spec's VD7–VD9.
4. Read the code this task changes:
   - `agent_monitoring/api/_app.py`: `POST /api/runtime/plan-submissions` (~line 1771) and
     `GET /api/runtime/ready-work` (~line 1808), which are the auth shape to copy;
   - `agent_monitoring/plan_submissions.py::ready_work` (~lines 464–565), including `_mine()`
     (~line 481) and the `waiting_on_questions` bucket;
   - `agent_core/cli/native.py::cmd_ready_work` (~line 498);
   - `agent_core/hosted_client.py::post_plan_submission` / `get_ready_work`, which are the client
     shape to copy;
   - `claude_plugin/skills/feature-build/SKILL.md`.
5. **Test baseline:** `uv run pytest`. Record the count. Add no new tests (K7).

## Steps

1. **The route** (VD7). Add `POST /api/runtime/questions` beside the plan-submissions route, with
   the same PAT-or-cookie authentication and submit authority. The body is `{dossier_id, stage,
   questions: [{text, persona, kind, options?, blocking, assumed_option?}]}`. Return 404 when the
   dossier is not in the caller's org. Return 422 when `stage` is not a key of
   `GATE_QUESTION_ROUTING`, and pass through the 422 that the routing check raises. Call
   `_open_planning_question_gates(..., replay_action=None, replay_argv=None, stage=stage,
   asked_by=identity.user_id)` and return `{"opened": [approval_id, …]}`.
2. **The client and the command** (VD8). Add `hosted_client.post_questions(body, *, api_url,
   pat)` in the shape of `post_plan_submission`. Add `agent-cli ask` in `native.py` beside
   `cmd_ready_work`, with `--dossier-id` (required), `--stage` (default `build`), and repeatable
   `--question "<[persona|kind] text>"`. The optional `--blocking` / `--assume <option>` apply to
   the question just before them. Parse each question's tag with the same vocabulary check the
   planning parser uses. Print the JSON reply and exit 0; exit 1 on an HTTP error, printing its
   detail.
3. **The bucket** (VD9). In `ready_work()`, add `answered_questions`: `planning_question`
   approvals resolved within `ANSWERED_QUESTIONS_WINDOW_DAYS = 14` (a module constant) whose
   `patch_data.asked_by` equals the caller's `user_id`. Each entry is `{approval_id, dossier_id,
   stage, question, answer, differs_from_assumption}`. The flag is true only when
   `assumed_option` is set and the chosen option differs from it. Update the docstring's bucket
   list.
4. **The skill.** Add the VD8 step to `feature-build/SKILL.md`, word for word, and tell the
   session to read `answered_questions` at the start of a session and to revisit any work where
   `differs_from_assumption` is true. Run `uv run python scripts/render_agent_rules.py --check`
   and `claude plugin validate --strict claude_plugin`.
5. **Docs reconcile.** `map/05` (the new route and the new bucket), `map/03` (the ask flow), and
   `map/02` if a new import edge appears. Also reconcile whatever the `docs_sync` hook names.

## Evaluation Criteria

1. **The route answers.** Against a local `serve` with a seeded dossier, paste:
   - `curl -X POST /api/runtime/questions` with a PAT and a valid `build` question → 200 and
     `{"opened": ["<id>"]}`;
   - the same with `"stage": "deploy"` → 422;
   - a business persona with a technical kind → 422 from the routing check;
   - another org's dossier id → 404.
2. **The command works.** `uv run agent-cli ask --dossier-id D --question "[product_manager|scope]
   Should archived items show in search?" --assume "no"` prints the JSON reply with one opened id,
   and the approval row carries `blocking: false`, `assumed_option: "no"` and `asked_by`.
3. **The bucket.** Answer two questions in the app as their assignee: one with the assumed
   option, one with a different option. `uv run agent-cli ready-work` then shows
   `answered_questions` with two entries whose `differs_from_assumption` values are `false` and
   `true` (paste the JSON). An admin who asked nothing sees an empty `answered_questions`.
4. **Validators pass.** `render_agent_rules.py --check` exits 0, and `claude plugin validate
   --strict claude_plugin` passes (paste both).
5. **Nothing else moved.** The `uv run pytest` count equals the baseline. `git status` shows no
   migration file.
