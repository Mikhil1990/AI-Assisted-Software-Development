# Task 03 — the build path admits its conditional inputs, and the QA merge gate becomes real

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D13 · **Governing ADR:** [0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4 · **Migration:** none · **Session:** B2 (with `04`)

## ⚠️ Before you start

- **`tasks/01` and `tasks/02` must be built and their Evaluation Criteria verified.** This task calls
  `01`'s whole-set mode and depends on `02`'s `--dossier-id`.
- Read ADR 0103 **§4** (the merge gate is the `feature_build_pr` approval; the check sits at
  PR-gate-open) and **§1**. Read ADR 0100 **§5**, and ADR 0035 (only humans ratify).
- Read the spec's **Review Notes 4, 5, 6 and 7** — Review Note 4 is the one this task fails if it is
  skimmed.
- Read, in the source: `agent_core/cli/plan_build.py::cmd_build` in full, especially the
  `feature_build_pr` approval creation at `:367`; `agent_core/agents/feature_build.py` — `execute`,
  `_self_check` at `:213`, and the draft-PR call at `:160`;
  `agent_monitoring/api/_helpers.py:1055` (`RATIFIED_PERSONA_APPROVAL_GATE`, which is where
  `qa_test_owner` and `ux_designer` are named) and `UX_INTENT_GATE`.
- **These are closed and are not forks.** The merge gate is the existing `feature_build_pr` approval —
  **no new approval type** (VD8). The self-check **may draft** the `test_plan` and a human **must sign**
  it (VD9). The check is at PR-gate-open, **not Step 0** (VD9). `feature_spec` stays unconditional
  (Review Note 5).
- **Do not add a hosted-side guard** on `feature_build_pr` resolution. One rule, one enforcement site
  (ADR 0103 §4; ADR 0015).
- Record `uv run pytest` before your first edit.

## Steps

1. **`cmd_build --dossier-id` admits the ratified set.** In addition to its unconditional `feature_spec`
   check (unchanged, and still enforced when `--dossier-id` is absent), a build given a dossier runs
   `tasks/01`'s whole-set admission before reading the task file. `ux_intent` is therefore demanded
   exactly when `ux_designer` is in the ratified set and never otherwise — closing the gap D11's B2
   entry recorded in `claude_plugin/skills/feature-build/SKILL.md`.
2. **The self-check drafts the `test_plan`.** When `qa_test_owner` is in the ratified set, after
   `FeatureBuildAgent` has produced its diff and run `_self_check`, write one `test_plan` packet:
   `producer='agent'`, `produced_by='feature_build'`, `status='draft'`, `payload_json` carrying the
   `cases` the registry requires, derived from the tests the build actually wrote — not a restatement of
   the task file. Subject follows `tasks/02` step 2's rule.
3. **The merge gate.** Immediately **before** `cmd_build` creates the `feature_build_pr` approval, and
   only when `qa_test_owner` is in the ratified set, admit a signed `test_plan` for this subject.
   - Admitted ⇒ create the approval as today.
   - Not admitted ⇒ ADR 0101 §4's diagnostic on stderr, exit non-zero, and **no `feature_build_pr`
     approval is created**. The draft PR that already exists is reported in the refusal so a human can
     see what is waiting on the signature — a dangling draft PR with no gate is the failure mode this
     ordering prevents.
   - `qa_test_owner` not ratified ⇒ no check, the approval is created as today.
   **This is at PR-gate-open, not at the start of the run** (Review Note 4). The step that produces the
   plan is step 2, which has not happened at Step 0.
4. **No new approval type and no new unconditional stop.** `DOSSIER_GATE_TYPES` and the approval-type
   vocabulary are unchanged. If this task adds a type, the decision is changing (ADR 0094 §7).
5. **The plugin path.** `claude_plugin/skills/feature-build/SKILL.md` — Step 0 gains the `--dossier-id`
   whole-set form, and the recorded `ux_intent` / `test_plan` gap paragraph is **replaced** with what is
   now true: the ratified set is checked in one call, and the merge gate runs before the PR gate opens.
   Bump `claude_plugin/.claude-plugin/plugin.json` `version`.
6. **Docs.** `map/03-runtime-flows.md` — the build flow gains the draft-`test_plan` write and the
   merge-gate admission, in order. `map/05-surface-map.md` — `build`'s row. `docs/product/approval-model.md`
   — the `feature_build_pr` gate is now the merge gate and is preceded by a `test_plan` admission when QA
   is ratified. `docs/product/hitl-decision-model.md` — the QA row reflects that the agent may draft and
   only a human signs. `docs/status/plugin-packaging.md` — a dated entry.

## Evaluation Criteria

- **Conditional `ux_intent`, both directions.** Two seeded dossiers, identical but for the ratified set:
  with `ux_designer` and no `ux_intent` packet ⇒ build exits non-zero naming `ux_intent`; without
  `ux_designer` and no `ux_intent` packet ⇒ build proceeds. Show both exit codes.
- **`feature_spec` is still unconditional.** `agent-cli build --task-file X` with no `--packet-id` and
  no `--dossier-id` exits non-zero. A dossier whose ratified set is **empty** still requires
  `feature_spec` and refuses without it. **Review Note 5 — show both.**
- **The self-check drafts a `test_plan`.** A build on a dossier ratifying `qa_test_owner` leaves exactly
  one `test_plan` row with `producer='agent'`, `produced_by='feature_build'`, `status='draft'`,
  `signed_by IS NULL`, and a non-empty `cases`. Show the row.
- **The merge gate refuses, and leaves no gate behind.** Same run, `test_plan` unsigned: exit non-zero,
  the diagnostic names `test_plan` and `qa_test_owner`, and `SELECT * FROM approvals WHERE type =
  'feature_build_pr'` for that run returns **zero rows**. Show the query and its empty result.
- **The merge gate passes on a signed plan.** Sign that `test_plan` as a human, re-run: exit 0, exactly
  one `feature_build_pr` approval created. Show both.
- **Unratified QA means no check.** A dossier without `qa_test_owner`: the build creates
  `feature_build_pr` with no `test_plan` in existence. Show it.
- **The check is not at Step 0.** Assert by ordering: on a passing run, the `test_plan` row's
  `created_at` precedes the `feature_build_pr` approval's, and a run whose build fails before producing
  a diff never reaches the merge-gate check. **Review Note 4.**
- **No new approval type.** `git diff` shows no addition to `DOSSIER_GATE_TYPES` or to the approval-type
  dispatch in either backend. `grep -rn "merge_gate\|merge-gate" agent_monitoring/` → no new approval
  type string.
- **No hosted-side guard.** `git diff agent_monitoring/api/_helpers.py` shows no new refusal in any
  `_approve_*` handler.
- **Never refuse on yellow.** A yellow feature (a `test_plan` declared `absent` by a human) builds
  normally and opens its PR gate. `grep -rn "compute_yellow" agent_core/` → no matches.
- **Still exactly one validation function.** `grep -rn "def require_admitted_packet" agent_core/` → **1**.
- **`claude plugin validate claude_plugin --strict`** → passes, exit 0.
- **`uv run pytest`** at or above the recorded baseline, exit 0. Report both counts.
