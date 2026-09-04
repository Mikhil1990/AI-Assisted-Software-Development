# R15 · tasks/03 — T2 re-render and T3 escalation

## ⚠️ Before you start

- `tasks/01` and `tasks/02` must be done and verified.
- Read [ADR 0083](../../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
  §1, §3, §5 and this spec's [§Review Notes](../spec-plan.md#review-notes) 1, 3, 7.
- Read [ADR 0064](../../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)
  and how R11 opens a `pr_review` row (`cli.cmd_impact_pr`). **You are adding a second producer to an
  existing gate, not building a gate.** No new approval type, no migration.
- **T3 is the only tier that touches the product itself.** A merged renderer change reaches every
  customer's security artifact, which is exactly why it is the wrong thing to automate. It never
  merges and never deploys.
- **T2 re-renders for one grant only**, and the grant drops to `pending` — the deployed role does not
  change until the customer re-runs the artifact. Presenting a re-rendered artifact as though it had
  taken effect is the same class of lie as widening scopes in our UI.
- K7: ask before adding tests.

## Steps

1. **T2 trigger conditions.** `scope_mismatch`, `resource_conflict`, `input_invalid`, and a
   provider-shape change the pass identifies. Nothing else re-renders.

2. **T2 is deterministic.** The model decides *that* a re-render is warranted and *which* parameters
   are wrong; the artifact comes from `render_aws_cloudformation_template`, `render_gcp_grant_template`
   and `render_azure_grant_template` from structured values. **No model-authored template, policy or
   role binding, ever.**

3. **Show the diff and demote.** Present the corrected artifact against the one the customer ran, say
   plainly that nothing changes until they re-run it, and drop the grant to `pending`. The audience and
   `external_id` are **not** re-minted — that would invalidate the stack they already deployed.

4. **T3 trigger.** The pass concludes the failure is ours: our renderer is now wrong because a provider
   changed something. This is a judgment the model may make (VD5 permits it) and a human ratifies.

5. **T3 output.** One PR against this repository with the proposed renderer change and the evidence
   for it, plus one `pr_review` approval row routed to the **sre_ops** persona slot, the way
   [ADR 0074](../../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md)
   routes release sign-off. Reuse R11's machinery unchanged.

6. **Dedup and rate-limit.** One failure signature ⇒ one open escalation, however many orgs hit it.
   A provider change breaks everyone simultaneously; build this before the first live failure, not
   after (Review Note 7). Rate-limit escalations per window regardless of signature as a backstop.

7. **Never merge, never deploy.** No auto-merge, no branch protection bypass, no deployment trigger.
   A human decision publishes, per ADR 0064.

8. **Grow the knowledge base from T3.** An approved escalation is how a new failure signature enters
   the KB — that is what closes the loop between "a provider changed" and "the next customer gets an
   instant answer."

9. Reconcile the doc sections the hook names, plus
   [`map/03-runtime-flows.md`](../../../../product/map/03-runtime-flows.md) (the escalation flow) and
   [`docs/product/hitl-decision-model.md`](../../../../../product/hitl-decision-model.md) if the
   `pr_review` producer list is enumerated there.

## Evaluation Criteria

1. A `scope_mismatch` failure produces a re-rendered artifact from the **renderer**, byte-identical to
   what the renderer produces for those parameters. Assert equality against a direct renderer call.
2. With the model stubbed to return template text in every field, the re-rendered artifact is still
   the renderer's output and the model's text appears nowhere in it. Review Note 3.
3. After a T2 re-render the grant's status is `pending` and its `audience` and `external_id` are
   unchanged. Show the row before and after.
4. The T2 surface states that nothing changes until the customer re-runs the artifact. Assert on the
   rendered text.
5. A T3 escalation creates exactly one `pr_review` approval row of the **existing** type. `git diff`
   shows **no** new migration and no new approval type. This is a required criterion.
6. The approval is routed to the sre_ops slot; a non-sre_ops user cannot resolve it. Show the refusal.
7. Ten failures from ten different orgs with the **same** signature produce **one** open escalation and
   one PR. Show the count.
8. The rate limit holds when signatures differ: N failures with distinct signatures inside one window
   produce at most the configured number of escalations.
9. `grep -rniE "merge|auto_merge|automerge|deploy|publish" <the escalation module>` shows no merge or
   deploy path. ADR 0064.
10. An approved escalation adds its signature to the KB, and a subsequent identical failure is answered
    from the KB with no lookup. Show the two runs.
11. `grep -rniE "assume_role|put_role|create_role|set_iam_policy|role_assignment|az role assign" agent_core/ | grep -v test` shows **no write verb introduced by this unit** — the Track C
    grep-test pattern. Review Note 1.
12. `uv run pytest` — count before and after. Frontend build exits 0 if the surface changed.
13. The log states whether a T3 escalation was exercised end to end against a real repository, or only
    against a stub, and whether any live provider change was observed.

## Out of scope for this task

Any write to a customer's cloud; merging or deploying a T3 PR; a new approval type or gate;
auto-applying fixes on our side without asking; promoting the pass to an agent; classification.
