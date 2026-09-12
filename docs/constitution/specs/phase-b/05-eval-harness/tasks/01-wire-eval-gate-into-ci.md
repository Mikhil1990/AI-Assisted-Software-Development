# Task 01 — Wire the eval harness into CI as a blocking, path-filtered gate

**Spec:** [phase-b/05 — Eval / Regression Harness](../spec-plan.md)
**Unit:** A4 (`agent-context`)
**Session:** one task, one session (no grouping).

---

## ⚠️ Before you start

- Read [spec-plan.md](../spec-plan.md) in full, especially §Verified Decisions (2026-09-13) — the
  five decisions below are closed, not open questions to re-litigate:
  1. Trigger scope is path-filtered (prompt/harness/fixture files), not every PR.
  2. Reuse the existing `FIREWORKS_API_KEY` secret (already in `change-impact.yml`) — do not
     introduce a new secret or a new secrets-handling pattern.
  3. The gate makes a **real** model call and is a **hard, blocking** check. Do not soften this to
     non-blocking or add a stub fallback "for safety" — that was explicitly weighed and rejected.
  4. The deterministic wiring test and the live drift check are **two separate mechanisms** — do
     not try to fold the live call into `uv run pytest`.
  5. Do not add a permanently-broken fixture case to `tests/fixtures/eval_cases/` — the "regressed
     prompt" demonstration is a temporary local edit + revert, verified once, not shipped.
- Read `agent_core/eval_harness.py`, `agent_core/cli/jobs.py::cmd_eval`, and
  `tests/agent_core/test_eval_harness.py` — the existing `StubLLMClient` pattern is what the new
  wiring test extends.
- Read `.github/workflows/change-impact.yml` and `github_action/action.yml` — the path-filter and
  secret-injection pattern to copy.
- Record the test baseline before any edit: `uv sync --extra dev --extra monitoring && uv run
  pytest`.
- **Note for the user, not a blocker to starting:** making the new CI job a *required* status check
  (so a red actually blocks the merge button) is a GitHub branch-protection setting, not a file in
  this repo — it must be set once in the repo's Settings → Branches UI (or via `gh api`) after this
  task's workflow file lands and has run green at least once. Flag this as the one follow-up step
  outside the diff; do not attempt to infer or script branch-protection changes without asking.

---

## Steps

1. **Deterministic wiring test** (`tests/agent_core/test_eval_harness.py` or a new
   `tests/agent_core/cli/test_cmd_eval.py`): add a test that exercises the same pass/fail →
   exit-code mapping `cmd_eval` uses (`0 if all(r.passed for r in results) else 1`) against a
   `StubLLMClient` returning a deliberately wrong response for the `payment-retry` fixture. This
   proves the harness-to-exit-code wiring, not prompt behavior — it must not call a live model.

2. **New workflow** `.github/workflows/eval-gate.yml`:
   - `on: pull_request: branches: [main]`, `paths:` covering `agent_core/prompts/**`,
     `agent_core/eval_harness.py`, `agent_core/agents/change_impact.py`,
     `agent_core/agents/product_understanding.py`, `agent_core/agents/incident_learning.py`,
     `tests/fixtures/eval_cases/**`, and the workflow file itself.
   - `permissions: contents: read` (no PR-write needed — this gate reports via job status, not a
     sticky comment).
   - Steps: checkout, set up Python 3.12 + `uv` (mirror `change-impact.yml`'s Python setup), `uv
     sync`, then run the eval CLI (`uv run agent-cli eval` or the module-invocation equivalent —
     check which form `cmd_eval`'s entrypoint actually resolves to) with `FIREWORKS_API_KEY:
     ${{ secrets.FIREWORKS_API_KEY }}` in `env:`.
   - No `continue-on-error: true` anywhere in the job — a non-zero exit from `agent-cli eval` must
     fail the job.

3. **Verify the gate actually gates**, using the real fixture, not a new one: temporarily edit
   whichever prompt file drives the Change Impact narrative (`agent_core/prompts/change_impact/` —
   confirm exact path by reading the agent) to something that changes its output, run `uv run
   agent-cli eval` locally with a real key, confirm `[FAIL] payment-retry` and exit code `1`, then
   revert the edit and confirm `[PASS] payment-retry` / exit code `0` again. This is the "named
   failing fixture" the done-condition asks for.

4. Reconcile docs: flip spec-plan.md's row 8 (`CI gate`) to `✅ Built`, flip its Status line, update
   `docs/constitution/product/map/` if a `docs_sync` hook names a section for the new workflow file,
   and append the dated implementation-log-equivalent entry per CLAUDE.md §9 (this unit's diary is
   the stream ledger `docs/status/agent-context.md`, not a phase implementation log — A4 is not a
   `tasks/`-grouped spec-lane build in the phase-d sense).

---

## Evaluation Criteria

- `uv run pytest` exits 0, and the new wiring test is present and passing (state the before/after
  count).
- `.github/workflows/eval-gate.yml` exists, is valid YAML, triggers on `pull_request` to `main` with
  the path filters listed in Step 2, references `secrets.FIREWORKS_API_KEY`, and has no
  `continue-on-error` on the eval step.
- The manual demonstration in Step 3 is run and its real output pasted into the implementation
  entry: `[FAIL] payment-retry` + exit `1` on the regressed prompt, `[PASS] payment-retry` + exit
  `0` after revert. This is the external signal for "a deliberately regressed prompt fails CI with
  a non-zero exit and a named failing fixture" — the actual GitHub Actions run is the stronger
  signal and should be triggered (open a throwaway PR or push to a scratch branch) if feasible in
  the session; if it isn't, say so and name the local reproduction as the fallback signal used.
- `git diff` / `git status` show only the workflow file, the test file, and the doc reconciliation
  named in Step 4 — no other source touched.
- State plainly which criteria could not be verified (e.g., no live GitHub Actions run triggered)
  rather than letting them pass silently.
