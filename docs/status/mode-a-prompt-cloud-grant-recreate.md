# Mode A session prompt — the delete→recreate cycle across all three clouds

Paste this as the opening message of a fresh session. It is a **decision session** (N17: no
implementation code). Stream: `deployment`.

---

Mode A decision session. Stream `deployment`. **No code** — this session ends at ADRs and, only
if every decision row closes, task files.

## The problem

Unit R12 lets a customer connect AWS/GCP/Azure by a federated trust they build in their own
console. `DELETE /api/orgs/{org_id}/cloud-grants/{cloud}` deletes only our row — by design (VD7),
only the customer can revoke. Recreating mints a **new** audience and a new `external_id` (VD6,
enforced by the 409 on `POST`). So delete→recreate leaves the customer's console holding a trust
pinned to values that no longer exist, and the setup artifact they must re-run is **not
idempotent**. Two clouds are affected; Azure is structurally exempt and that has been verified,
not assumed.

A live GCP run on 2026-09-05 hit this. The warning half was fixed that day (two entries in
`docs/status/deployment.md`, 2026-09-05 and 2026-09-05 (later) — **read both first**). The
re-run half was deliberately left for this session because it needs a decision, not a patch.

## What is already established — do not re-open

- **VD7**: deleting our row revokes nothing; only the customer can revoke. Settled.
- **VD6**: the audience is minted once and never rotated in place. Settled — the 409 exists to
  enforce it, and re-entry to the panel deliberately never re-mints
  ([ADR 0082](../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §1).
- **VD6a / [ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md) §1**:
  an Azure grant mints no per-grant value at all. Verified 2026-09-05 in code, not inferred: both
  `audience` and `external_id` are NULL (`mint = cloud != "azure"`), the app client id is env-bound
  and org-independent, everything else is customer-pasted. **Azure has no stale-identifier failure
  mode, and its artifact's `az ad sp create` is already guarded.** Do not spend the session
  re-deriving this.
- **[ADR 0084](../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1**:
  the AWS role name and stack name are suffixed with the grant's `external_id` prefix, and any
  change to those strings is an ADR.
- **[ADR 0057](../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
  / [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)**: the
  platform never applies a change in a customer's cloud. Any option that has us calling their
  cloud to clean up is out of bounds before it is costed.

## Decision 1 — AWS: the OIDC provider cannot be suffixed

`render_aws_cloudformation_template` emits an `AWS::IAM::OIDCProvider` for our issuer URL. IAM
permits **one per account, keyed by URL**. So ADR 0084's suffix fixed the role and the stack but
not this: a second stack in the same AWS account fails `EntityAlreadyExists`, and CloudFormation
**rolls the entire stack back** — the customer ends with the old stale-audience role and no new
one, and no signal from us. This hits both delete→recreate *and* two orgs sharing one AWS account
(ADR 0067 makes the latter likely), which is the case ADR 0084 §1 believed it had closed.

The AWS-correct shape is to *add* the new audience to the existing provider's `ClientIdList`,
which a separate CloudFormation stack structurally cannot do.

Options to weigh (name a recommendation, do not just enumerate):
- a conditional template that adopts an existing provider rather than creating one;
- a documented two-step (delete the old stack first) enforced in the panel's copy and gating;
- detect the rollback and explain it — AWS field record **F4** already demanded at minimum this,
  and it is still not built;
- have the panel refuse to hand out a template while a prior stack is presumed live.

## Decision 2 — GCP: the setup script's fixed resource names

`render_gcp_grant_template` uses `GCP_DEFAULT_POOL_ID` / `_PROVIDER_ID` /
`_SERVICE_ACCOUNT_ID` — fixed, project-scoped — and plain `gcloud … create` calls with no
existence check. Re-running after a delete→recreate halts on "already exists". Loud, not silent,
but undocumented. Decide between: idempotent creates (`describe || create`), per-grant suffixed
names as AWS got, or script guidance plus panel copy.

Note while you are here: ADR 0084's consequence "GCP and Azure need no equivalent change …
neither creates a fixed-name resource that can collide" is **factually wrong about GCP**, and that
sentence is why this gap went unscoped for a year of sessions. Whatever this session decides, that
line needs correcting — by a new ADR that supersedes the claim, never by editing 0084 in place
(ADRs are append-only).

## Decision 3 — is a *third* place implied?

Azure needs no recreate fix, but a separate Azure gap surfaced in the same investigation and is
**in scope for this session only to be routed, not solved**: two orgs in one Entra tenant share
one enterprise application, so org A running `CLOUD_REVOCATION_STEP.azure` (`az ad sp delete`)
silently kills org B's active grant. Decide whether that belongs in this spec, its own unit, or
the backlog — and record the answer somewhere, because it is currently recorded only in a ledger
entry.

## How to run it

- Read first: the two 2026-09-05 entries in `docs/status/deployment.md`; ADRs 0078, 0080, 0084;
  `docs/help/aws-cloud-connect-field-record.md` §F4; `docs/help/gcp-cloud-connector-field-report.md`;
  `agent_core/cloud_credentials/{aws,gcp,azure}.py`.
- Interrogate progressively and grounded in the repo — no questionnaire dump. Recommend an option
  and say why.
- Record each answer where it belongs: product-shape → a new ADR in `docs/decisions/` (next free
  number); implementation-shape → the spec's *Verified Decisions*.
- **Only once no decision rows remain**, write task files with a ⚠️ Before-you-start block,
  explicit Steps, and measurable Evaluation Criteria. A task file states what was decided and
  never re-opens it — never phrase a settled choice as a fork.
- Open the session by telling me which of these you can close from existing ADRs or repo evidence
  without asking, and which genuinely need my answer.
- Close the loop: one dated entry in `docs/status/deployment.md`, `map/` rows if a surface moved.
