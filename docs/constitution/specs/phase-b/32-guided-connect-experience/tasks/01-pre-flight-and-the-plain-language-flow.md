# R14 · tasks/01 — Pre-flight readiness and the plain-language flow

## ⚠️ Before you start

- **R13 must be built** ([phase-b/31](../../31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md)).
  This task renders stored, classified evidence; without it the client would re-derive classification.
- Read [ADR 0082](../../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
  §1, §2, §4, §6 and this spec's [§Review Notes](../spec-plan.md#review-notes) 1, 2, 3, 5, 6, 7, 9, 11.
- Read [the playbook](../../../../../roadmap/connector-experience-playbook.md) §4 **in full** before
  writing a single component. Every asymmetry there is load-bearing and a shared three-column
  component violates the first three of them.
- Read [`docs/help/onboarding.md`](../../../../../help/onboarding.md). It is the only one of the four
  connector documents a customer reads, and its per-cloud sections are generated from the renderers.
- **The AWS region question is settled — VD11, "state the limitation in the UI".** Do **not** add a
  region field and do **not** wire `aws_region` here. Today every AWS grant validates and reads
  against `os.environ["AGENT_AWS_REGION"]` → `us-east-1`, and `org_runtime_config` has no
  `aws_region` key. A single-value region field would fix the startup-in-`eu-west-1` case while
  silently reintroducing the same gap for the multi-region enterprises R14 exists to serve — so
  multi-region AWS reads (a region **list** on the grant, validator fan-out, per-region results, the
  agent-runtime read fan-out) is its own unit, **R16** ([not-built.md](../../../../../status/not-built.md)
  *Open gaps*), needing its own Mode A. This task's obligation is the copy in Step 8: an explicit,
  first-class statement of the boundary — never a field that goes nowhere (Review Note 9).
- K7: ask before adding tests. There is no frontend test runner in this repo — say so up front and
  agree what "verified" means for the rendering criteria before you start.

## Steps

1. **Extract the connect experience out of `Settings.tsx`.** It is ~2,110 lines (the connect flow is
   ~lines 1243–2090) and this unit adds
   substantially to the connect flow. Move `ConnectCloudSection`, `CloudGrantCard`, `grantStep()` and
   the per-cloud copy into their own module; `Settings.tsx` mounts it. **Behaviour-preserving move
   first, verified, then change.**

2. **Pre-flight.** Before step 1 mints anything, ask in plain terms whether the admin can create the
   required identity in the target account, with *I don't know* as a first-class answer. State that we
   cannot check this ourselves because we have no access yet, by design. Store the answer additively
   on the grant (or its pre-grant draft) — it routes self-serve vs delegated in `tasks/02`, and R15
   needs it before telling anyone to fix something they cannot reach.

3. **Outcome-first copy on every step**, in the customer's terms — *"we will be able to read the names
   and configuration of your resources, and nothing else"* — with the security answers from playbook
   §5 available where a customer would ask them, not buried.

4. **`show me exactly what this runs`.** An always-present control on every step that has an artifact,
   revealing the CloudFormation JSON, the `gcloud` script (and its Terraform equivalent, with *run one,
   not both*), or the `az` block. It is never hidden, never removed, never behind a feature flag.

5. **Per-cloud copy, honouring every asymmetry.** Azure: three values collected **before** rendering,
   no audience field, no `external_id`, no browser step, **no consent link** (the `consent_url` key in
   the template response must never reach a screen), and its own isolation explanation from playbook
   §5. GCP: **one paste box** — the customer pastes the `gcloud` script's raw `echo` block as-is, and
   the client parses out both the provider resource name and the service-account email (VD10), then
   cross-checks them against each other before any API call — the provider carries the project
   *number* and the email carries the project *id*, and `gcp_project_hint()` already does the
   derivation, so a mismatch is detectable instantly. AWS: quick-create **and** download, and
   `pipeline_read` offered — rendered as **nothing** on the other two clouds, not as a disabled
   checkbox.

6. **Render R13's classified failures.** Message and remediation key on the class, not on message
   text. A first failure is provisional with a *Try again* (`not_propagated`, ~45–90s); remediation
   guidance holds until a second failure.

7. **The destructive paths.** Abandoning a grant is explicit, and the disconnect confirm dialog names
   the customer-side revocation **before** it fires — `DELETE` removes our record and revokes nothing.
   No *Start over* control that re-creates a grant or re-mints an audience.

8. **AWS region — state the limitation (VD11).** On the AWS card, an explicit, first-class sentence:
   the region this platform reads in is set deployment-wide by the operator (`AGENT_AWS_REGION`),
   not per-connection; the trust works in any region but the reads are regional; a customer whose
   resources are outside `us-east-1` — or spread across regions — must say so before relying on
   inventory or incident reads, and full multi-region support is coming as unit R16. No region
   input field, no `aws_region` write. Record in the implementation log that this branch was taken
   and that R16 was opened.

9. **Regenerate and reconcile `docs/help/onboarding.md`**, plus every doc section the `docs_sync` hook
   names and [`map/01-feature-map.md`](../../../../product/map/01-feature-map.md) for the new module.

## Evaluation Criteria

1. `grep -c "" agent_monitoring/frontend/src/pages/Settings.tsx` is materially smaller than 1,974, and
   the connect module exists as its own file. Show both counts.
2. `npx tsc -b && npm run build` exits 0 after the extraction, **before** any behaviour change — a
   separate verified checkpoint.
3. The pre-flight answer round-trips: set it, reload, read it back from the grant row. Three answers
   including *I don't know* are distinguishable in storage.
4. `grep -rn "consent_url" agent_monitoring/frontend/src/` returns **nothing**. Review Note 2.
5. `grep -rn "pipeline_read" <connect module>` shows it gated to AWS, and a GCP/Azure render produces
   no element for it — assert absence, not a disabled attribute.
6. An Azure render contains no audience field and no `external_id` field, and contains Azure-specific
   isolation copy (its tenant boundary, its admin's authorization, its role assignments) rather than an
   empty shared field.
7. A GCP paste-back is a single field that parses both the provider resource name and the
   service-account email out of the pasted `echo` block (no separate two-field form exists). A paste
   whose parsed provider project *number* and service-account project *id* disagree is rejected in the
   client with a specific message, with **no** API call made.
8. Every step with an artifact exposes the reveal control. Enumerate the steps and show the control
   present on each.
9. The disconnect confirm text contains an explicit statement that this revokes nothing and names what
   the customer must delete in their own console.
10. No code path calls the grant-create route when a grant row already exists. Prove it by grep of the
    call sites plus a run that re-enters the flow and shows `audience` unchanged.
11. A first `not_propagated` failure renders as provisional with a retry; a second renders the
    remediation. Show both states.
12. The AWS region limitation is stated in the UI as a first-class sentence on the AWS card (VD11):
    it names `AGENT_AWS_REGION` / the deployment-wide default, says the reads are regional, and
    points at unit R16 for multi-region. `grep -rn "aws_region\|AGENT_AWS_REGION" <connect module>`
    shows the string only inside that explanatory copy — **no region input, no write path**. A
    region field of any kind fails this criterion.
13. `docs/help/onboarding.md` matches what the renderers emit for all three clouds — no instruction to
    attach `SecurityAudit`, `CloudWatchReadOnlyAccess` or `roles/viewer` survives anywhere.
14. `uv run pytest` — count before and after, no regression.
15. The log states plainly that no frontend test runner exists and that the rendered tree is verified
    by source-level assertion and a manual walkthrough, not by an automated render.

## Out of scope for this task

Delegation (`tasks/02`), the evidence panel and audit-trail pointers (`tasks/03`), the LLM assistant
and remediation (R15), scope editing on an active grant, console deep links that execute.
