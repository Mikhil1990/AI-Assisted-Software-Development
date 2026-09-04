# R13 · tasks/03 — Per-grant AWS names and the signed template URL

## ⚠️ Before you start

- `tasks/02` must be done: this task needs the `resource_conflict` class to exist.
- Read [ADR 0084](../../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)
  in full — it is short — and this spec's [§Review Notes](../spec-plan.md#review-notes) 7 and 8.
- **You are changing a string that ends up permanently in customers' AWS accounts and in their
  CloudTrail identity shape.** The role was very nearly shipped as `VyomGridReadOnlyAccessRole`,
  which would have put the exact string a security reviewer greps for into every customer's account
  describing a permission set we deliberately do not request. Names in artifacts a customer keeps are
  part of the security story (playbook trap 14).
- **We cannot change a resource in a customer's account.** Existing deployed grants keep their
  unsuffixed names forever. Any code that assumes the suffixed name when *reading* breaks them.
- The signed URL is a **new public, unauthenticated route** serving grant-derived content. It joins
  the two `/.well-known/` routes as the third public surface in this unit. Enumeration and replay are
  the failure modes.
- K7: ask before adding tests.

## Steps

1. **Suffix the rendered names.** In `render_aws_cloudformation_template`, derive
   `VyomGridFederatedReadRole-<first 8 chars of external_id>` and suffix the stack name the same way.
   Derived from the grant, never customer-supplied.

2. **Never key on the name.** Audit every read path — validation, the adapter, any parsing of the
   pasted-back ARN — and confirm none of them reconstruct or assert the role name. Validation uses
   the ARN the customer pasted back, whatever it is called. This is what keeps existing grants working.

3. **Classify the collision anyway.** A CloudFormation `AlreadyExistsException` maps to
   `resource_conflict`, presented as **ours to resolve** — the customer did nothing wrong when a name
   we chose already exists.

4. **The signed template URL.** Add a route serving one grant's AWS template at an unguessable,
   tamper-evident, expiring, single-purpose URL. It is not an authenticated session and grants no
   other capability. Reuse the repo's existing signing primitive if one exists rather than
   introducing a second scheme; if none exists, say so in the log and keep it minimal.

5. **Re-issue without re-minting.** Regenerating an expired link produces a new URL over the **same**
   grant — the audience and `external_id` are untouched. Re-minting would invalidate a stack the
   customer already deployed (ADR 0082 §1).

6. **Quick-create is additive.** Offer the CloudFormation quick-create link **and** keep
   download-and-upload permanently visible. The download path is how a security reviewer reads the
   template before running it, and it is never removed or demoted to a hidden fallback.

7. **Reconcile the customer-facing text.** `docs/help/onboarding.md` names the role and its per-cloud
   sections are generated from the renderers; `cloud_deployment/README.md` names it too. Both change
   with the renderer — an out-of-date help page here is a customer following the wrong instructions.

8. Update [`map/05-surface-map.md`](../../../../product/map/05-surface-map.md) §6.1 with the
   new public route, and the playbook's §7 Q1/Q2 rows to point at ADR 0084.

## Evaluation Criteria

1. A rendered template for a grant with a known `external_id` contains
   `VyomGridFederatedReadRole-<first 8>` and a matching stack name. Show the rendered JSON fragment.
2. Two grants with different `external_id`s render **different** role and stack names. Show both.
3. `grep -rn "VyomGridFederatedReadRole" agent_core/ agent_monitoring/` shows the literal only in the
   renderer's name construction — **no read path matches on it**. Any other hit must be justified in
   the log.
4. A validate against a grant whose stored ARN uses the **old** unsuffixed name still succeeds against
   the stub. This is the existing-customer criterion; do not skip it.
5. A CloudFormation `AlreadyExistsException` classifies as `resource_conflict` and its customer-facing
   text attributes the cause to us, not to them.
6. The signed URL returns the template with `200`; the same URL after expiry returns `4xx` and no
   template body. Show both responses.
7. Modifying any character of the signature or the path returns `4xx`. Two URLs issued for two
   different grants are not derivable from one another.
8. The audience appears in the served template body (it must — it is the pin) and **not** in the URL
   itself. `grep` the issued URL for the audience value; expect no match.
9. Re-issuing a link leaves `audience` and `external_id` unchanged on the grant row. Show the row
   before and after.
10. The panel shows both the quick-create link and the download control; `grep` the component for the
    download affordance to prove it was not replaced.
11. `docs/help/onboarding.md` and `cloud_deployment/README.md` contain no unsuffixed role name in
    instructions for a *new* connection.
12. `uv run pytest` — count before and after. Frontend `npx tsc -b && npm run build` exits 0.

## Out of scope for this task

GCP and Azure naming (neither creates a fixed-name resource that can collide), console deep links
that execute rather than display (ADR 0082 §4 rejects them), scope editing on an active grant, the
panel redesign (R14), the LLM pass (R15).
