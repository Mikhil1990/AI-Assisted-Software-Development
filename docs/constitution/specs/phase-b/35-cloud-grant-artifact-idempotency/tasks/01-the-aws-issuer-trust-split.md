# R17 · tasks/01 — The AWS issuer-trust / role split

## ⚠️ Before you start

- Read [ADR 0090](../../../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
  §1 in full, then [ADR 0084](../../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)
  §1 (what it already suffixed, and why the OIDC provider is the one resource it could not).
- Read `agent_core/cloud_credentials/aws.py` in full — `render_aws_cloudformation_template`,
  `aws_grant_role_name`, `aws_grant_stack_name`, `aws_grant_name_suffix` are all in scope; nothing in
  `_aws_adapter` or `validate_aws_grant` changes in this task (VD7).
- Read the panel's current AWS step in `agent_monitoring/frontend/src/components/ConnectCloud/`
  (`CloudGrantCard.tsx`, `copy.ts`) to see how R14 already renders a step from the grant row —
  the branching question below is one more step-conditional render, not a new flow.
- **This task does not detect a customer's existing AWS state.** There is no credential and no read
  access before a grant is `active` (VD2). The branching question is answered by the admin, not
  inferred.
- Record the `uv run pytest` baseline before the first edit.
- K7: the tests named in Evaluation Criteria only.

## Steps

1. **Split the template function.** Replace the single `render_aws_cloudformation_template` with:
   - `render_aws_issuer_trust_template(*, issuer_url, audience) -> dict` — a CloudFormation template
     containing **only** `VyomGridOidcProvider` (`AWS::IAM::OIDCProvider`), `ClientIdList=[audience]`,
     with an `Outputs.OidcProviderArn` exporting `{"Fn::GetAtt": ["VyomGridOidcProvider", "Arn"]}`.
   - `render_aws_role_template(*, issuer_url, audience, subject, feature_scopes, external_id="") ->
     dict` — a CloudFormation template containing **only** `VyomGridReadRole`
     (`AWS::IAM::Role`, suffixed exactly as today via `aws_grant_role_name`), taking the OIDC
     provider's ARN as a template `Parameters.OidcProviderArn` (type `String`) rather than a `{Ref:
     ...}` to a resource in the same stack, and its trust policy's `Principal.Federated` becomes
     `{"Ref": "OidcProviderArn"}`.
   - `render_aws_combined_template(...)` — the **first-connection** case: both resources in one
     stack, byte-identical in shape to today's output (Review Note 1). Implement it by rendering the
     issuer-trust template and the role template and merging their `Resources`/`Outputs`, so the two
     split functions are the only place the resource shapes are defined — never three independent
     copies.
2. **The provider-extension command.** Add `aws_add_client_id_command(provider_arn: str, audience:
   str) -> str` returning the exact
   `aws iam add-client-id-to-open-id-connect-provider --open-id-connect-provider-arn <provider_arn>
   --client-id <audience>` line, and `aws_list_providers_command() -> str` returning `aws iam
   list-open-id-connect-providers` for the admin to find the ARN.
3. **Wire the route.** `GET /api/orgs/{id}/cloud-grants/aws/template` gains a query parameter (e.g.
   `?account_state=new|existing`, admin-supplied, no default that silently picks one) branching to:
   `account_state=new` → today's combined template (Step 1's `render_aws_combined_template`);
   `account_state=existing` → the role-only template plus `aws_add_client_id_command` and
   `aws_list_providers_command` in the response body, rendered as instructions text.
4. **The panel's branching question.** Add the admin-facing question from ADR 0090 §1 ("Has this AWS
   account already been connected to VyomGrid before — by this org or another?") as a step before the
   AWS template is fetched, storing the answer only in the request (not on the grant row — a wrong
   answer must be retriable by re-asking, never a stuck state). Render the role-only artifact's
   instructions (Step 3's `existing` branch) distinctly from the combined one, including the
   provider-ARN discovery command.
5. **Keep the `EntityAlreadyExists` detection and explanation as a fallback**, unchanged from
   whatever the current validator/panel already does on that failure shape (if nothing currently
   catches it, that remains out of scope here — F4's "detect and explain" was never built and is not
   this task's job; ADR 0090 §1 makes it unnecessary for a correctly-answered flow, not moot for a
   wrong one, but building new detection is not required to close this task).

## Evaluation Criteria

- [ ] `render_aws_combined_template(...)` output is structurally identical (same resource keys, same
      properties) to the pre-task `render_aws_cloudformation_template(...)` output for the same
      inputs — diff the two dicts and assert equality (Review Note 1).
- [ ] `render_aws_issuer_trust_template(...)` output contains **only** `VyomGridOidcProvider` under
      `Resources`, and its `ClientIdList` is exactly `[audience]`.
- [ ] `render_aws_role_template(...)` output contains **only** `VyomGridReadRole` under `Resources`,
      declares `Parameters.OidcProviderArn`, and its trust policy's `Principal.Federated` is
      `{"Ref": "OidcProviderArn"}`, not a literal ARN or a same-stack `{Ref}` to a provider resource.
- [ ] `aws_grant_role_name`/`aws_grant_stack_name` behavior is unchanged — a suffix test asserting
      today's exact strings for a fixed `external_id` still passes with no edits to those two
      functions.
- [ ] `GET …/cloud-grants/aws/template?account_state=new` returns the combined template;
      `?account_state=existing` returns the role-only template plus both new commands in the body;
      omitting the parameter is a `400`, never a silent default (mirrors VD2 in the AWS multi-region
      unit's "no silent default" precedent).
- [ ] A grant fixture carrying pre-task (unsuffixed) `aws_role_arn` still validates `active` against
      a stubbed exchange — `validate_aws_grant` is untouched and this is a regression check, not new
      behavior (Review Note 2).
- [ ] `uv run pytest` — report the count before and after.
- [ ] `npx tsc --noEmit` and `npx vitest run` both clean if the panel step was touched.

## Out of scope for this task

GCP (`tasks/02`), Azure (`tasks/03`), any change to `_aws_adapter` or `validate_aws_grant`'s pass/fail
assertions (VD7), and building new `EntityAlreadyExists` rollback detection/explanation — ADR 0090
§1 makes it unnecessary for a correctly-answered flow; adding it as new work is a separate, smaller
follow-up if a future session decides the fallback is still worth building.
