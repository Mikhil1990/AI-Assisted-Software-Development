# Task 02 — The UI-touching rule and the `ui_review` gate

**Spec:** [The UI review and Security/Compliance gates](../spec-plan.md) · unit **D17** · session **B** (with `03`)
**Migration:** none. If you reach for `alembic revision` in this task, stop and report it.

## ⚠️ Before you start

- **`tasks/01` must be built and every one of its twelve Evaluation Criteria verified** — criterion 4
  in particular (the close-condition interaction), because this task adds a second gate to the same
  machinery.
- Read [ADR 0109](../../../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
  §3, §4, §5, §6 **in full**; [ADR 0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
  §4 (**the shape this task copies**); [ADR 0101](../../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
  §4 (a refusal is a diagnosis, not an error string);
  [ADR 0104](../../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §1 (why this rule may not be inferred); and the spec's **VD4, VD5, VD6, VD7, VD8, VD9** and
  **Review Notes 3, 4, 5, 6, 9**.
- **Read these before writing:** `agent_core/cli/plan_build.py` — `cmd_build`'s `qa_ratified` /
  `_admit_ratified_set(only_types=("test_plan",))` block and the `feature_build_pr` creation directly
  below it (line ~764–787). **That block is the template**: the condition, the non-zero return, the
  stderr message naming the open draft PR, and the fact that no approval is created. Then
  `agent_core/agents/feature_build.py` (what the run holds about its own diff) and
  `agent_core/context/codebase_map_project.py::CODE_SUFFIXES` (the constant style to follow).
- **`ux_intent` is not this gate and must not be reused** (VD4, Review Note 3). It is a packet
  admitted at build **start** and ratifies the input intent. If you find yourself writing a second
  `create_approval(..., UX_INTENT_GATE, ...)`, stop.

## Steps

1. **Add the frozen UI-touching rule** as a module-level constant in the execution runtime, in
   `CODE_SUFFIXES`' style: UI file suffixes (`.tsx`, `.jsx`, `.vue`, `.svelte`, `.css`, `.scss`,
   `.less`, `.html`) plus conventional UI directory segments. Give it a docstring saying it is
   **deliberately over-inclusive** and why (VD6): a false positive costs one click, a false negative
   ships UI with no review at all.
   - **No LLM, no scoring, no size threshold, no "unless it's only a test file"** (Review Note 5). Any
     narrowing needs an ADR.
2. **One predicate over the changed paths** — given the diff's changed file paths, return whether any
   matches. Deterministic, no I/O, no model. Take the paths from what the build already holds about
   its own diff; do not re-parse the PR or call the provider again.
3. **`cmd_build` opens `ui_review` when both conditions hold** (VD9): `ux_designer` is in the ratified
   set **and** the predicate is true. Persona `ux_designer`, assigned from `claims_json`, `patch_data`
   carrying the PR url and the matched paths so the reviewer knows why they were asked.
   - **Only when `--dossier-id` was given** (VD8, Review Note 9). Without it: no gate,
     `feature_build_pr` created unconditionally, exit 0, byte-for-byte as today. **Verify this
     first, not last.**
4. **Return non-zero and create NO `feature_build_pr`** (VD5). Exactly D13's shape: the draft PR
   already exists and is named in the message.
5. **The refusal is a diagnosis** (Review Note 6, [ADR 0101](../../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
   §4). The message names: the open draft PR url, that a `ui_review` gate was opened, which persona
   owes it, that persona's assignment (or that it is unassigned and an org admin may substitute), and
   what happens next — approve it and re-run, or the merge gate opens on approval per `tasks/03`.
   `"ui_review required"` is not an acceptable message.
6. **Compose with D13's `test_plan` step** (Review Note 4). Both are conditional pre-merge-gate steps
   and **neither** may let `feature_build_pr` be created while the other is unmet. Decide and state
   the order in the code comment; a feature needing both stops for whichever is unmet first, and the
   second stop still fires on the re-run.
7. **No packet type is added or edited** (ADR 0109 §3). `packet_types.py` is not touched by this task.

## Evaluation Criteria

1. **The headless path is unchanged** (Review Note 9 — verify this FIRST). `agent-cli build` with
   **no** `--dossier-id` against a UI-heavy diff: paste the exit code (**0**), the created
   `feature_build_pr` row, and `SELECT count(*) FROM approvals WHERE type='ui_review'` ⇒ **0**.
2. **The rule fires on UI paths and not on others.** Paste the predicate's result for at least six
   path sets: a `.tsx` component; a `.scss` file; a file under a UI directory segment with a
   non-UI suffix; a pure-Python diff; a docs-only diff; a mixed diff (one `.py` + one `.tsx`) ⇒ true.
   Paste the constant itself.
3. **No inference anywhere in the rule** (VD6, Review Note 5). `grep -n` the new module for
   `llm`, `client`, `model`, `score`, `threshold` ⇒ no hits in the rule's code path. Paste the grep.
   Confirm the predicate makes no network call (paste it — it should be pure).
4. **Both conditions are required.** Four dossier-bound builds, pasting the `approvals` delta for each:
   (a) `ux_designer` ratified + UI diff ⇒ one `ui_review`, **no** `feature_build_pr`, exit non-zero;
   (b) `ux_designer` ratified + non-UI diff ⇒ **no** `ui_review`, `feature_build_pr` created, exit 0;
   (c) `ux_designer` **not** ratified + UI diff ⇒ **no** `ui_review`, `feature_build_pr` created, exit 0;
   (d) neither ⇒ as (c).
5. **No draft PR is left dangling with no gate** (VD5). For case (a), paste the full stderr message
   and show it names the draft PR url, the `ux_designer` persona and its assignment. Paste the
   `approvals` table showing `ui_review` pending and **no** `feature_build_pr`.
6. **The refusal names the assignment in all three assignment states.** Paste the message when the
   `ux_designer` slot is claimed, and when it is unclaimed (it must say an org admin may substitute).
7. **The two pre-merge steps compose** (Review Note 4). A dossier ratifying both `qa_test_owner` and
   `ux_designer`, with a UI diff and **no** signed `test_plan`: the build stops, and after the
   `test_plan` is signed and the build re-run it stops again on `ui_review`. Paste both stops and
   confirm `feature_build_pr` was **never** created in either. Then satisfy both and paste the
   `feature_build_pr` row.
8. **`ux_intent` was not reused** (Review Note 3, VD4). `grep -n "UX_INTENT_GATE" agent_core/ agent_monitoring/`
   — no new `create_approval` call site. Paste the grep, and paste the `approvals` rows from
   criterion 4(a) showing `ui_review` and `ux_intent` as two distinct types on the same dossier.
9. **No packet type changed.** `python -c "from agent_monitoring.packet_types import PACKET_TYPES, verify_packet_wiring; print(sorted(PACKET_TYPES)); print(verify_packet_wiring())"`
   — six types, all resolving. `git diff --stat -- agent_monitoring/packet_types.py` ⇒ empty. Paste both.
10. **No third mandatory stop** (VD9). The empty-ratified-set dossier from `tasks/01` criterion 3 runs
    a build with a UI diff ⇒ **no** `ui_review`, `feature_build_pr` created. Paste the approvals.
11. **Test suite.** `uv run pytest` — report the real count against `tasks/01`'s closing count. No new
    tests (K7).
