# 0089. The T3 escalation's git/`gh` side effects are an injectable publisher, off by default

**Status:** Accepted
**Date:** 2026-09-04
**Unit:** — (defect fix on unit R15) · stream `deployment`
**Bound by:** [ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
§5 (T3 escalates through a PR against **our** connector renderers, behind an sre_ops `pr_review` gate)
and [ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) (the platform never
merges and never deploys a PR it opens). This ADR changes **how** the escalation PR is produced, not
whether it is produced or who gates it.

## Context

`agent_monitoring/api.py::_open_connector_escalation_pr` (unit R15 `tasks/03`) opened the escalation
PR by shelling out, from a hosted FastAPI request handler, directly against the repository the
process is running from:

```
git checkout -b <branch>   →   git add -A   →   git commit   →   git push -u origin <branch>   →   gh pr create
```

with `repo_root = AGENT_PLATFORM_REPO_ROOT or Path.cwd()`.

It reached production behaviour through the normal test suite. `tests/agent_monitoring/test_cloud_grants.py::test_validate_marks_a_failing_read_invalid_and_names_the_scope`
POSTs to `/api/orgs/org-x/cloud-grants/aws/validate` with a stubbed AWS read failure. That is a
non-`active` outcome, so `_attach_connector_t2_t3` runs; the failure classifies as `unclassified`
(not one of `RENDER_TRIGGER_CLASSES`), so `connector_escalation.judge_escalation` is called with a
real `LLMClient` whenever one resolves — which it does on any machine with model credentials
configured, because `external_lookup_enabled()` **defaults to `true`**. The model then
**non-deterministically** returns `verdict == "renderer_bug"`, and T3 fires for real.

Neither backstop stops it in that context: `find_open_connector_escalation` and
`count_recent_connector_escalations` both read the test's fresh per-`tmp_path` database, so the
cross-org dedup and the rate limit are always empty. The only thing gating the side effect is the
model's non-determinism — it fired on 1 of 5 full-suite runs on 2026-09-04, left a real commit
(`ad9dec0`) and pushed branch on `origin`, opened a real PR (#1), and — because nothing switched the
working tree back — stranded every later commit in that session on the created branch, violating
`N18`.

Three distinct defects:

1. **A test run mutates real git history and pushes to a real remote.**
2. **`git add -A` commits the entire working tree**, not just the evidence file — `ad9dec0` swept in
   an unrelated, itself-test-mutated `data/agent_history.jsonl`.
3. **The primary working tree is left checked out on the created branch.** `_open_connector_escalation_pr`
   never returns it to the prior ref. This is intrinsic to a `checkout -b` against the live tree, not
   an omission that can be patched with one more command safely under concurrency.

`_write_guardrail_rule_locked` in the same module has the same `checkout -b` + `git add -A` shape and
is only safe today by accident — nothing in the suite drives its trigger.

This is a seam question under `K1`: a hosted request path that mutates its own deployment's working
tree and pushes to its origin is a new dependency of the API on the git state of the host. Hence an
ADR rather than an inline fix.

## Decision

**The git and `gh` side effects of a T3 escalation are performed by an injectable publisher object,
resolved once at app construction, whose default is a no-op.**

1. **`ConnectorEscalationPublisher` (the base) is a no-op.** Its `publish(...)` returns `None`. A
   `None` result is already the "PR could not be opened" path in `_maybe_escalate_connector_failure`
   (`{"status": "pr_open_failed"}` / now `"disabled"`), so with the default publisher a validate
   call builds the evidence, runs the dedup/rate-limit queries, and returns — touching no repo, no
   remote, no `gh`. This is what the test suite gets.

2. **Production opts in with one env var.** `create_app` sets
   `app.state.connector_escalation_publisher` to `_GitWorktreeEscalationPublisher()` when
   `AGENT_PLATFORM_ESCALATION_PUBLISH` is `1｜true｜yes｜on`, else the no-op base. The hosted
   deployment sets it; nothing else does.

3. **The real publisher never touches the primary working tree.** It creates a detached `git
   worktree` in a temp directory off `repo_root`, writes the single evidence file there, `git add`s
   **that path only**, commits, pushes the branch, runs `gh pr create` with that worktree as its
   cwd, and removes the worktree. `repo_root`'s `HEAD` and index are never read or written. Defect 3
   cannot recur because there is no `checkout -b` against the live tree.

4. **`git add` is always path-scoped.** In the escalation publisher and in
   `_write_guardrail_rule_locked`, `git add -A` becomes `git add <the one file this operation
   wrote>`. Defect 2 cannot recur.

5. **The plane split from [ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
   is unchanged.** `agent_core/connector_escalation.py` still makes no git/`gh`/cloud call; every
   write still lives in `agent_monitoring/api.py`. The publisher is a new object *in `api.py`*, not a
   new module seam.

`AGENT_PLATFORM_REPO_ROOT` keeps its meaning (the checkout the escalation targets) and is now only
consulted by the real publisher.

## Consequences

- The default install — and every test — no longer has a code path from an HTTP request to `git
  push`. T3's evidence-building, dedup, rate-limit and `pr_review` creation are all still exercised;
  only the irreversible outward step is gated.
- `_maybe_escalate_connector_failure` gains a terminal `{"status": "disabled"}` when the publisher is
  the no-op and returns `None` before any approval row is created. Callers already tolerate a
  non-`"escalated"` status.
- A hosted operator who wants T3 to open PRs must set `AGENT_PLATFORM_ESCALATION_PUBLISH` **and**
  provide a checkout with a writable `origin` and an authenticated `gh`. Absent either, T3 degrades
  to "classified, deduped, not published" — the same fail-open posture the rest of the pass has.
- `_write_guardrail_rule_locked` still does its own `checkout -b` against the live tree. That path is
  not reached by any test and is out of scope here; its `git add` is narrowed as part of this change,
  and the residual tree-switch risk is recorded in
  [11 — Risks & technical debt](../architecture/11-risks-and-technical-debt.md) for a later pass.
- K7: no tests were added in the fixing session. The existing suite (524 passed) is the regression
  signal — the escalation path can no longer fire from it.

## Alternatives considered

- **Tune the gate (require `external_lookup_enabled` to be explicitly on, or a stricter class
  filter).** Rejected: the side effect is irreversible and the trigger is a non-deterministic model
  verdict — no gate value makes "a test pushed to origin" acceptable. Off-by-default removal of the
  side effect is the only safe posture.
- **Monkeypatch `run_command` / `_run_gh` in the test.** Rejected: it fixes one test, not the class
  of defect, and leaves the next test that hits `/validate` exposed.
- **Keep `checkout -b` on the live tree and add `git checkout -` afterward.** Rejected: not safe
  under a second concurrent request, and still leaves a window where the tree is switched. A detached
  worktree has neither problem.
