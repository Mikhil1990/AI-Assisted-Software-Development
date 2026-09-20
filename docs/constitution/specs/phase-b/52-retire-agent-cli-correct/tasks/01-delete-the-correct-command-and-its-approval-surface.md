# tasks/01 — Delete the `correct` command and its approval surface

**Spec:** [phase-b/52](../spec-plan.md) · **Governing ADR:** [0180](../../../../../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md)
· **Depends on:** nothing — this is the first task · **No migration, no new tests (K7).**

## ⚠️ Before you start

- Read ADR 0180 **in full** — its Reference-sweep table is this task's worklist, and its §Decision
  items 1–4 are closed decisions: do not re-derive them, do not take a cheaper branch.
- Read the spec's §Review Notes. Note 1 is the trap: `agent_core/agents/code_correction.py` holds a
  dead class **and** the authored rules **and** the governed path's apply machinery. Only the class
  goes. Note 2: the `derive_pipeline_stages` `correct` branch is a named residual — leave it.
- The skill's generated rules block is rendered from `SHARED_RULES` by
  `scripts/render_agent_rules.py` (ADR 0106 §3). Record the check's exit status before your first
  edit; it must be identical after.
- Baseline: **691 passed** (CLAUDE.md §8). The full-suite run happens **once**, at the end of
  tasks/02 (owner's instruction) — this task verifies with targeted commands and the two affected
  test files.

## Steps

1. **Delete the command.** Remove `agent_core/cli/correct.py` entirely; remove its import from
   `agent_core/cli/_main.py`, the `correct` subparser and its eleven flags (`_main.py:425–474`), and
   the `correct` example in `cmd_enqueue`'s help text (`:1022`); remove the `cmd_correct` export
   from `agent_core/cli/__init__.py:54`.
2. **Retire the dead class, keep the authored source.** In `agent_core/agents/code_correction.py`
   delete the `CodeCorrectionAgent` class and its private helpers — **keep** `SHARED_RULES`, the
   `DEFAULT_SYSTEM_PROMPT` composition, and `apply_and_propose_patch` (`:231`; `agent-cli
   apply-patch` uses it). Verify nothing else imports `CodeCorrectionAgent` before deleting.
3. **Delete the orphaned sink.** Remove `_patch_approval_sink` from `agent_core/cli/_common.py`
   (`:45`) and its `__all__` entry — its only caller was `cmd_correct`.
4. **Stop producing `code_correction_pr`.** Remove the `"code_correction_pr"` template row from
   `agent_monitoring/notifications.py:30`; remove the type from `GATE_OWNER_PERSONA`
   (`agent_monitoring/api/_helpers.py:1606`); reword the `_approve_patch_approval` docstring
   (`:921`) and the bare-`pr_url` comment (`:4535`) so no live code path or docstring advertises the
   retired type. The bare-`pr_url` fallthrough logic itself is untouched.
5. **Verify the legacy fallback, not just the grep.** On a scratch DB: create a `code_correction_pr`
   approval directly via `db.create_approval`, then resolve it through
   `POST /api/approvals/{id}/decision` as an org admin — the `_require_gate_owner` fallback chain
   (dossier claim → org slot → admin) must resolve it without error, and as a non-owner non-admin it
   must 403. This is VD3's no-shim posture holding (Review Note 4).
6. **Shrink the tests with the surface (VD5).** Delete
   `tests/agent_core/test_cli_instrumentation.py::test_cmd_correct_creates_approval_when_pr_proposed`
   and `::test_cmd_correct_require_patch_approval_pauses_before_apply`; migrate every
   `code_correction_pr` fixture in `tests/agent_monitoring/test_db.py`, `test_api.py` and
   `test_notifications.py` to `feature_build_pr` (same `tech_lead` persona, same bare-`pr_url`
   shape — Review Note 3). No new tests.

## Evaluation Criteria

- `grep -rn "cmd_correct" agent_core/` → **0 matches**; `grep -rn "CodeCorrectionAgent"
  agent_core/ tests/` → **0 matches**; `grep -rn '"code_correction_pr"' agent_core/
  agent_monitoring/` → **0 matches**; `grep -rn "_patch_approval_sink" agent_core/` → **0 matches**.
- `grep -n "correct" agent_core/cli/_main.py` → no subparser, no enqueue-help example (the English
  word may appear in unrelated comments — inspect, don't count).
- `agent-cli correct` exits **2** with argparse's invalid-choice message; `agent-cli --help` does
  not list `correct`.
- `uv run python scripts/render_agent_rules.py --check` → **exit 0** (unchanged from the recorded
  pre-edit status).
- `uv run pytest tests/agent_core/test_cli_instrumentation.py tests/agent_monitoring/ -x -q` →
  **exit 0**, and the collected count is exactly two lower than the file's pre-edit count (the two
  deleted `cmd_correct` tests; the migrated fixtures still run).
- Step 5's scratch-DB walk-through is demonstrated with real output: admin resolve succeeds,
  non-owner 403.
- `uv run agent-cli apply-patch --help` still works (the governed apply step survived VD2).
