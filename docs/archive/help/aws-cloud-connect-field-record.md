# AWS cloud connect — field record of the first real connection

> **Superseded as a to-do list, 2026-09-03.** `tasks/05` is built and unit R12 is closed, so the
> UI recommendations below are a *record of what was asked for*, not an outstanding worklist —
> some shipped, some were deliberately not built, and some turned out to be backend gaps. For
> what the panel does today, what the API actually returns, and what to improve next, read
> **[connector-experience-playbook.md](../../roadmap/connector-experience-playbook.md)** first. The evidence
> below is still the source of truth for *why* each recommendation exists.


**Status:** internal working document, written 2026-09-03 immediately after the first
end-to-end AWS federated grant was created, deployed, validated and activated against a
real AWS account. **This is not customer-facing** — [onboarding.md](onboarding.md) is the
customer document, and it was reconciled from this same session. This file exists to
capture *what actually happened*, in enough detail that the self-serve **Connect cloud**
panel (spec [phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md)
`tasks/05`) can be designed from evidence rather than from the happy path.

Read [ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
(federated, credential-free) and [ADR 0079](../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the seam) first — this record assumes both.

---

## 1. What the connection actually is

One sentence: **the customer creates two IAM resources in their own account that trust our
OIDC issuer, and we thereafter present a signed assertion to AWS STS and receive
temporary credentials — no AWS access key is ever minted, held, or transmitted.**

`sts:AssumeRoleWithWebIdentity` is an **unauthenticated** STS call. That is the whole
trick, and it is the property every UI decision below has to preserve. If a design ever
asks a customer for an access key, the unit has failed regardless of how good the screen
looks.

The pieces, all built and deployed as of this session:

| Piece | Where |
|---|---|
| The OIDC issuer (`/.well-known/openid-configuration`, `/.well-known/jwks.json`) | `agent_core/cloud_issuer.py`, deployed at `https://app.vyomgrid.com` — both routes deliberately **public and unauthenticated**, because AWS STS fetches them anonymously |
| The grant record | `org_cloud_grants` table, migration `0031`, five store functions on both backends |
| The credential seam | `agent_core/cloud_credentials.py` — frozen `_ADAPTERS` dispatch |
| The AWS adapter | `_aws_adapter` in the same file |
| Template rendering | `render_aws_cloudformation_template` |
| Validation | `validate_aws_grant`, VD5 (a)–(d) |
| The six routes | `agent_monitoring/api.py`, all admin-gated |

**No UI.** Every step below was performed with `curl` against the deployed API. That is
precisely the gap `tasks/05` closes, and it is why this record was written.

---

## 2. The flow as it was actually performed

Six phases, across three different places. The **place changes four times**, and every
place-change is a point where a real customer can get lost — this is the single most
important thing for the UI to absorb.

| # | Where | Who acts | What happens | State after |
|---|---|---|---|---|
| 1 | **Our app** (API) | Org admin | `POST /api/orgs/{id}/cloud-grants` with `cloud: aws` and the chosen scopes. Server mints an opaque audience and external id (CSPRNG, non-rotatable — VD6) | grant `pending`, no ARN |
| 2 | **Our app** (API) | Org admin | `GET …/cloud-grants/aws/template` renders CloudFormation from *that grant's own* audience and subject | unchanged |
| 3 | **Local machine** | Org admin | Template saved to a file (`~/Desktop/vyomgrid-cloud-grant.json`) | unchanged |
| 4 | **AWS console** | Org admin | CloudFormation → create stack → upload template → **acknowledge `CAPABILITY_NAMED_IAM`** → create | two IAM resources exist; **we still cannot use them** |
| 5 | **AWS console → our app** | Org admin | Copy the Role ARN out of the stack's **Outputs** tab, `PATCH …/cloud-grants/aws` with it | grant `pending`, ARN present |
| 6 | **Our app** (API) | Org admin | `POST …/cloud-grants/aws/validate` — one live exchange + one live read per granted scope | grant **`active`** |

**The grant is unusable until step 6 succeeds.** `resolve_cloud_credential` returns `None`
for any status other than `active`, so every AWS call site silently stays on its
pre-existing path. There is no partial state where "it sort of works".

### 2.1 Why it cannot be one step

The Role ARN does not exist until the stack is created, and the stack cannot be created
until the template exists, and the template cannot be rendered until the audience exists.
The dependency chain is real, not an artifact of the API design:

```
audience (server-minted)  →  template  →  stack  →  Role ARN  →  validate  →  active
```

Any UI that presents this as a single form will be lying about a flow that necessarily
leaves our app and comes back. **Design it as a resumable wizard, and treat the `pending`
grant row as the saved wizard state** — it already is one.

---

## 3. The real commands and the real output

Kept verbatim because the exact strings are what a UI has to reproduce or replace.

### 3.1 Confirming the issuer is live (do this before anything)

```bash
curl -s https://app.vyomgrid.com/.well-known/jwks.json
# 200, one key, kid k20260903, public fields only (kty/use/alg/kid/n/e)

curl -o /dev/null -w '%{http_code}' https://app.vyomgrid.com/api/orgs/x/cloud-grants
# 401 — the control. Proves the public 200 above is deliberate, not disabled auth.
```

That control matters. A public `200` on a `/.well-known/` route looks identical to a
broken auth config; running the negative case is what distinguishes them.

### 3.2 Creating the grant

```bash
curl -sX POST https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants \
  -H "Authorization: Bearer $PAT" -H 'Content-Type: application/json' \
  -d '{"cloud":"aws","feature_scopes":["infra_read"]}'
```

Returned (abridged): `status: pending`, `audience: 0be9c1c3…f937`,
`external_id: 407ee7c3…f357`.

The audience is **opaque, per-grant and non-rotatable** (VD6). It is the confused-deputy
control: it is what the customer's trust policy pins with `StringEquals`, so a token
minted for any other org cannot assume their role.

### 3.3 Rendering and deploying the template

The template creates exactly two resources and nothing else:

- `AWS::IAM::OIDCProvider` — `Url: https://app.vyomgrid.com`, `ClientIdList: [<this grant's audience>]`.
  **No `ThumbprintList`** — AWS validates our TLS chain against its own trust store. A
  pinned thumbprint is a stale value waiting to break customers; an earlier draft of the
  help doc had one and it was removed.
- `AWS::IAM::Role` — `RoleName: VyomGridFederatedReadRole`, `MaxSessionDuration: 3600`,
  trust policy conditioning on **both** `app.vyomgrid.com:aud` **and**
  `app.vyomgrid.com:sub` under `StringEquals`, an **inline** policy carrying exactly the
  granted scopes' actions, and **no `ManagedPolicyArns` key at all**.
- `Outputs.RoleArn` — `Fn::GetAtt` on the role, described as *"Paste this Role ARN back
  into VyomGrid Settings to finish connecting."*

Deployed in the console as stack `vyomgrid-cloud-grant`; both resources `CREATE_COMPLETE`.
Role ARN `arn:aws:iam::733267416156:role/VyomGridFederatedReadRole`, patched back with:

```bash
curl -sX PATCH https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants/aws \
  -H "Authorization: Bearer $PAT" -H 'Content-Type: application/json' \
  -d '{"aws_role_arn":"arn:aws:iam::733267416156:role/VyomGridFederatedReadRole"}'
```

### 3.4 The exchange — AWS confirming our isolation model back to us

Assertion minted on the App Service, then one anonymous `curl` to STS:

```xml
<Audience>0be9c1c344aa5ec9e290740ef0d73d0eca580c0c9bf8f937</Audience>
<Provider>arn:aws:iam::733267416156:oidc-provider/app.vyomgrid.com</Provider>
<Arn>arn:aws:sts::733267416156:assumed-role/VyomGridFederatedReadRole/vyomgrid-407ee7c3dd6d98179d8f</Arn>
<SubjectFromWebIdentityToken>org:21fb7204-78dc-4a5f-bee7-bcc75bfee683</SubjectFromWebIdentityToken>
<Expiration>2026-09-03T00:14:35Z</Expiration>
```

`Audience` and `SubjectFromWebIdentityToken` are **STS echoing back the two claims the
trust policy pinned**. That is the per-grant isolation confirmed by AWS itself, not by our
tests. Expiry is one hour out, as `MaxSessionDuration` requires.

Note the session name: `vyomgrid-407ee7c3dd6d98179d8f` — `vyomgrid-` plus the first 24
alphanumerics of the grant's external id. **This is what the customer sees in CloudTrail**,
and it is how they tell which grant a call ran under.

### 3.5 The read, and the negative control

```
tag:GetResources          → HTTP 200  {"ResourceTagMappingList":[{"ResourceARN":"arn:aws:cloudformation:…"}]}
logs:DescribeLogGroups    → HTTP 400  AccessDeniedException: … not authorized to perform:
                                      logs:DescribeLogGroups … because no identity-based
                                      policy allows the logs:DescribeLogGroups action
```

The grant carried `infra_read` only. **The negative control is the evidence** — a
`ReadOnlyAccess` role would have returned `200` on the second call. Proving what we
*cannot* do is worth more than proving what we can, and the UI should say so out loud
(see finding F12).

---

## 4. Findings — everything that went wrong or surprised us

Each is written as *what happened* → *what the UI must do about it*. These are the
requirements `tasks/05` should be built from.

### F1 — The flow leaves our app and must come back. Model it as resumable state.

Four place-changes (§2). A customer will close the tab between step 3 and step 5 — that is
not an edge case, deploying a CloudFormation stack takes minutes and involves a different
browser tab and often a different person (the admin who runs VyomGrid may not be the admin
who owns the AWS account).

**UI:** a wizard whose state is the `pending` grant row. Returning to Settings must land on
the step the grant is actually at, showing the audience and the template again, never
forcing a restart. **Never let a re-entry mint a second audience** — a new audience
invalidates the stack the customer already deployed.

### F2 — "How do I get the Role ARN?" was asked by an expert user.

This was asked out loud during the session, by someone who had just deployed the stack. The
template *does* declare `Outputs.RoleArn` with an instruction in its `Description`, but
nothing in the flow pointed at the CloudFormation **Outputs** tab, and CloudFormation
opens on **Events**.

**UI:** name the tab explicitly ("Stack → *Outputs* tab → `RoleArn`"), ideally with a
screenshot. Validate the pasted string client-side against
`^arn:aws:iam::\d{12}:role/.+$` and reject a stack ARN, an account number, or a role name
with a message that says which one they pasted. Every one of those is a likely paste.

### F3 — The template was handed over as a JSON blob and saved by hand.

Step 3 exists only because there was no UI. It is pure friction and it is entirely
removable.

**UI:** offer all three of —
1. **Download** `.json`,
2. **Copy to clipboard**,
3. a **CloudFormation quick-create link**
   (`https://console.aws.amazon.com/cloudformation/home?region=<r>#/stacks/create/review?templateURL=<url>&stackName=vyomgrid-cloud-grant`).

Option 3 is by far the best experience — it drops the customer on a pre-filled review
screen — but it **requires the template to be fetchable by URL from the AWS console**, and
the template embeds the grant's opaque audience. That is an open design question, not a
free win: see Q1 in §6. Ship 1 and 2 regardless; they need nothing new.

### F4 — The role name and stack name are fixed. Two grants against one AWS account collide.

`role_name` defaults to `VyomGridFederatedReadRole` and the stack was named
`vyomgrid-cloud-grant`. A second grant deployed into the **same AWS account** — a different
org, or the same org re-connecting after a delete — fails with
`VyomGridFederatedReadRole already exists`, and CloudFormation rolls the whole stack back.

This is not hypothetical. [ADR 0067](../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)
says each team is its own org, and two teams sharing a monorepo onboard it twice — two
teams sharing an **AWS account** is at least as likely.

**UI / spec:** decide whether to suffix the role and stack names with the grant's external
id prefix (the same qualifier the STS session name already uses). Until that is decided,
the UI must at minimum detect the rollback and explain it, because
`AlreadyExists` → rollback → "why did nothing happen?" is an unrecoverable dead end for a
customer with no other signal. **This needs a decision before `tasks/05` ships.**

### F5 — Our own missing dependency was written onto the customer's grant as `invalid`.

The first live `validate` returned:

```
invalid — "exchange: boto3 isn't installed — run `uv sync --extra aws-mgmt`"
```

The customer's trust was **perfect**. The hosted image simply did not carry `boto3`, which
is optional by design so that `import agent_core.cloud_credentials` works without an SDK.
Fixed by adding `--extra aws-mgmt` to the `Dockerfile` and redeploying (commit `0229a93`).

Two lessons, and the second is the important one:

1. **Process:** add a cloud's extra to the `Dockerfile` in the *same commit* as its
   adapter. This was carried forward into `tasks/03`, which found the same class of problem
   (`google-auth` arriving transitively below the version that has
   `identity_pool.SubjectTokenSupplier`) and fixed it before deploying.
2. **Product:** `validate` currently persists **any** failure as `status: invalid`,
   including a failure that is entirely ours. That defames the customer's configuration and
   tells them to go re-check work that was correct. **A missing SDK, an unreachable STS
   endpoint, or an unhandled exception in our own process must not write `invalid`** — they
   should surface as "we could not complete the check, this is on us, retry" and leave the
   grant `pending`. This is a real defect in the shipped behaviour, found by using it.

### F6 — A correct validate result reads like a failure.

VD5 has four checks. (a) exchange and (b) read are hard. (c) trust-policy pinning and (d)
over-privilege both need `iam:GetRole` / `iam:ListAttachedRolePolicies`, which the closed
action list deliberately excludes — so on a **correctly** least-privileged grant they
return `checked: false`.

Confirmed against real IAM in this session: they did degrade, and that was right.

**The inversion is what will confuse people: `checked: true` on (c)/(d) means the role is
over-privileged.** A raw rendering of the response shows two rows that look like failures
on the best possible outcome.

**UI:** three visual states, never two — **passed** / **could not verify (expected)** /
**failed**. The middle state needs one sentence: *"We could not read your IAM configuration
— which is correct, because we did not ask for permission to."*

### F7 — Nobody was ever asked for a region, and it silently defaults to `us-east-1`.

`api_validate_cloud_grant` resolves region as
`AGENT_AWS_REGION` → the org's `aws_region` runtime config → **`"us-east-1"`**.

IAM is global, so the *trust* works in any region; but the validation **read** and every
subsequent agent read are regional. A customer running entirely in `eu-west-1` gets a
correct grant that validates against an empty region — best case an empty result, worst
case a confusing failure on a configuration that is fine.

**UI:** ask for the region in the connect form, store it on the org runtime config, and
show it in the validate result ("checked in `eu-west-1`"). A silent continental default is
not acceptable in a security-adjacent flow.

### F8 — Disconnecting in VyomGrid revokes nothing.

`DELETE /api/orgs/{id}/cloud-grants/aws` removes our record (VD9). **The customer's IAM
role and OIDC provider keep existing**, and would keep trusting us if the record ever came
back.

The good news is that the customer holds the real revocation and needs nothing from us:
deleting the CloudFormation stack cuts access immediately. That is the property the whole
unit exists to deliver — but it only counts if they *know*.

**UI:** the disconnect confirmation must state plainly that this removes VyomGrid's record
only, and show the exact revocation command / console path:

```bash
aws cloudformation delete-stack --stack-name vyomgrid-cloud-grant --region <region>
```

### F9 — Scopes are chosen once and baked into the template.

The inline policy is rendered from `feature_scopes` at template time. Adding
`observability_read` to an existing grant does **not** change the deployed role — the
customer must redeploy the stack with a new template.

**UI:** when scopes change on an `active` grant, say so immediately and prominently, offer
the regenerated template, and consider dropping the grant back to `pending` until it
re-validates. A silently-widened scope list that the IAM role does not carry produces
`AccessDenied` at agent runtime, far from the screen where the mistake was made.

### F10 — Don't reintroduce a thumbprint.

The pre-build help doc carried a hard-coded `thumbprint_list`. Verified live: STS accepts
the exchange without one. Removed. Noting it here so a future template author does not
"helpfully" add it back.

### F11 — Operational note: the App Service shell does not inherit app settings.

Only PID 1 has the App Service *application settings*. A shell from
`az webapp ssh -g rg-vyomgrid-prod -n vyomgrid-dashboard` must load `/proc/1/environ`
before importing anything that reads config — otherwise minting fails with
`CloudIssuerError: No issuer URL is configured`. `az` is not on the container's PATH, and
`python` is `/app/.venv/bin/python`.

Also: Kudu's `/api/command` is reachable and authenticated but runs in the **Kudu**
container, not the app image — it cannot reach the app's Python. It is not a substitute.

Internal only, but it is how the production assertion was minted, and it took real time to
work out twice.

### F12 — The negative control is the most persuasive thing we have. Show it.

`logs:DescribeLogGroups → AccessDenied` on an `infra_read` grant is a stronger trust
statement than any copy we could write.

**UI:** consider showing, on the connected-cloud panel, both what the grant *can* read and
one representative thing it *cannot*, with the live evidence. Security posture that the
customer can verify beats security posture they have to believe.

### F13 — The manual flow forced a long-lived credential into a chat transcript.

Because there is no UI, an org-admin PAT was pasted into the session so the grant could be
created against production. It should be rotated.

That is not incidental — **it is an argument for `tasks/05`**. A flow with no UI gets
performed with `curl`, and `curl` against a production API means a long-lived token gets
copied somewhere it should not be. The panel removes an entire class of risk that has
nothing to do with AWS.

---

## 5. What the Connect cloud panel needs, ranked

Derived from §4; in the order that matters.

1. **Resumable wizard keyed to the `pending` grant** (F1) — without it, nothing else helps.
2. **Region in the connect form** (F7) — one field, prevents a whole category of silent wrongness.
3. **Never write `invalid` for our own failures** (F5) — a behaviour fix, not just UI.
4. **Three-state validate rendering with the inversion explained** (F6).
5. **Role ARN capture that names the Outputs tab and validates the paste** (F2).
6. **Template delivery: download + copy, and quick-create if Q1 resolves** (F3).
7. **Name-collision handling** (F4) — needs a decision first.
8. **Disconnect screen that shows the real revocation** (F8).
9. **Scope change → redeploy warning** (F9).
10. **Evidence panel including the negative control** (F12) — the differentiator, last because it is not blocking.

Items 3 and 7 are **not UI work**. They are behaviour and naming decisions that `tasks/05`
would otherwise paper over.

---

## 6. Open questions the UI cannot answer alone

- **Q1 — Can the template be served at a URL the AWS console can fetch?** Required for the
  quick-create link (F3). The template embeds the grant's opaque audience, so a public
  permanent URL leaks the isolation control's value into a third party's fetch logs. Options:
  a short-lived signed URL, an unguessable one-time path, or dropping quick-create and
  keeping upload-from-file. **Undecided.**
- **Q2 — Do the role and stack names get per-grant suffixes?** (F4.) Changing them changes
  every customer-facing artifact and the CloudTrail identity shape, so it is cheapest to
  decide before the first external customer, and near-impossible after.
- **Q3 — Is `pending` the right state after an our-side validate failure**, or is a distinct
  `check_failed` warranted so the UI can tell "never validated" from "we broke"? (F5.)
- **Q4 — Should scope widening on an `active` grant auto-demote to `pending`?** (F9.)

Each is product-shaped. If any is answered, it belongs in an ADR or the spec's *Verified
Decisions*, not in this file.

---

## 7. Live resources this created, still existing

- **Production `aws` grant**, org `21fb7204-78dc-4a5f-bee7-bcc75bfee683`, scopes
  `["infra_read"]`, **`active`**, role ARN
  `arn:aws:iam::733267416156:role/VyomGridFederatedReadRole`. Removed with
  `DELETE /api/orgs/{id}/cloud-grants/aws`.
- **CloudFormation stack `vyomgrid-cloud-grant`** in AWS account `733267416156`
  (`us-east-1`) — the OIDC provider and the role. Deleting it revokes our access
  immediately and needs nothing from us.
- The rendered template on the user's Desktop as `vyomgrid-cloud-grant.json` — a local
  file, not a cloud resource.
- **The org-admin PAT used here was exposed in the session transcript and should be
  rotated** (F13).

---

## 8. Provenance

Everything above is drawn from the `tasks/02` entry in
[phase-b-implementation-log.md](../status/phase-b-implementation-log.md) (2026-09-03),
which carries the full command output, the Evaluation Criteria table and the two
implementation judgements recorded that session. Where this file and that log disagree,
**the log is the record** — this one is the interpretation.

Test count at the close of `tasks/02`: **420 passed** (from 390).
