# Spec Plan: Connector validation evidence and the failure taxonomy

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** R13 — connector truth & failure taxonomy —
[roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `deployment`
**Depends on:** [phase-b/30](../30-customer-granted-cloud-access/spec-plan.md) / unit R12
(`org_cloud_grants`, `cloud_credentials.py`, the four grant routes — everything here modifies it) ·
[phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) / unit P7 (`org_runtime_config`) ·
[phase-b/10](../10-governance-and-rbac/spec-plan.md) / unit S1 (the admin gate on every mutation)
**Enables:** [phase-b/32](../32-guided-connect-experience/spec-plan.md) (R14) and
[phase-b/33](../33-connector-remediation-pass/spec-plan.md) (R15) — **both are unbuildable without
this one.** R14 renders the stored evidence; R15 dispatches on the failure class.
**Governing ADRs:**
[ADR 0081](../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
(**read in full before this spec** — durable evidence, `check_failed`, the taxonomy) ·
[ADR 0084](../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)
(per-grant AWS names + the signed template URL) ·
[ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§5 (feature-scoped least privilege — VD5(d) over-privilege activates with a warning) ·
[ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the credential seam — unchanged) ·
[ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(never poll — binds every "keep it fresh" temptation here) ·
[ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(read-and-propose, unchanged)
**Status:** `built` · 2026-09-04 · unit R13 · decisions closed 2026-09-03,
[ADR 0081](../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
+ [ADR 0084](../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md),
VD1–VD10. **`tasks/01` built 2026-09-03** — migration `0033`, durable evidence storage
(both backends), the `check_failed` boundary in `agent_core/cloud_credentials.py` and the
validate route, and `CloudGrantCard` now renders stored evidence. **`tasks/02` built
2026-09-04** — `agent_core/connector_failures.py` (frozen ten-member `FailureClass` enum,
one deterministic `classify`, `is_evidence_of_least_privilege`), per-cloud code/text tables
+ observation adapters in `cloud_credentials.py`, all three validators emit a class,
`service_disabled` ships the `gcloud services enable …` line, the panel keys its message on
the class. **`tasks/03` built 2026-09-04** — per-grant AWS role/stack names
(`aws_grant_role_name` / `aws_grant_stack_name`, suffix = first 8 chars of `external_id`,
never a lookup key so old bare-name grants still validate); `resource_conflict` for
`AlreadyExistsException`, blamed on us; the new **public** route
`GET /api/cloud-grant-templates/aws?token=<JWT>` (HS256 over `session_secret`,
`purpose`-scoped, 30 min, no audience in the token — `auth.create_cloud_template_token`);
`quick_create` block on `…/template` with the panel showing the link **beside** the retained
Download control. Baseline `512 passed` (2026-09-03); still `512 passed` after all three
tasks (no new test files — K7, verified manually).

---

## Start here

**What this unit is.** R12 shipped three working cloud grants. This unit fixes the three things
building it revealed, all of which are the same defect: **the platform discards or misattributes the
evidence about a connection.** It is a backend unit with a thin rendering consequence — the panel
redesign is R14 and must not be started here.

**Read before any code, in this order:**

1. [ADR 0081](../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
   in full. Every Verified Decision below is a restatement of part of it.
2. [ADR 0084](../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) —
   short, and it changes a string that ends up permanently in customers' AWS accounts.
3. [docs/roadmap/connector-experience-playbook.md](../../../../roadmap/connector-experience-playbook.md)
   §3 (the contract, including the two traps), §6 items 1–4, §8 traps 2, 3, 6, 11, 13, 14.
4. This spec's [§Review Notes](#review-notes) — they name the regressions that pass a naive reading
   of the success criteria.
5. The last two entries of [direction-wedge.md](../../../../status/direction-wedge.md).

### Task split — dependency order

| Task | What it closes | Why it is its own session |
|---|---|---|
| [tasks/01](tasks/01-durable-validation-evidence-and-check-failed.md) ✅ built 2026-09-03 | Migration `0033`, stored evidence, `check_failed`, the read route | It is the schema change everything else sits on; a half-done migration blocks both later tasks |
| [tasks/02](tasks/02-the-connector-failure-taxonomy.md) ✅ built 2026-09-04 | The deterministic classifier + all three validators emitting classes | Pure classification logic across three clouds; large enough alone, and its correctness gates a security claim |
| [tasks/03](tasks/03-per-grant-aws-names-and-the-signed-template-url.md) ✅ built 2026-09-04 | ADR 0084 — suffixed AWS names, the signed template URL | Touches the renderer, a new public route, and customer-facing help text; independent of 01/02 but must land before an external org connects |

`tasks/01` and `tasks/02` are ordered. `tasks/03` may be taken at any point after `tasks/02`
(it needs `resource_conflict` to exist).

### Out of scope — named so a task does not drift into them

- **The panel redesign** — pre-flight, delegation, the assistant, the evidence panel's layout. That
  is R14 ([phase-b/32](../32-guided-connect-experience/spec-plan.md)). This unit renders stored
  evidence in the *existing* card shape and nothing more.
- **The LLM remediation pass.** R15 ([phase-b/33](../33-connector-remediation-pass/spec-plan.md)).
  No `LLMClient` reach in this unit, at all.
- **A validation history table** (ADR 0081 §*Explicitly deferred*). One current truth per grant.
- **Writing `revoked`.** Still nothing sets it, and detecting revocation would need a poll.
- **Scope editing on an active grant** (playbook F9). Deferred by ADR 0082.
- **Auto-demoting an `active` grant to `pending` when a re-validate observes a wider scope than
  last recorded** (playbook Q4, answered by
  [ADR 0085](../../../../decisions/0085-widening-scopes-on-an-active-grant-demotes-it-to-pending.md)).
  Answered, not implemented — no task file in this unit does the comparison; it lands in whichever
  future work picks this up.
- **Applying the taxonomy to the ticketing / docs / observability connectors.** The classes are
  defined generically; only the three cloud grants are converted.
- **Any scheduled re-validation.** ADR 0068. See Review Note 6.

---

## Problem

Three concrete defects, all visible in production code today:

1. `set_org_cloud_grant_validation` writes `status`, `last_error` and `last_validated_at`. The
   `checks`, `warnings` and `write_capable_roles` arrays returned by `validate_aws_grant` /
   `validate_gcp_grant` / `validate_azure_grant` exist only in the one HTTP response. **An
   over-privileged grant is an ordinary green row one refresh later.** ADR 0078 VD5(d) deliberately
   lets such a grant activate *with a warning*; today the warning does not survive.

2. A failure inside **our** process — a missing optional SDK, an unreachable STS, an unhandled
   exception — persists `status: invalid` onto the customer's grant. This happened on the first live
   AWS validate against a correct configuration. The row then asserts something false about the
   customer's work, and every later reader (including R15) treats it as fact.

3. Failure cause is the provider's prose. A GCP `403` may be `SERVICE_DISABLED` (a one-command fix,
   **not a permission problem**) or `PERMISSION_DENIED` (the script did not fully run). The UI can
   only tell them apart by regex-matching Google's wording — and, worse, an evidence panel that
   rendered a `SERVICE_DISABLED` denial as "we cannot read your logs" would be making a **false
   security claim in the customer's own UI**, since that failure is identical on an over-privileged
   account.

Separately, ADR 0084's two items are cheap now and near-impossible after an external org connects:
fixed AWS role/stack names collide when two orgs connect one account, and there is no quick-create
link because nobody had decided how to serve a template that embeds the grant's audience.

## Planned Scope

| # | Requirement | State |
|---|---|---|
| 1 | Full validation outcome persisted against the grant and returned by the read route | ✅ `tasks/01` |
| 2 | `check_failed` status: our failures never write `invalid`/`pending` onto a customer grant | ✅ `tasks/01` |
| 3 | Prior evidence survives a `check_failed`, shown with its own date | ✅ `tasks/01` |
| 4 | A deterministic, frozen, connector-generic failure taxonomy (10 classes incl. `unclassified`) | ✅ `tasks/02` |
| 5 | All three cloud validators emit a class alongside the provider's unedited text | ✅ `tasks/02` |
| 6 | `service_disabled` distinguished from `permission_denied` on GCP without regexing prose at the surface | ✅ `tasks/02` |
| 7 | An `is_evidence_of_least_privilege` predicate that only `permission_denied` satisfies | ✅ `tasks/02` |
| 8 | `checked: false` persisted and rendered as a third state | ✅ `tasks/01` + `tasks/02` |
| 9 | AWS role + stack names suffixed with the `external_id` prefix; validation never keys on the name | ✅ `tasks/03` |
| 10 | Short-lived signed template URL + quick-create; download-and-upload retained | ✅ `tasks/03` |
| 11 | `onboarding.md`, `cloud_deployment/README.md` and the playbook reconciled | ✅ `tasks/03` |
| 12 | No scheduled re-validation introduced anywhere | ✅ all tasks |

## Existing System Fit

| Surface | Today | After |
|---|---|---|
| `org_cloud_grants` (migration `0031`, `0032`) | `status` `CheckConstraint` over three values; no evidence columns | migration `0033` adds evidence columns and a fourth status value |
| `db.py` / `db_postgres.py` `set_org_cloud_grant_validation` | writes 3 fields | writes the full outcome; both backends, same signature |
| `agent_core/cloud_credentials.py` `validate_*_grant` | returns `status`/`checks`/`warnings`/`last_error` (+ `write_capable_roles` on Azure only) | each check and each failure additionally carries a class |
| `POST …/cloud-grants/{cloud}/validate` | returns the outcome, persists 3 fields | returns the outcome, persists all of it |
| `GET …/cloud-grants` | returns reference fields + `status`/`last_error` | additionally returns the stored evidence |
| `GET …/cloud-grants/{cloud}/template` | admin-gated, returns the artifact | unchanged, plus a signed-URL sibling for AWS |
| `Settings.tsx` `CloudGrantCard` | renders the in-memory validate response | renders the stored evidence; **no layout redesign** (that is R14) |

**The seam that does not move:** `_ADAPTERS` stays frozen and per-cloud
([ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)),
and the classifier is a separate deterministic function — not a method on an adapter, and not
per-cloud branching scattered through the validators.

## Functional Behavior (proposed)

**Validate, after this unit.** The route runs the same live exchange and live reads as today. The
outcome — `status`, every `check` with its `ok`/`checked`/`detail`/`class`, `warnings`,
`write_capable_roles`, the top-level failure class, the provider's raw text, the timestamp and the
actor — is persisted in one write and returned. On the next page load the panel reads it back and
renders the same thing it rendered a second after validating.

**An over-privileged grant.** Activates (VD5(d) — never blocked). `write_capable_roles` on Azure, or
the prose warning on AWS/GCP, is stored, and both drive the same stored `over_privileged` class so
one code path renders both. The warning sits beside the green badge on every load until the customer
narrows the grant.

**Our own failure.** `check_failed`, presented as our problem, in our words, with a retry, and
without sending the customer back to their console. The previous evidence is retained and dated.

**A GCP `403`.** Classified before it reaches any surface. `service_disabled` yields the exact
`gcloud services enable …` line; `permission_denied` says the script did not fully run or the scope
was not granted. Neither is rendered as evidence of least privilege unless the class is
`permission_denied`.

**An unrecognised failure.** `unclassified`, the provider's exact text unedited, and an explicit
statement that we do not recognise it. This path must stay reachable.

## Verified Decisions

**VD1 — the stored outcome is one current truth, not a history.** One row per grant, overwritten by
each validate. A per-attempt audit log is deferred (ADR 0081).

**VD2 — `check_failed` is reachable only from an exception raised inside our own process.** Anything
the customer's cloud actually answered — every `403`, `AccessDenied`, `AlreadyExists` — is `invalid`
or `pending`. Settles playbook Q3.

**VD3 — a `check_failed` never clears prior evidence.** A grant that was `active` yesterday shows
yesterday's checks, dated, beside today's platform error.

**VD4 — the taxonomy is a frozen enum of exactly the ten classes in ADR 0081 §3**, defined
connector-generically. Adding a class later is ADR-free; **changing what an existing class means is
not**, because R15's behaviour and customer-facing copy both key on it.

**VD5 — classification is deterministic and testable, never a model.** No `LLMClient` reach in this
unit. R15 explains; this unit adjudicates.

**VD6 — `unclassified` must remain reachable.** A classifier that always finds a class is a
classifier that lies. There is a test asserting an unrecognised provider error lands there.

**VD7 — evidence of least privilege is a predicate over the class, not over the HTTP status.** Only
`permission_denied` satisfies it. `service_disabled` never does (ADR 0081 §5).

**VD8 — `checked: false` is a third state, persisted.** On a correctly least-privileged grant it is
the *expected* outcome; `checked: true` on the pinning and least-privilege checks means the role is
over-privileged.

**VD9 — AWS names are suffixed with the first 8 characters of `external_id`** (ADR 0084 §1), derived
and never customer-chosen. **The role name is never a lookup key**; validation uses the ARN the
customer pasted back, whatever it is called, so existing deployed grants keep working untouched.

**VD10 — the AWS template signed URL is short-lived, unguessable, single-purpose and re-issuable
without re-minting the grant.** Download-and-upload is retained permanently (ADR 0084 §3). Settles
playbook Q1 and Q2.

## Review Notes

Read these **now**, not at review time. Each names a regression that passes a naive reading of the
criteria above.

1. **The warning must not be collapsible.** Storing `write_capable_roles` and then filing it into a
   collapsed *warnings* accordion satisfies "persisted" and defeats the point (playbook trap 3). It
   rides on a green `active` badge, on the one grant where ADR 0057's guarantee is void.
2. **Do not key over-privilege detection on `write_capable_roles` alone.** It is **Azure-only** — it
   appears exactly once in `cloud_credentials.py`, in `validate_azure_grant`. On AWS and GCP the
   signal is prose in `warnings`. A UI or classifier keyed only on the structured field silently
   shows nothing for an AWS role carrying `ReadOnlyAccess`.
3. **Do not assume a stable set of check names.** The pinning check is
   `trust_policy_bound_to_this_grant` on AWS, `provider_bound_to_this_grant` on GCP,
   `scoped_to_resource_group` on Azure. Iterate the array; never key layout or storage on four
   assumed names.
4. **Do not turn `check_failed` into a catch-all.** The temptation is to route every exception there,
   including ones raised while parsing a provider's *rejection*. If the customer's cloud answered,
   it is not `check_failed`. There is a criterion for this in `tasks/01`.
5. **Do not classify by regexing the provider's message at the API surface.** The whole point is that
   classification happens once, deterministically, near the adapter — and that the raw text is
   carried alongside, never replaced by a paraphrase.
6. **Do not add a re-validation sweep.** Persisted evidence makes a nightly "keep it fresh" job look
   *more* reasonable in a diff, and it is exactly the poller ADR 0068 forbids. Validation is on
   connect and on first use within a run. A background task, a scheduler row, or a cron entry in this
   unit is a spec failure regardless of test results.
7. **Do not migrate customers' deployed AWS stacks.** ADR 0084's suffix applies to newly rendered
   artifacts. We cannot change a resource in their account, and code that tries — or that assumes the
   suffixed name when reading — breaks every existing grant.
8. **Do not make the signed template URL long-lived or derivable.** It carries the grant's audience,
   which is the isolation control. Enumeration or replay from a browser history is the failure mode.
9. **Do not treat a first failing validate as final.** IAM/ARM propagation runs ~45–90 seconds; that
   is what `not_propagated` exists for. Storing a first failure as a settled `invalid` reintroduces
   the problem this unit is fixing, one layer down.
10. **`revoked` still writes nothing.** Do not build storage, UI or classification around it.
