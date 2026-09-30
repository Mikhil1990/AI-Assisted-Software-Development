# Task 05 — "Re-run understanding" re-reads out-of-date repos first

**Spec:** [phase-b/84](../spec-plan.md) · ADR 0233 §4 (amends ADR 0141 §3) · VD10, VD11, VD12 · session C · no migration

## ⚠️ Before you start

- Sessions A and B are done.
- One job, no chaining (VD12). The click's route and its job args are unchanged.
- The re-read is the existing `cmd_onboard_repo` read — same clone, same sandbox, same map. Do not add
  a second clone path.
- A repo whose pages are all `current` is **not** re-read (Review Note 8).
- No new tests (K7); no commit or push (K8).

## Steps

1. **`cmd_onboard_repo`** gains `rewrite_stale_repo_docs` (default off; set only by step 2). With it on,
   the `repo_docs` callback runs the link check, then `write_repo_docs_pages(..., only_pages=<the stale
   page keys>)`, which rewrites only those pages and the Overview.
2. **`cmd_understand_product`** (`onboard.py:942`): before `run_understanding`, list the org's
   connections with any `stale` page; for each, call `cmd_onboard_repo` with an argparse `Namespace`
   carrying the connection's URL, `org_id`, `connection_id`, `trigger="reread"`, `reindex=True`,
   `rewrite_stale_repo_docs=True`. Collect failures (non-zero exits); a failed repo's `repo_docs` step
   says "couldn't re-read: <reason>" and its pages stay `stale`. Then run `run_understanding` as
   today. Exit 1 if any repo failed, naming each; exit as today otherwise.

## Evaluation Criteria

1. Scratch DB: personalAgent read, one page made `stale` via `tasks/02`'s criterion 4. A scratch `understand-product` run re-reads personalAgent once (onboarding_state shows a new read), rewrites only the stale pages (their `version` +1 and `commit_sha` = the new HEAD; every other page's `version` unchanged), and then completes the cross-repo pass.
2. With every page `current`, `understand-product` performs no read (no `onboarding_state` change on any connection) — log output pasted.
3. With the stale repo's URL made unreachable (scratch connection): the job still runs the cross-repo pass, the repo's `repo_docs` step reads "couldn't re-read: …", its pages stay `stale` with unchanged `commit_sha`, and the command exits `1` naming it.
4. `git diff agent_monitoring/api/_app.py` shows no change to `POST /api/products/{product_id}/understand`.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. `map/03` R22 is updated in `tasks/06`.
