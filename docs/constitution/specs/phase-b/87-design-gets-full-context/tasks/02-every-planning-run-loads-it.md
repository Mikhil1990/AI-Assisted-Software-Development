# Task 02 — every planning run loads the bundle, fills the prompt, and records what it read

**Spec:** [phase-b/87](../spec-plan.md) · VD1, VD3–VD8, VD11 · contract rows N1, N2, N3, N5, N6, N7 · session A · no migration

## ⚠️ Before you start

- `tasks/01`'s criteria are verified and logged.
- Read VD1 and VD3–VD8, VD11, and Review Notes 1, 2, 3, 5 and 6.
- **One loader, used by every planning run.** No phase gets its own path, and Claude Code does not get
  a second slicer (`tasks/04` calls this same render).
- **Transport is VD1's switch, exactly as `_submit` decides it** (`plan_build.py:335`). A hosted worker
  never goes over HTTP.
- **A failed load is loud** (VD8): no LLM call, run `failed`, and the reason recorded. There is no
  fallback to "plan without it".
- **Record before your first edit** (needed for N2):
  - the payload key set of one `level-2` packet produced today;
  - the exact prompt text one `--phase design` run builds today (log `user_content`, scratch only).
- No new test (K7). No commit (K8).

## Steps

1. Create `agent_core/cli/run_inputs.py` with:
   - `load_run_inputs(org_id, repo_connection_id, dossier_id, repo_root, *, phase) -> RunInputs`.
     It fetches the bundle (VD1), writes the profile and digest into `repo_root` (VD3), and returns the
     bundle, `source`, and the brief's `touches` paths that exist under `repo_root`.
   - `render_run_inputs(bundle_or_none, *, phase, source, answers_file_text=None,
     learnings_file_text=None, code_files=()) -> (slots: dict, manifest: dict)`. It holds VD4's slot
     formats, VD5's caps and trimming, VD6's argv-file precedence, and VD7's manifest with its exact
     labels and reasons.
   - `RunInputsError(Exception)`, raised by `load_run_inputs` on any fetch failure.
2. In `_cmd_plan_against` (`plan_build.py`), after admission and `_admit_ratified_set`, and before
   `ContextBus` is built:
   - Call `load_run_inputs` when `connection_id` is set; otherwise skip it (no fetch).
   - On `RunInputsError`, carry out VD8 in full and return `1`.
   - When `args.files` is empty, set `modified_files` to the loader's existing `touches` paths.
   - Call `render_run_inputs`, passing the argv answer and learnings file texts when those flags are
     set.
   - Put the slots in `context.metadata["run_inputs_slots"]` and the manifest in
     `context.metadata["context_manifest"]`.
   - On success with a dossier, on the DB-direct path, clear any `run_inputs_error` for this phase.
3. Do the same in `_cmd_level_2_against`: the dossier is `packet["subject_id"]`, the connection is
   `args.repo_connection_id`, and the phase is `analysis`.
4. In `feature_planning.py`:
   - Replace `DEFAULT_USER_TEMPLATE` with VD4's order.
   - Fill every slot from `context.metadata["run_inputs_slots"]`, or `(none)` when absent.
   - Remove the learnings append into `clarifying_answers` (`:764-765`). When there are no
     `run_inputs_slots`, the argv files still fill `{{CLARIFYING_ANSWERS}}` and
     `{{DOSSIER_LEARNINGS}}` directly, so a call without a loader behaves as before.
   - Amend `DESIGN_SYSTEM_PROMPT` per VD11.
   - Run `uv run python scripts/render_agent_rules.py --write`.
5. In `_run_feature_planning`, add `context_manifest` (from `context.metadata`) and `context_version` to
   every `feature_spec` submission body. Not to a questions body.
6. In `agent_monitoring/plan_submissions.py`, beside `context_version`:
   `if body.get("context_manifest"): payload["context_manifest"] = body["context_manifest"]`.
7. In `agent_monitoring/api/_helpers.py`, give `PlanSubmissionRequest` the field
   `context_manifest: Optional[dict] = None`. Make sure it reaches the body that `submit_plan` reads.
8. In `agent_monitoring/packet_types.py`, add `"context_manifest"` to `feature_spec`'s
   `optional_fields`, and change nothing else.
9. `agent_monitoring/api/_app.py` `GET /api/dossiers/{id}`: add `run_inputs_error`, read from the
   dossier meta the way `feature_brief_error` is (`:5089`).

## Evaluation Criteria

Run each criterion on a local stack: `agent-cli serve` against a temp SQLite DB, seeded as in
`tasks/01` step 1 with a real onboarded repo connection, and a stub LLM client that returns a valid
Format B.

1. **(N1)** The all-in-one `plan` with no dossier and no PAT still writes a spec and tasks:
   - Command: `env -u AGENT_PLATFORM_PAT uv run agent-cli plan --request "add a health check"
     --repo-path <onboarded repo> --packet-id <a signed feature_intent in the local DB>
     --output-dir <scratch>`.
   - `--packet-id` is required by today's admission (VD5, D13), before and after this task.
   - Expect: exit `0`, and `spec.md` and `task.md` written.
   - The stored packet's `payload_json.context_manifest.inputs[*].reason` reads
     `none: no request — not loaded` for the four dossier rows and
     `none: no repo connection — not loaded` for repo docs and profile.
2. **(N2)** `uv run agent-cli level-2 --handoff-packet-id <signed hand-off> --repo-connection-id <id>`
   exits `0`. Its `feature_spec` packet's payload key set equals the set recorded in *Before you start*,
   plus `context_manifest`, with `context_manifest.phase == "analysis"`. Paste both sets into the log.
3. **(N3)** The build learnings read in `cmd_build` is unchanged:
   - `git diff agent_core/cli/plan_build.py` shows no change inside `cmd_build`.
   - `uv run agent-cli build --packet-id <admitted spec with one learning> …` prints, in its task-file
     text, the `--- What this request's earlier decisions learned (unit U12) ---` block naming that
     learning (stub client, `--dry-run` if available, else log the composed text).
4. **(N5)** Answer one planning question on a Design run, so that `_maybe_resume_planning` enqueues the
   replay. Run that job. The replay packet's manifest:
   - `intake_answers` row: `count` equals the number of answers given and source `replay file`;
   - `learnings` row: one entry.

   Its logged prompt contains each answer's `A:` line exactly once and each learning's text exactly
   once.
5. **(N6)** `git diff agent_monitoring/packet_types.py` shows exactly one change:
   `"context_manifest"` added to `feature_spec.optional_fields`. `dossier_learnings` and every other
   key are unchanged.
6. **(N7)** The client-dispatched Analysis run:
   - Command: `AGENT_PLATFORM_PAT=<local PAT> uv run agent-cli plan --phase analysis --request "…"
     --packet-id <signed feature_intent> --repo-path <checkout> --repo-connection-id <id> --dossier-id
     <id>`, against the local `serve`.
   - Expect: exit `0`.
   - The packet created over HTTP has `context_manifest.source == "api"`, `phase == "analysis"`, and
     seven `inputs` rows in VD7's order.
   - Evidence NME-1 (2026-10-01): no code dispatches this command; a developer types it.
7. **(VD8)** Point `--repo-connection-id` at an id from another org and run `--phase design`:
   - exit `1`;
   - stderr starts `Could not read this request's context`;
   - the run record is `failed`;
   - `GET /api/dossiers/{id}` returns `run_inputs_error.phase == "design"`;
   - no LLM call is made (the stub records zero calls).
8. **(VD5)** Seed a repo-docs set with more than 24,000 body characters and run `--phase design`. The
   repo-docs manifest row is `state == "trimmed"`, `chars_kept == 24000`, `chars_total` = the seeded
   total. The logged prompt's repo-docs section lists the remaining pages under
   `Other pages (not included — over the cap):`.
9. `uv run python scripts/render_agent_rules.py --check` exits `0`.
