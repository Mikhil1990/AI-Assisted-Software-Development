# Task 03 — A Claude Code session asks when it needs to, and learns the answer next time

**Spec:** [phase-b/69](../spec-plan.md) · **ADR:** [0204](../../../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) §3–§4 · **Session:** B · **Depends on:** session A (`tasks/01`, `tasks/02`) built · **Migration:** none

> **2026-10-01 — Mode A correction (owner statements #24, #25).** [ADR 0218](../../../../../decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §6 retired `blocking` and `assumed_option`. Struck below: `blocking`/`assumed_option` in the route body, `--blocking`/`--assume`, `differs_from_assumption`, and criteria 2–3's checks on them. Every question blocks; `asked_by` is already built (`plan_submissions.py:108,200`). The old `tasks/04`'s §01/§03 counts are folded in as **Step 6** (SPA only, stream `frontend-ux`) with criteria 6–7. This is the only task file left in the spec; verify steps 1–5 in full before step 6.

## ⚠️ Before you start

1. **Session A is built** and its implementation-log entry says so. This task relies on the
   `build` routing row, and the `asked_by` parameter (the `blocking`/`assumed_option` keys are retired).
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
   questions: [{text, persona, kind, options?, ~~blocking, assumed_option?~~}]}`. Return 404 when the
   dossier is not in the caller's org. Return 422 when `stage` is not a key of
   `GATE_QUESTION_ROUTING`, and pass through the 422 that the routing check raises. Call
   `_open_planning_question_gates(..., replay_action=None, replay_argv=None, stage=stage,
   asked_by=identity.user_id)` and return `{"opened": [approval_id, …]}`.
2. **The client and the command** (VD8). Add `hosted_client.post_questions(body, *, api_url,
   pat)` in the shape of `post_plan_submission`. Add `agent-cli ask` in `native.py` beside
   `cmd_ready_work`, with `--dossier-id` (required), `--stage` (default `build`), and repeatable
   `--question "<[persona|kind] text>"`. ~~The optional `--blocking` / `--assume <option>` apply to the question just before them.~~ Parse each question's tag with the same vocabulary check the
   planning parser uses. Print the JSON reply and exit 0; exit 1 on an HTTP error, printing its
   detail.
3. **The bucket** (VD9). In `ready_work()`, add `answered_questions`: `planning_question`
   approvals resolved within `ANSWERED_QUESTIONS_WINDOW_DAYS = 14` (a module constant) whose
   `patch_data.asked_by` equals the caller's `user_id`. Each entry is `{approval_id, dossier_id,
   stage, question, answer}` (~~`differs_from_assumption`~~ struck, ADR 0218 §6). Update the docstring's bucket
   list.
4. **The skill.** Add the VD8 step to `feature-build/SKILL.md`, word for word, and tell the
   session to read `answered_questions` at the start of a session. The VD8 wording loses "If it blocks" — every question blocks. Run `uv run python scripts/render_agent_rules.py --check`
   and `claude plugin validate --strict claude_plugin`.
5. **Docs reconcile.** `map/05` (the new route and the new bucket), `map/03` (the ask flow), and
   `map/02` if a new import edge appears. Also reconcile whatever the `docs_sync` hook names.

6. **The §01/§03 counts** (VD11, from the old `tasks/04` step 3). In `FeatureBriefLead`
   (`pages/Dossier.tsx:484`), when the brief's `decisions_needed` items carry `persona`, replace the
   list (lines 516–525) with "*N questions open · M answered* — view", counting only
   `planning_question` approvals whose `persona` is the section's accountable persona
   (`_helpers.SECTION_ACCOUNTABLE_PERSONA`). "view" links to the request page's `#waiting-on-you`
   section (`Dossier.tsx:3168`). Counts come from the dossier's approvals already on the page. A
   brief whose items carry the old `for:` key renders its list as stored. New strings go in the copy
   module beside `FEATURE_BRIEF`, plain language, no code terms. Reconcile `docs/status/backend-ui.md`.

## Evaluation Criteria

1. **The route answers.** Against a local `serve` with a seeded dossier, paste:
   - `curl -X POST /api/runtime/questions` with a PAT and a valid `build` question → 200 and
     `{"opened": ["<id>"]}`;
   - the same with `"stage": "deploy"` → 422;
   - a business persona with a technical kind → 422 from the routing check;
   - another org's dossier id → 404.
2. **The command works.** `uv run agent-cli ask --dossier-id D --question "[product_manager|scope]
   Should archived items show in search?"` prints the JSON reply with one opened id,
   and the approval row carries `asked_by`. ~~`blocking: false`, `assumed_option: "no"`~~ struck.
3. **The bucket.** Answer two questions in the app as their assignee: two questions asked by
   you. `uv run agent-cli ready-work` then shows `answered_questions` with two entries (paste the
   JSON). An admin who asked nothing sees an empty `answered_questions`.
4. **Validators pass.** `render_agent_rules.py --check` exits 0, and `claude plugin validate
   --strict claude_plugin` passes (paste both).
5. **Nothing else moved.** The `uv run pytest` count equals the baseline. `git status` shows no
   migration file and Python/SPA changes only where steps 1–6 name them.
6. **The cards build.** `cd agent_monitoring/frontend && npm run build` (and typecheck) exit 0 (paste the tail).
7. **The cards in a browser.** A dossier with two open and one answered product-manager intake questions shows "2 questions open · 1 answered — view" on §01 (screenshot); "view" lands on `#waiting-on-you`. A dossier with an old `for:` brief shows its stored list.
