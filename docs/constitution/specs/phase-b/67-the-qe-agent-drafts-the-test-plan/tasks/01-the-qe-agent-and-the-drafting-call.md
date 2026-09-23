# Task 01 — The QE agent and the drafting call (session A)

**Spec:** [phase-b/67](../spec-plan.md) · **ADR:** [0200](../../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) (§1–§3), [ADR 0201](../../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md) §1 · **Depends on:** nothing — this is the first task of the spec · **Migration:** none

## ⚠️ Before you start

Read, in this order, before any edit:

1. **ADR 0200 in full**, and ADR 0201 §1. Two settled decisions a coding model will be tempted to
   re-litigate at 2 a.m.:
   - **The regex is deleted, not kept as a fallback.** No flag, no `except: use the regex`, no
     "temporarily" branch. A silent regex fallback launders unreasoned output back in behind an
     agent label — ADR 0201 §1 names it the wrong answer, and this task file does not offer it.
   - **The packet shape does not change.** `test_plan` keeps `required=("cases",)`;
     `optional_fields` widens to `("coverage_notes", "plain_summary")` — the ADR 0114 payload-key
     precedent, nothing more. No seventh type, no new column, no migration.
2. The spec's §Verified Decisions VD1–VD9 and §Review Notes 1–2 (the skip/recycle asymmetry and
   the sibling-error rule — both are traps).
3. The code you are changing: `agent_core/cli/plan_build.py:77–110` (the regex you delete) and
   `:901–957` (the block you rewire); `agent_core/agents/feature_build.py` (the BaseAgent
   conventions you follow); `agent_monitoring/packet_types.py:121–137` (the type spec you widen).
4. **Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest` — expect
   `691 passed, 12 skipped`. If it differs, say so in the implementation log before editing rather
   than absorbing the difference. **No new tests** (K7) — the criteria below are verified with the
   existing suite, CLI output and grep signals.
5. Record the baseline in `docs/status/phase-b-implementation-log.md` **after** the work (one
   appended entry, A3) — never rewrite an earlier one.

## Steps

1. **Create the QE agent** — `agent_core/agents/qa_engineering.py`, class `QeAgent(BaseAgent)`:
   - On the `LLMClient` protocol seam (A6); provider/model config-only; class-D per the
     workload-class table (VD2 — do not hardcode a model).
   - One public `execute(...)`-style entry point taking: the admitted feature-spec payload
     (`spec_markdown`, `summary`, `acceptance_criteria` if present), the build's patch text, the
     dossier's Feature Brief + composed log (the U15 read path), and a **deterministic, LLM-free
     listing** of the repo's existing test layout (test file paths / test directories — a listing,
     never file contents wholesale).
   - Returns the parsed payload fields: `cases` (list of `{name, description, source}`-shaped
     entries — **every case names the spec section or acceptance criterion it tests**, VD3),
     `coverage_notes` (covered / deliberately not covered / what the signer should look at), and
     `plain_summary` (one paragraph).
   - A malformed or empty reply **raises at the client** (ADR 0122 §4's posture) — the caller
     decides fail-open; the agent never returns a fake case to look whole.
   - Prompt directory `agent_core/prompts/test_plan/`, behavioural rules authored once and
     rendered (ADR 0106). The prompt encodes VD3's case contract and ADR 0199's purposeful-question
     rule for the questions it may tag (it asks rarely — most features need none).
2. **Widen the packet type** — `agent_monitoring/packet_types.py` `test_plan`:
   `optional_fields=("coverage_notes", "plain_summary")`. The docstring's producer note changes
   from "Feature Build's self-check DRAFTS it" to "the QE agent drafts it, runtime-side, in the
   build's self-check" — `producer_persona_or_agent`, `producer_call_site`,
   `consumer_call_site` all stay exactly as they are (ADR 0200 §3).
3. **Rewire the call site** — `cmd_build`'s self-check block (`plan_build.py:901–957`), same
   conditions, same guards:
   - Replace the `_derive_test_cases_from_patch(result.patch)` call with the `QeAgent` call. The
     packet it writes: `type="test_plan"`, `producer="agent"`, **`produced_by="qe"`**,
     `subject_type="dossier"`, `subject_id=dossier_id`, `status="draft"`, payload =
     `{cases, coverage_notes, plain_summary, _recycle_action, _recycle_argv}` — the two recycle
     keys byte-identical to today's stash (VD5; Review Note 1: keep the recycle-vs-skip asymmetry
     exactly as it is).
   - Both the recycle supersede path and the create path carry the new payload.
   - **Delete `_derive_test_cases_from_patch`** and its filler case — the function, not just the
     call. Grep-verify zero references remain (step 6).
4. **The failure contract** — wrap the drafting call so a failure (exception or the client's raise)
   leaves, per ADR 0201 §1:
   - **No packet** (neither created nor superseded).
   - **`test_plan_error`** on the build result — a sibling of `self_check_error`, never merged
     into it (Review Note 2) — recorded in the run context, printed by `cmd_build` as
     `Test plan NOT drafted: <reason>` (its own line, beside the existing self-check line), and
     carried into the PR body where `self_check_error` goes.
   - Exit code and the merge-gate block are **unchanged**: VD9's admission is the backstop and
     needs no new code — verify it by behaviour in step 6, not by editing it.
5. **The brief append** — in the same worker, after a successful draft: one
   `db.append_dossier_feature_brief` entry (ADR 0195's same-call contract) saying what the QE plan
   decided about coverage (the notes' one-line form) and what it asks (empty when it asks nothing
   — ADR 0199's purposeful rule). **Never** a second ledger, never a packet-payload duplicate of
   the brief. The append fails open like every brief append: a failed append is logged, never
   blocks the draft or the gate (ADR 0194 §2's posture).
6. **Docs reconcile** — the rows VD9 names: `map/03` R4 rows 7a/7b (producer identity, the marker,
   the brief append), `map/01`'s agent row (the seventh member), `map/04` if the payload's
   `plain_summary` key needs its data-contract row, `docs/architecture/blocks/README.md` + a short
   `docs/architecture/blocks/qa-engineering.md` row (what the agent does — discovered by
   `registry.py` like the others). Run the docs_sync hook's reconcile set (A4).

## Evaluation Criteria

Verify each with the real signal before session B starts; paste the outputs into the
implementation log.

1. **The regex is gone.** `grep -rn "_derive_test_cases_from_patch\|tests included in the implementation diff" agent_core/ claude_plugin/ tests/` → **no matches**.
2. **The seventh agent registers.** `uv run python -c "from agent_core.agents.registry import get_agent_registry; rs = get_agent_registry(); print([r['name'] for r in rs])"` → the list includes `qa_engineering` (and the six existing names, none removed).
3. **The type spec widened, shape intact.** `uv run python -c "from agent_monitoring.packet_types import PACKET_TYPES as p; t = p['test_plan']; print(t.required_fields, t.optional_fields)"` → `('cases',) ('coverage_notes', 'plain_summary')`.
4. **A drafting run drafts an agent-shaped packet.** On a seeded dossier with `qa_test_owner` ratified (existing test fixtures / seeding commands from phase-d/22 `tasks/03`'s harness), a run of `uv run agent-cli build --packet-id <spec> --task-file <task.md> --dossier-id <id> --repo-path <repo>` with a live or stubbed class-D client leaves **exactly one** `test_plan` row for the subject with `producer='agent'`, `produced_by='qe'`, `status='draft'`, a `cases` list that is **non-empty with every case naming a spec section or acceptance criterion**, non-placeholder `coverage_notes`, and a non-empty `plain_summary`. Paste the packet JSON.
5. **The failure contract, as a named command's observable output.** Same run with the drafting client forced to raise (stub raise or unreachable provider): the command prints `Test plan NOT drafted: …` on its own line, **no `test_plan` row exists** for the subject, the run context carries `test_plan_error`, and — because VD9 needs no new code — the same run still refuses the merge gate: exit non-zero on the unsigned-`test_plan` admission check with the four-part diagnostic naming `test_plan` and `qa_test_owner`, and **no `feature_build_pr` approval row**. Paste both the stdout lines and the approvals query result.
6. **The brief got its append.** After criterion 4's run, `db.get_dossier_feature_brief` for the dossier shows exactly one new entry from this run naming coverage (paste it); the ledgers it must not duplicate (`dossier_learnings`, U13 decision rows) are untouched by this code path (grep the new module for their write helpers → no matches).
7. **The suite is green and unchanged in count.** `uv run pytest` → `691 passed, 12 skipped` (or the baseline you recorded in Before-you-start, unchanged — no new tests, K7; an existing test that asserted the regex's filler-case behaviour is updated to the new decision and named in the log — never deleted to go green).
8. **Plugin still validates** (if any `claude_plugin/` surface was touched — it should not be in this task): `claude plugin validate --strict claude_plugin` → passes.
