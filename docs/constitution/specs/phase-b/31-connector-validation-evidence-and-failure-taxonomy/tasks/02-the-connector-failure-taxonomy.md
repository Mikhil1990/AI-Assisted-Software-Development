# R13 · tasks/02 — The connector failure taxonomy

## ⚠️ Before you start

- `tasks/01` must be done and verified: the storage for a class exists and is nullable.
- Read [ADR 0081](../../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
  §3, §4 and §5, and this spec's [§Review Notes](../spec-plan.md#review-notes) 2, 3, 5, 9.
- Read [the playbook](../../../../../roadmap/connector-experience-playbook.md) §3 (*A failure class the
  response does not name*) and §6 items 5–6, plus the GCP field record §6.5. The `SERVICE_DISABLED`
  finding is live evidence, not a hypothesis.
- **This task gates a security claim.** `is_evidence_of_least_privilege` decides whether the product
  is allowed to tell a customer "we cannot read this". Getting it wrong renders a false security claim
  in the customer's own UI. Treat it as the most important function in the unit.
- **Deterministic only.** No `LLMClient`, no model, no heuristic that cannot be unit-tested. VD5.
- K7: ask before adding tests. This task is almost entirely classification logic, so a table-driven
  test over real captured provider strings is the natural verification — ask first.

## Steps

1. **Define the taxonomy** as a frozen enum in `agent_core/`, next to `cloud_credentials.py` and
   importable without it, with exactly the ten classes of ADR 0081 §3: `not_propagated`,
   `service_disabled`, `permission_denied`, `principal_not_found`, `resource_conflict`,
   `scope_mismatch`, `over_privileged`, `input_invalid`, `platform_error`, `unclassified`. Name them
   in connector-generic terms — nothing in the enum or its docstrings may be cloud-specific, because
   the ticketing, docs and observability families adopt it later.

2. **One classifier, three cloud-specific input adapters.** A single deterministic
   `classify(...)` maps a structured observation — provider, operation, provider error code, HTTP
   status, message text — to a class. Per-cloud knowledge (AWS error codes, GCP `reason` fields,
   Azure ARM codes) lives in per-cloud tables that feed it, **not** in branching scattered through
   the three validators.

3. **Prefer the provider's structured code over its prose.** GCP returns a `reason` (`SERVICE_DISABLED`,
   `IAM_PERMISSION_DENIED`), AWS an error `Code` (`AccessDenied`, `AlreadyExistsException`), Azure an
   ARM `code`. Match on those first; message-text matching is a documented fallback, never the primary
   path, and every fallback pattern carries a comment naming the observed string it came from.

4. **Wire all three validators.** `validate_aws_grant`, `validate_gcp_grant` and
   `validate_azure_grant` attach a class to each failing check and set the outcome's top-level class.
   **The provider's raw text is carried alongside, always** — never replaced by a paraphrase, never
   dropped once classified.

5. **Over-privilege maps to one class from two signals.** Azure's structured `write_capable_roles`
   and the AWS/GCP prose warnings both produce `over_privileged`, so one code path renders both
   (Review Note 2). The grant still activates — VD5(d), never blocked.

6. **`is_evidence_of_least_privilege(observation) -> bool`.** True **only** for `permission_denied`.
   `service_disabled` returns False; so does everything else. Give it a docstring that states why —
   a `SERVICE_DISABLED` denial is byte-identical on an over-privileged account and therefore proves
   nothing.

7. **`unclassified` stays reachable.** No default-to-nearest-match. An unrecognised failure is
   `unclassified` and the surface shows the provider's exact text with an explicit statement that we
   do not recognise it.

8. **Persist and expose.** The class is stored by `tasks/01`'s columns and returned by the read and
   validate routes. `CloudGrantCard` keys its message on the class rather than on message text, and
   the `service_disabled` case shows the exact `gcloud services enable …` remediation line.

9. Reconcile the doc sections the hook names, plus
   [`map/04-data-contracts.md`](../../../../product/map/04-data-contracts.md) (the class is now part
   of the contract) and the playbook §3/§6 items now settled.

## Evaluation Criteria

1. The enum contains exactly ten members, matching ADR 0081 §3 name for name. A test asserts the set
   equals the literal expected set, so adding a member fails until deliberately updated.
2. `is_evidence_of_least_privilege` returns `True` for `permission_denied` and `False` for all nine
   others — asserted member by member, not by sampling.
3. A GCP observation carrying `reason="SERVICE_DISABLED"` on a `403` classifies as `service_disabled`;
   one carrying `IAM_PERMISSION_DENIED` on the same status classifies as `permission_denied`. Same
   HTTP status, different classes.
4. The `service_disabled` path yields an exact enable command containing
   `iamcredentials.googleapis.com` for the exchange failure. It is emitted regardless of feature
   scope — that API belongs to the mechanism, not to any scope, so no scope-derived list implies it.
5. An observation with an unrecognised code and unrecognised text classifies as `unclassified`, and
   the outcome still carries the original text verbatim (assert byte equality against the input).
6. An AWS `warnings` entry describing a `ReadOnlyAccess`-style over-grant produces `over_privileged`
   with an **empty** `write_capable_roles` — proving the AWS/GCP prose path works without the
   Azure-only structured field (Review Note 2).
7. `grep -rn "LLMClient\|llm\|anthropic\|fireworks" agent_core/<taxonomy module>` returns nothing.
8. `grep -rn "aws\|gcp\|azure\|cloudformation\|gcloud" <the enum's own definition>` returns nothing —
   the taxonomy itself is connector-generic (per-cloud tables live elsewhere and may name clouds).
9. A validate run against each of the three cloud stubs stores a non-null class on the grant row;
   show the three rows.
10. `uv run pytest` — count before and after, no regression. Frontend `npx tsc -b && npm run build`
    exits 0.

## Out of scope for this task

Remediation text authored by a model (R15 T1), the knowledge base and web lookup (R15), the panel
redesign and evidence panel layout (R14), the AWS names and signed URL (`tasks/03`), applying the
taxonomy to non-cloud connectors.
