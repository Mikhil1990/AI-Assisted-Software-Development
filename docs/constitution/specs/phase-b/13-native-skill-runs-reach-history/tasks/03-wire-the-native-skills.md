# Task 03: Wire the Native Skills to Report

**Spec:** [Native Skill Runs Reach Run History](../spec-plan.md) — Implementation Plan steps 14–18
**Depends on:** tasks 01 and 02 (`POST /api/runs` and `agent-cli report-run` must both exist).
**Stream:** `agent-context`
**Decisions:** all closed — VD3 (report once, terminal), VD7 (presence + attribution only). This task edits skill instructions and docs; it writes no `agent_core` / `agent_monitoring` code.

---

## ⚠️ Before you start — address these first

1. **Record the test baseline:** `uv run pytest` and `claude plugin validate --strict` (both should pass from task 02's close-out).
2. **These are instruction files, not code.** The change to each SKILL.md is: add a final "report the run" step, delete the "## Known gap" section. Do not add code to the skills — they call `agent-cli report-run`, which task 02 built.
3. **The four skills are not identical.** `change-impact` ends by writing `impact-report.md` (no repo mutation) → `status=succeeded`. `code-correction` / `feature-build` end with an `agent-cli apply-patch` call whose JSON result determines status: PR opened → `succeeded` (pass `--pr <n>` parsed from the PR URL); patch didn't apply / tests failed → `failed` with `--error`. `incident-learning` ends by writing a postmortem file → `succeeded`.
4. **The report step is best-effort by construction** (task 02 makes `report-run` always exit `0`). The skill instruction should say: run it, mention to the user whether the run was reported or spooled, and never let it block surfacing the actual report/PR.
5. **`disable-model-invocation` and the frontmatter are load-bearing.** Re-run `claude plugin validate --strict` after every SKILL.md edit.
6. **Bump the plugin version** per whatever convention `claude_plugin/` uses (check the current version and how prior specs bumped it — e.g. `0.4.0` → `0.5.0` for a cross-skill change). Say which and why.

---

## Steps

1. **`claude_plugin/skills/change-impact/SKILL.md`:**
   - After the "## Output" section (report already written to `impact-report.md`), add:
     ```
     ## Step 3 — report the run

     After the report is written, record the run so it reaches the hosted run history
     (ADR 0032). This is best-effort — if it can't reach the backend it spools locally
     and retries later; never let it delay showing the user the report.

     uv run agent-cli report-run \
       --action change-impact --repo <repo dir name> --repo-path /path/to/repo \
       --status succeeded --started-at <ISO time you started Step 1> \
       --report-file impact-report.md --context-file impact-context.json

     Tell the user whether it reported (`AGENT_PLATFORM_RUN_ID:` printed) or spooled
     (a warning about `~/.agent-platform/spool/`). If `AGENT_PLATFORM_API_URL` /
     `AGENT_PLATFORM_PAT` aren't set, it spools silently — mention they can set those
     (PAT from the web app's Settings screen) to see native runs in `/runs`.
     ```
   - **Delete the entire "## Known gap" section.**

2. **`claude_plugin/skills/code-correction/SKILL.md`:**
   - In "## Step 4", after the `apply-patch` call and before "## Output", add a "report the run" step. Status from the `apply-patch` JSON: `status == "proposed"` → `--status succeeded --pr <number from pr_url>`; otherwise `--status failed --error "<detail>"`. `--report-file impact-report.md --context-file correction-context.json`. `--started-at` = when Step 1 ran.
   - **Delete the "## Known gap" section** (the one about `/runs` and the `code_correction_pr` approval item).

3. **`claude_plugin/skills/feature-build/SKILL.md`:**
   - After the apply/draft-PR step, add the same "report the run" step: `--action feature-build`, status from the `apply-patch` result, `--report-file .feature-build-self-check.md --context-file build-context.json`.
   - **Delete any "## Known gap" section.** (If feature-build has none, note that.)

4. **`claude_plugin/skills/incident-learning/SKILL.md`:**
   - After the postmortem file is written, add the "report the run" step: `--action incident-learning --status succeeded --report-file <postmortem path>`. There is no context JSON for this skill unless it ran `agent-cli context` — omit `--context-file` if so.
   - **Delete any "## Known gap" section** if present.

5. **`claude plugin validate --strict`** — must pass. Bump the plugin version.

6. **End-to-end verification.** Against a local `agent-cli serve` (task 01's endpoint live) with `AGENT_PLATFORM_API_URL` + a minted `AGENT_PLATFORM_PAT` exported:
   - onboard / point at a checkout with a real diff on a branch;
   - run the `change-impact` skill end to end;
   - `curl localhost:8000/api/runs -H "Authorization: Bearer $AGENT_PLATFORM_PAT"` shows the run with `action="change-impact"`, `deployment_model="native"`, `initiated_by` populated;
   - `GET /api/runs/{id}/context` returns the gathered context.
   - Then unset `AGENT_PLATFORM_API_URL`, run it again, confirm it spools and the skill still delivers the report; re-set the var, run once more, confirm the spooled run flushes.

7. **Docs.**
   - `docs/vision/open-questions.md` #9: append that the build is delivered (unit P2 / this spec) — not just decided.
   - `docs/status/backend-ui.md` and/or `docs/status/connectors.md`: note native runs now reach run history.
   - `docs/status/not-built.md`: strike the "native-skill runs bypass monitoring" line.
   - `CLAUDE.md` §8: update the bullet that says native runs don't reach run history (unit P2).
   - `docs/constitution/specs/README.md`: flip the phase-b/13 row to built; update the "Native-skill runs bypass monitoring" cross-cutting gap row.
   - `docs/roadmap/unit-catalog.md` P2: mark done.

---

## Evaluation Criteria

- [ ] Each of the four SKILL.md files contains a "report the run" step invoking `agent-cli report-run`
- [ ] `grep -rn 'Known gap' claude_plugin/skills/` — no matches
- [ ] `claude plugin validate --strict` passes; plugin version bumped
- [ ] End to end: native `change-impact` run → the run is in `GET /api/runs` with `initiated_by` set and `deployment_model="native"`
- [ ] With `AGENT_PLATFORM_API_URL` unset, the same skill run still writes `impact-report.md` and surfaces it; the run lands in the spool; a later `agent-cli report-run` flushes it
- [ ] `code-correction` / `feature-build` report `failed` with `--error` when `apply-patch` does not open a PR
- [ ] `docs/status/not-built.md`, `CLAUDE.md` §8, `specs/README.md`, `unit-catalog.md` P2, `open-questions.md` #9 all reconciled
- [ ] `uv run pytest` still passes at ≥ task 02's count (no code changed here, so unchanged)

---

## Close the loop

- Append the final dated entry to `docs/status/phase-b-implementation-log.md`: all three tasks done, the end-to-end signal, files touched.
- Append a dated entry to `docs/status/agent-context.md` (the stream ledger).
- **Flip the spec-plan Status line** to `built <date>` and tick the § Success Criteria boxes.
- Reconcile every doc section the `docs_sync` hook names.
