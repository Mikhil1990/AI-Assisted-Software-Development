# 0097. The policy-guardrail writer stops writing git; `policy_guardrail_pr` is retired loudly, not silently

**Status:** Accepted — **built** (unit D9 `tasks/06`, 2026-09-06 — the guardrail writer appends to the hosted repo profile; `policy_guardrail_pr` retired)
**Date:** 2026-09-05
**Supersedes the write path of:** [phase-3/05](../constitution/specs/phase-3/05-policy-guardrail-flow/spec-plan.md)
`tasks/02` — the approval flow, the payload and the human gate survive; the branch → commit → push →
pull-request half does not.
**Builds on:** [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
(the document this writer edits is no longer in git).
**Narrows:** [ADR 0089](0089-the-t3-escalation-git-gh-side-effects-are-an-injectable-publisher-off-by-default.md)
— its recorded residual risk ("`_write_guardrail_rule_locked` still does its own `checkout -b` against
the live tree… out of scope here") is closed by removing the path rather than by hardening it.
**Scopes:** unit **D9**; spec [phase-d/18](../constitution/specs/phase-d/18-repo-profile/spec-plan.md).

## Context

`agent_monitoring/api/_helpers.py::_write_guardrail_rule_locked` is **shipped, working code**. On
approval of a `policy_guardrail` candidate it creates a branch in the customer's checkout, appends the
rule to `constitution/product/product-rules.md`, runs a `ProductRules` parse in place of a test
command, commits, **pushes to `origin`**, opens a pull request via `gh`, and then chains a second
approval of type `policy_guardrail_pr` to gate the merge.

[ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
removes its target: `constitution/product/product-rules.md` is no longer a file in the customer's
repository. Two branches were open — make it a hosted-document update, or keep it as the single
sanctioned git write. **The second is foreclosed by the same decision set**: push scope is required
nowhere, and "we write nothing into a customer's git" admits no per-feature exception. Keeping this
one path would re-require the credential half that the hosted decision deleted.

The second approval is the part that must not be lost quietly. `policy_guardrail_pr` is a live
approval type with a notification, a resolver branch and rows in customer databases.

## Decision

### 1. The writer becomes a hosted repo-profile update

On approval of a `policy_guardrail` candidate, the rule is appended to **section 3 (*Only true here*)
of the hosted repo profile** for the connection the incident came from, producing a new content-hash
version ([ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
§4). No branch, no commit, no push, no `gh`. The next run materializes the new version into the
working tree like any other.

**The approval that already exists is the gate, and it is the only one.** A human approved the
candidate rule; that decision is what authorises the write. The write itself can no longer fail in the
ways the git path could, so `GuardrailWriteResult`'s `write_failed` status survives only for a genuine
store failure.

### 2. `policy_guardrail_pr` is retired **loudly**

- **No new `policy_guardrail_pr` rows are created.** The chaining branch in
  `_approve_guardrail_approval` is removed; the `policy_guardrail` approval resolves as `approved` and
  the run completes there.
- **The type stays readable.** Existing rows in customer databases must still list, render and
  resolve. Nothing is deleted, no migration rewrites history, and the SPA keeps rendering the type.
- **The reason is recorded in three places** — this ADR, the spec's *Verified Decisions*, and a
  docstring at the removed chaining site — so a future session finds the decision rather than the
  absence.

**Why the second gate does not survive the move.** Its only job was "review this pull request before
it merges." There is no pull request. Re-creating an equivalent hosted gate would also contradict
[ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
§5 — the customer edits the profile freely, with no approval in the way — and would add a third
mandatory human touchpoint against
[ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)'s cap of
two.

### 3. `ProductRules` is retargeted and simplified, not deleted

`agent_core/context/codebase_map.py::ProductRules` reads the rules file and
`extract_rules_for_files` keyword-matches headings and lines, falling back to the Guardrails section
and capping at 100 lines. Against an ~80-line profile in which **every line is relevant**, extraction
is worse than useless: the honest implementation is *return the file's lines*.

- **The class stays.** It keeps path resolution and safe-read in one place, and
  `ProductUnderstandingAgent`'s call site (`product_understanding.py:210`) keeps its `List[str]`
  contract unchanged. Deleting it would scatter both.
- **It retargets** to the collision-resolved `.sdlc-agent/AGENTS.md` and **collapses** to returning the
  document's lines. The `files` argument is retained for signature compatibility and documented as
  unused; the 100-line cap and the Guardrails fallback go.
- **`templates/pu_context.py:57` carries a second implementation of the same function** and collapses
  identically, in the same change. It is a shipped GitHub-Action template, imported nowhere in-tree,
  which is exactly why it drifts if left behind.
- **The parse check disappears with the git path.** It stood in for a test command before a commit;
  with no commit there is nothing to gate.

## Rejected alternatives

- **Keep it as the one sanctioned git write.** Rejected — it re-requires push scope, which the hosted
  decision removed everywhere, and "one exception" is how a boundary becomes a convention.
- **Delete the `policy_guardrail` flow entirely.** Rejected — the flow's value (an incident proposes a
  durable local rule, a human approves it) is unchanged and is *better* served by a hosted document
  than by a pull request that merges at roughly half the human rate.
- **Keep `policy_guardrail_pr` and point it at a hosted diff.** Rejected — a second gate contradicts
  ADR 0096 §5 and breaks the two-touchpoint cap.
- **Delete `ProductRules` and hand Product Understanding the file whole.** Rejected — it moves path
  resolution and error handling into the agent and changes a call site this decision has no reason to
  touch.

## Consequences

- `_write_guardrail_rule_locked` loses `git checkout -b`, `git add`, `git commit`, `git push` and
  `_run_gh`; `_write_guardrail_rule`'s `RepoLock` is no longer needed for it, since nothing touches
  the working tree.
- `GuardrailWriteResult`'s `branch` and `pr_url` fields become vestigial for this path. They are left
  in place rather than removed, because `code_correction_pr` still populates the same shape.
- **[ADR 0089](0089-the-t3-escalation-git-gh-side-effects-are-an-injectable-publisher-off-by-default.md)'s
  recorded residual risk is closed**, and the corresponding row in
  [11 — Risks & technical debt](../architecture/11-risks-and-technical-debt.md) is struck.
- `docs/constitution/product/map/` rows for the guardrail write path and the `policy_guardrail_pr`
  approval type are updated — this is a surface and contract change, so the map edit is mandatory.
- **K7 applies:** no tests are added unless asked. `_write_guardrail_rule_locked` is reached by no
  existing test today, and that does not change here.
