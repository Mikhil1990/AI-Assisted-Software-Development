# Spec Plan: The guided connect experience

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** R14 — the guided connect experience —
[roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `deployment`
**Depends on:** [phase-b/31](../31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) /
unit R13 — **hard dependency.** The evidence panel renders stored, classified evidence; without it
the panel would re-derive classification in the client and could render a `SERVICE_DISABLED` denial
as a security claim. Also [phase-b/30](../30-customer-granted-cloud-access/spec-plan.md) / R12 (the
panel this replaces) · [phase-b/10](../10-governance-and-rbac/spec-plan.md) / S1 (admin gates
configuration) · [phase-b/12](../12-retire-anonymous-local-path/spec-plan.md) / P1 (hosted auth)
**Enables:** unit **X1** — first external org connected and running. This is the unit that decides
whether a customer who is not the author can complete a cloud connection unaided.
**Governing ADRs:**
[ADR 0082](../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
(**read in full before this spec**) ·
[ADR 0081](../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
§5 (a denial is evidence only when the class says so) ·
[ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
(the hosted app is the sole issuer — the delegation link is an exception to *reach*, never to
*issuer*) ·
[ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(admin gates configuration mutation) ·
[ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
(the trust model this flow must not misrepresent) ·
[ADR 0084](../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)
(quick-create, which this flow surfaces)
**Status:** `built` · 2026-09-04 · unit R14 · tests 512 · decisions closed 2026-09-03
([ADR 0082](../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md),
VD1–VD11). **`tasks/01` implemented** (2026-09-04) — the connect flow extracted from `Settings.tsx`
into `agent_monitoring/frontend/src/components/ConnectCloud.tsx`; migration `0034` +
`preflight_can_create_identity` (`yes｜no｜unknown`); the pre-flight question with *I don't know*
first-class; outcome-first copy; an always-present "show me exactly what this runs"; GCP one-paste
parse + cross-check (VD10); AWS single-region stated as copy (VD11). **`tasks/02` implemented**
(2026-09-04) — the signed single-purpose **delegation capability** (ADR 0082 §3): `auth.py`
`create_cloud_delegation_token`/`decode`/`new_delegation_jti` (HS256/`session_secret`,
`purpose: cloud-grant-delegation`, `{org_id, cloud, jti}`, **14-day** exp, re-using the template-token
primitive); migration `0035` — seven `delegation_*` columns on `org_cloud_grants`, three mirrored
store helpers, `audience`/`external_id` never re-minted (VD2); `POST｜DELETE
…/cloud-grants/{cloud}/delegation` (admin-only + CSRF); new `GET …/cloud-grants/{cloud}` single read;
`_authorize_cloud_grant_action` enforces the capability **server-side on every route** — accepted for
exactly {read this grant, its template, its paste-back, its validate} for its own `(org, cloud)`,
`jti` re-checked against the row each request (immediate revoke, no cached allow), a `403` for scope/
pre-flight changes, `401` everywhere else; paste-back/validate under it store `updated_by`/
`validated_by` as `delegation:<jti>`; `App.tsx` renders `ConnectCloud.tsx::DelegatedConnect` for a
`?delegation_token=` URL **before `fetchMe`** (no sign-in screen); wait state on `grant.delegation`,
row-derived. **`tasks/03` implemented** (2026-09-04) — the evidence panel (ADR 0082 §5): `api.py`
`_cloud_grant_body` exposes `validation_denial_is_evidence` + per-check `denial_is_evidence`, both
`connector_failures.is_evidence_of_least_privilege` server-side (`permission_denied` only), so the
client never re-derives the judgment or matches a message; `ConnectCloud.tsx` gains `OverPrivilegeBanner`
(beside the badge, plain `<div>`, keyed on the stored `over_privileged` class so the AWS/GCP
prose-only signal is not missed — not just `write_capable_roles`) and `EvidencePanel` (rendered for
`active` grants, members included): not-requested scopes as *not readable*; stored denials branched
strictly on `denial_is_evidence` — verified boundary vs *inconclusive, in those words* for
`service_disabled`; three-state checks keep the inversion note on pinning/least-privilege checks
(matched by shape, `/bound|privilege|scoped/`, not a fixed name set); per-cloud audit-trail links
(CloudTrail / Cloud Audit Logs / Activity Log) with the AWS assumed-role identity shape carrying the
`external_id` prefix; a GCP script-output evidence note; gathered-at date, no probe on view
(ADR 0068). pytest 512→512, `tsc -b` + `npm run build` clean; **one existing structural test updated,
no new committed tests** (K7 — the class-branch round-trip + Criteria verified by a throwaway script
against a real `TestClient`, transcript in the log). **The panel has NOT been opened in a browser
against a live org** (no frontend test runner) — owed, flagged in the log and playbook §9. A real
stored *negative-control probe* (validate a read outside the granted scope set) is a small R13
follow-up, noted in playbook §6 item 5.

---

## Start here

**What this unit is.** R12's panel assumes one person: an org admin who is also a cloud admin, who
finishes in one sitting, and who reads security prose fluently. This unit builds the flow for
everyone else — without making it worse for that person, who is the security reviewer and whose
affordances are non-negotiable.

**Read before any code, in this order:**

1. [ADR 0082](../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
   in full.
2. [docs/roadmap/connector-experience-playbook.md](../../../../roadmap/connector-experience-playbook.md)
   §2 (the state machine and what the panel deliberately does not do), §4 (**the permanent
   asymmetries** — this is the section a redesign violates first), §5 (what to say when asked "what
   stops you reading everything?"), §8 (all fifteen traps).
3. [docs/help/onboarding.md](../../../../help/onboarding.md) — the only one of the four connector
   documents a customer reads. **If you change the flow you change it too.**
4. This spec's [§Review Notes](#review-notes).
5. The last two entries of [direction-wedge.md](../../../../status/direction-wedge.md).

### Task split — dependency order

| Task | What it closes | Why it is its own session |
|---|---|---|
| [tasks/01](tasks/01-pre-flight-and-the-plain-language-flow.md) | Pre-flight readiness, plain-language flow, `show me exactly what this runs`, the panel extracted from `Settings.tsx` | A large, self-contained frontend + one storage field; the extraction alone is substantial |
| [tasks/02](tasks/02-the-delegated-cloud-step.md) | The signed single-purpose delegation link and the wait state | **The unit's only new security surface.** It gets its own session so its scope enforcement is verified in isolation |
| [tasks/03](tasks/03-the-evidence-panel-and-the-audit-trail.md) | The evidence panel, the negative control, the per-cloud audit-trail pointers | Depends on R13's stored evidence and on `is_evidence_of_least_privilege`; it is where a false security claim would be made |

### Out of scope — named so a task does not drift into them

- **The LLM remediation pass and the conversational assistant.** R15
  ([phase-b/33](../33-connector-remediation-pass/spec-plan.md)). This unit renders R13's
  deterministic classification and its remediation text; it invokes no model.
- **Scope editing on an active grant** (playbook F9 / Q4). Deferred by ADR 0082.
- **Console deep links that execute rather than display** (playbook Q7) — rejected by ADR 0082 §4.
- **Making the three clouds symmetric.** See Review Note 1.
- **Generalising to the ticketing / docs / observability connectors.** Specified generically,
  converted only for the three cloud grants.
- **Any change to what a grant can read.** Scopes, roles, policies and templates are R13/R12
  territory.

---

## Problem

Two customer shapes break the current flow in opposite directions.

**A startup.** The signer-up is a founder or product lead who holds the org admin role because they
created the org, frequently *cannot* create an IAM role, and often does not know whether they can.
Today they discover this four steps in, in a CloudFormation console, after a grant has been minted.

**An enterprise.** The signer-up is a platform or product owner; cloud access sits with a separate
infrastructure team, on a different schedule, sometimes behind a change ticket. The flow is not a
session — it is a hand-off with a wait state measured in days.

Both converge on one structural requirement the field work already found: **the flow leaves our app,
is completed by a possibly different person, and must come back.** R12 solved half of it by deriving
the step from the grant row, so closing the tab is safe. The other half — the returning person may
not be the leaving person, and may have no account — is unsolved, and it is the half that decides
whether an enterprise ever finishes.

Three further gaps, each a known omission with a reason rather than an oversight: there is no
pre-flight check (we genuinely cannot verify one — but we can *ask*); there is no evidence panel
showing what the grant **cannot** read, which the playbook calls the most persuasive artifact we
have and the most differentiating unbuilt item; and nothing in the panel points at the customer's own
audit trail, which is the strongest possible answer to "how do we know what you actually did?"

## Planned Scope

| # | Requirement | State |
|---|---|---|
| 1 | Pre-flight readiness declaration, with *I don't know* as a first-class answer | ⬜ `tasks/01` |
| 2 | The declaration is stored on the grant and routes self-serve vs delegated | ⬜ `tasks/01` |
| 3 | Outcome-first plain language on every step | ⬜ `tasks/01` |
| 4 | `show me exactly what this runs` — always present, never removed | ⬜ `tasks/01` |
| 5 | The connect experience extracted out of `Settings.tsx` into its own module | ⬜ `tasks/01` |
| 6 | Per-cloud copy honouring every asymmetry in playbook §4 | ⬜ `tasks/01` |
| 7 | Signed, single-purpose, expiring delegation link; no account required | ✅ `tasks/02` (2026-09-04) |
| 8 | Server-side scope enforcement on every route the link can reach | ✅ `tasks/02` (2026-09-04) |
| 9 | Observable wait state: sent to whom, when, opened or not; revocable | ✅ `tasks/02` (2026-09-04) |
| 10 | Evidence panel rendering only R13-classified evidence | ✅ `tasks/03` (2026-09-04) |
| 11 | The negative control shown **only** for `permission_denied` | ✅ `tasks/03` (2026-09-04) |
| 12 | Per-cloud audit-trail pointers (CloudTrail / Cloud Audit Logs / Activity Log) | ✅ `tasks/03` (2026-09-04) |
| 13 | `onboarding.md` regenerated and reconciled | ✅ `tasks/01` + `tasks/03` (2026-09-04) |
| 14 | Re-entry never re-creates a grant or re-mints an audience | ⬜ all tasks |

## Existing System Fit

| Surface | Today | After |
|---|---|---|
| `Settings.tsx` (~1,974 lines) | `ConnectCloudSection` → `CloudGrantCard` → `grantStep()` | the connect experience moves to its own module; `Settings.tsx` mounts it |
| `grantStep()` | derives the step from the grant row | **unchanged in principle** — extended with the delegated wait state, still row-derived |
| `org_cloud_grants` | R12 + R13 columns | additive: the pre-flight declaration and delegation state |
| Auth | cookie session + `x-csrf-token`; PAT is CSRF-exempt | plus one signed single-purpose capability, server-enforced |
| `GET …/cloud-grants/{cloud}/template` | admin-gated | reachable under the delegation capability for that one grant |
| `docs/help/onboarding.md` | generated per-cloud sections | regenerated; it is the only customer-read document |

**The seam that does not move:** the hosted app remains the sole issuer of every credential
([ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)). The
delegation link narrows *reach*, never issuance, and it is not an OIDC identity.

## Functional Behavior (proposed)

**Pre-flight.** Before anything is minted the admin is asked, in plain terms, whether they can create
roles in the target account. *I don't know* routes to delegation. The copy states that we cannot
check this ourselves because we have no access yet, by design.

**Self-serve.** Outcome-first copy at every step, the exact artifact one click away, the three clouds
rendered on their own terms. AWS offers quick-create **and** download. Azure collects three values
before rendering anything, shows no audience field and no consent link. `pipeline_read` appears on
AWS only, and nowhere else — not as a disabled checkbox.

**Delegated.** The admin generates a link that does exactly one thing: complete this grant for this
org. The recipient opens it with no account, sees the same plain-language flow and the same artifact,
runs it in their console, pastes back, and validates. They can reach nothing else. The admin watches
a wait state showing who, when, and whether it has been opened, and can revoke it at any time.

**Evidence.** Once connected, the panel shows what the grant *cannot* read — rendered only where
R13's class is `permission_denied` — and points at the customer's own audit trail for the cloud they
connected.

**Re-entry.** Any of the above, resumed from any device by any authorized party, lands on the same
step derived from the same row. Nothing is re-created; nothing is re-minted.

## Verified Decisions

**VD1 — the grant row is the flow's only state.** No wizard progress in component state, no step in
the URL, no client-held draft (ADR 0082 §1).

**VD2 — an existing grant is never re-created and its audience is never re-minted.** Abandoning is an
explicit destructive action carrying the ADR 0078 revocation warning.

**VD3 — pre-flight is a routing question, not a gate.** We cannot verify it and the copy says so. A
wrong answer degrades into the ordinary failure path (`principal_not_found`), which is better than
not asking.

**VD4 — the delegation link is a capability, not an account.** Signed, single-purpose, expiring,
revocable, attributed to the link. Its capability list is closed and exhaustive: complete this grant
for this org. It cannot read the org, repos, runs, approvals, members or other grants; it cannot
change scopes; it cannot delete the grant.

**VD5 — scope is enforced server-side on every route the capability can reach.** Hiding controls in
the client is not enforcement.

**VD6 — plain language is the default and the artifact is always one click away.** The customer must
always be able to read what they are about to run, before running it, without asking us. This is the
half that serves the security reviewer and it is non-negotiable (ADR 0082 §4). Settles playbook Q7.

**VD7 — the evidence panel renders only R13-classified evidence, and shows a denial as evidence only
for `permission_denied`.** A `service_disabled` denial is displayed as inconclusive, in those words
(ADR 0081 §5).

**VD8 — the three clouds stay asymmetric.** Every row of playbook §4 is load-bearing. Azure gets
different copy, never a blank field; `pipeline_read` renders on AWS and as nothing elsewhere; check
names are iterated, never assumed.

**VD9 — one validate button.** Validate is the only path to `active`; a separate "test connection"
affordance would either duplicate it or imply a check that does not change state. Settles playbook Q6.

**VD10 — GCP paste-back is one field, auto-parsed.** The customer pastes the `gcloud` script's raw
`echo` block as-is; the client parses both the provider resource name and the service-account email
out of it, rather than asking for two separate fields. The cross-check between the two values
(playbook §6 item 10, `gcp_project_hint()`) still runs after parsing, unchanged either way. Settles
playbook Q5.

**VD11 — the AWS region is a stated limitation in this unit, not a field; multi-region is unit R16.**
(Added 2026-09-04, settling `tasks/01` Step 8 / Review Note 9.) Today every AWS grant validates and
reads against `AGENT_AWS_REGION` → `us-east-1`, and the `org_runtime_config` key a form field would
write to does not exist. A single-value `aws_region` field would close the startup-in-`eu-west-1`
case while silently reintroducing the identical gap for the multi-region enterprises this unit
exists to serve — a configured-looking field that is still wrong. So `tasks/01` adds **no region
input**: it states the boundary as first-class copy on the AWS card (reads are regional, the region
is operator-set deployment-wide, say so if your resources are elsewhere). Proper multi-region AWS
reads — a region **list** on the grant, validator fan-out, per-region results, and the
agent-runtime read fan-out — is **unit R16**, opened in
[not-built.md](../../../../status/not-built.md) *Open gaps*, and needs its own Mode A. This does
not block R14; `tasks/02` and `tasks/03` are untouched.

## Review Notes

Read these **now**. Each names a regression that passes a naive reading of the criteria.

1. **A three-column symmetric layout is the default failure.** Azure has no audience, no
   `external_id`, no browser step, no consent link and collects three values first; AWS is the only
   cloud with `pipeline_read`; GCP is the only one with two paste-back values. A shared component
   that expects an audience renders an empty field on Azure and looks broken. **Azure needs different
   copy, not a blank.**
2. **Never offer an Azure consent link,** and never declare a Graph permission to make one render.
   `/adminconsent` consents to API permissions and our application deliberately requests none, so
   Entra returns `AADSTS1003031` and the page never renders. This was specified, built, and found
   impossible in production. The template response still carries a `consent_url` key — **it must
   never reach a screen.**
3. **A "Start over" button re-mints the audience** and silently invalidates the stack the customer
   already deployed. The resulting `permission_denied` looks exactly like a scope problem. VD2.
4. **Do not present a first failing validate as final.** IAM/ARM propagation runs ~45–90 seconds.
   First failure is provisional with a *Try again*; remediation guidance holds until a second failure.
   Symmetrically, a clean `least_privilege` seconds after assignment is not yet evidence.
5. **Do not block an over-privileged grant.** It activates with a warning (ADR 0078 VD5(d)) — the
   customer's own IAM is the authority on what they choose to grant.
6. **"Disconnected" must name the customer-side revocation.** `DELETE` removes our record and revokes
   nothing. The confirm dialog says so **before** it fires, naming the action still theirs.
7. **Do not imply we run the artifact.** The copy must be explicit that the admin runs it in their own
   console and that we hold no credential. This is the product claim; losing it in copy loses it.
8. **The delegation link must be enforced server-side.** The tempting implementation renders a
   restricted UI and reuses the admin routes. Verify by calling the org's other routes with the
   capability directly and asserting they refuse.
9. **Do not offer a field the backend discards.** The AWS region is the live example — it reads an
   `org_runtime_config` key that does not exist and always falls through to `us-east-1`. **Settled
   by VD11 (2026-09-04): state the limitation, add no field.** A silent continental default in a
   security-adjacent flow is not acceptable, and a field that goes nowhere is worse — including a
   single-value region field, which would look configured and still be wrong for a multi-region
   enterprise. Proper multi-region reads are unit R16. `tasks/01` Step 8 is copy only.
10. **Do not render a `service_disabled` denial as "we cannot read your logs."** It is identical on an
    over-privileged account. VD7 and the R13 predicate are the mechanism; the panel must call it.
11. **`onboarding.md` is the only document a customer reads.** It has already shipped instructions
    (`SecurityAudit` + `CloudWatchReadOnlyAccess`, `roles/viewer`) that the templates refuse to emit.
    Every test passed and the unit would still have failed its purpose. **A least-privilege product
    with an over-privileged help page is not a least-privilege product.**
12. **The panel has never been opened in a browser against a live org.** There is no frontend test
    runner in this repo, so nothing here proves a rendered tree. Say so, and add what a first real
    walkthrough finds to the playbook.
