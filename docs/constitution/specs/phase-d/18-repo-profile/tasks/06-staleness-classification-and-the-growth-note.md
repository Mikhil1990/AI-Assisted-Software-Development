# Task 06 — invocation-failure classification, the growth note, and the guardrail writer

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D9 · **Governing ADRs:** [0098](../../../../../decisions/0098-repo-profile-staleness-is-an-invocation-failure-signal-riding-existing-runs.md) and [0097](../../../../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md) · **Migration:** none

## ⚠️ Before you start

- Read **both** governing ADRs in full, and the spec's Review Notes 5, 6, 7, 12 and 13 — five of the
  thirteen land in this one task.
- **Three things are decided and are not forks:** there is **no scheduler** (the check rides Code
  Correction and Feature Build, which already run these commands); a test that **ran and failed** is
  **never** a staleness signal, and ambiguity defaults to that reading; the growth check is a **note**,
  not an `approvals` row.
- **`policy_guardrail_pr` is retired loudly, not deleted.** Existing rows must still list, render and
  resolve. Only the creation site goes, and the reason is recorded in three places (this spec's
  Verified Decisions, ADR 0097, and a docstring at the removed site).
- Record `uv run pytest` before your first edit. All earlier tasks must be done.
- Read, before writing: `agent_monitoring/api/_helpers.py` — `_write_guardrail_rule_locked`,
  `_write_guardrail_rule`, `_approve_guardrail_approval`; `agent_core/context/context_bus.py::GuardrailWriteResult`;
  `agent_core/context/codebase_map.py::ProductRules`; `agent_core/agents/product_understanding.py`
  lines 180–212; and `templates/pu_context.py` lines 17–24 and 57–100.

## Steps

1. **The classifier.** One pure function taking `(exit_code, first_stderr_line)` and returning
   `uninvokable` | `ran_and_failed` | `ok`. `127` and `126` are `uninvokable`; an interpreter or script
   path that could not be resolved is `uninvokable`; a runner's own usage/collection error before any
   test executed is `uninvokable`; **everything else that is non-zero is `ran_and_failed`.** Pure,
   table-driven, no I/O.
2. **Wire it to runs we already make.** Where Code Correction and Feature Build already spawn the
   profile's test command, capture the exit code and first `stderr` line and classify. **Spawn nothing
   new**, add no trigger, add no scheduled job. A command the runs never issue is simply never checked
   — that limit is recorded in ADR 0098, not fixed here.
3. **Surface, never correct.** `uninvokable` records a `profile_command_uninvokable` note on the run
   naming the command, and flags the hosted profile. **Nothing rewrites the profile.** The fix is the
   customer's edit from `tasks/04`.
4. **The growth check**, at mirror time: `>150` lines, or any heading outside the five-section template
   (normalised heading text), produces a `profile_template_drift` note on the run saying in one line
   that a product description belongs in the brain. **No `approvals` row. No truncation. No rejection.**
   The thresholds are tripwires, and a comment at the constant must say so.
5. **The guardrail writer becomes a hosted update.** In `_write_guardrail_rule_locked`: remove
   `git checkout -b`, `git add`, `git commit`, `git push` and `_run_gh`; append the approved rule to
   **section 3 (*Only true here*)** of the connection's stored profile via `tasks/04`'s store path,
   producing a new content-hash version. `write_failed` survives only for a genuine store failure. The
   `RepoLock` is no longer needed for this path — nothing touches the working tree.
6. **Stop creating `policy_guardrail_pr`.** Remove the chaining branch in `_approve_guardrail_approval`;
   the `policy_guardrail` approval resolves `approved` and the run completes there. Leave the type's
   resolver, renderer and notification intact. Put the reason in a docstring at the removed site with
   the ADR 0097 link.
7. **`ProductRules`, retargeted and collapsed.** Point it at the resolved `.sdlc-agent*/AGENTS.md`;
   `extract_rules_for_files` returns the document's lines. **Delete the 100-line cap and the
   Guardrails fallback** — against an ~80-line document both are silent data loss. Keep the `List[str]`
   return and the `files` parameter (documented as unused) so `product_understanding.py:210` is
   untouched. The parse check disappears with the git path.
8. **`templates/pu_context.py` collapses identically** — `load_product_rules` retargets and
   `extract_rules_for_files` returns the lines. It is imported nowhere in-tree and ships in the GitHub
   Action image, which is exactly why it will be missed. **Change it in this same session.**
9. **Close ADR 0089's residual.** Strike the `_write_guardrail_rule_locked` tree-switch row from
   [11 — Risks & technical debt](../../../../../architecture/11-risks-and-technical-debt.md); it is
   closed by removal.
10. Reconcile whatever the `docs_sync` hook names; `map/` rows for the guardrail write path, the
    `policy_guardrail_pr` type and the `ProductRules` contract. Flip the spec's **Status** line to
    built. **K7: add no tests unless asked.**

## Evaluation Criteria

- The classifier returns `uninvokable` for `(127, "...: command not found")` and `(126, ...)`, and
  `ran_and_failed` for `(1, "2 failed, 40 passed")` and for every other non-zero code. Paste the table.
- `grep -n "git push\|pr create\|checkout -b" agent_monitoring/api/_helpers.py` shows **nothing** inside
  the guardrail functions.
- `grep -rn "policy_guardrail_pr" agent_monitoring/` shows the resolver and renderer present and **no**
  `create_approval` call for the type.
- Approving a `policy_guardrail` candidate produces a new `repo_profile_version` whose body contains
  the rule under *Only true here*, and **no** new `approvals` row. Show the before/after count.
- `grep -rn "constitution/product/product-rules.md" agent_core/ agent_monitoring/` returns **0**.
- `grep -n "\[:100\]\|guardrail" agent_core/context/codebase_map.py` shows neither the cap nor the
  fallback; `templates/pu_context.py` matches.
- A 200-line profile produces one `profile_template_drift` note and **no** `approvals` row.
- `uv run pytest` at or above the recorded baseline, and the spec's Status line is flipped.

## Out of scope

Any scheduler or periodic check. Auto-repairing a command from the index. Touching
`agent_monitoring/staleness.py` — it computes staleness for signed baseline sections, and the profile
is neither signed nor a section. Deleting the `policy_guardrail` flow. Adding tests (K7).

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` — as `tasks/01`, plus the **spec Status
flip** and a plain statement of anything unverified (X3 means none of this is verified end-to-end
against a private repository). Stream `agent-context`. No stream-ledger entry, no `direction-wedge.md`
line.
