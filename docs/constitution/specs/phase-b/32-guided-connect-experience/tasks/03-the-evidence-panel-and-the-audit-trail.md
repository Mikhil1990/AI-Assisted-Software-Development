# R14 · tasks/03 — The evidence panel and the audit trail

## ⚠️ Before you start

- `tasks/01` must be done. **R13 `tasks/02` must be done** — this task calls
  `is_evidence_of_least_privilege` and must not re-implement it.
- Read [ADR 0081](../../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
  §5, [ADR 0082](../../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
  §5, and this spec's [§Review Notes](../spec-plan.md#review-notes) 5, 10, 12.
- Read [the playbook](../../../../../roadmap/connector-experience-playbook.md) §5 in full and §6 item 5.
- **This is the screen where a false security claim would be made.** The playbook is explicit: an
  evidence panel that renders a `SERVICE_DISABLED` denial as "look, we cannot read your logs" would be
  making a false security claim in the customer's own UI — the worst possible place for one. On the
  live GCP run, Error Reporting returned `403 SERVICE_DISABLED`, which is **identical for an
  over-privileged account** and therefore proves nothing; only the Cloud Logging `PERMISSION_DENIED`
  was proof. Classify before you display.
- The panel is also the product's best differentiator. Build it carefully rather than not at all.
- K7: ask before adding tests.

## Steps

1. **Render the negative control from stored, classified evidence only.** For each scope the grant did
   *not* request, show the read that was attempted and refused — and show it as **evidence** only when
   R13's class is `permission_denied`. Call `is_evidence_of_least_privilege`; do not re-derive the
   judgment, and do not pattern-match the message.

2. **Render inconclusive denials as inconclusive, in those words.** A `service_disabled` denial says
   the API is not enabled and that this tells us nothing about permissions. It is not hidden — hiding
   it would look like a gap — and it is not counted as proof.

3. **Three-state checks, from storage.** Pass, fail, and *not verifiable from here, and no role was
   widened to make it verifiable*. Iterate the checks array; never assume a fixed set of four names
   (`trust_policy_bound_to_this_grant` / `provider_bound_to_this_grant` /
   `scoped_to_resource_group` are three different names for the same idea). State the inversion where
   a customer will read it: on the pinning and least-privilege checks, **`checked: true` means the
   role is over-privileged.**

4. **The over-privilege warning sits beside the badge.** On every load, for `active` grants, until the
   customer narrows it — never in a collapsed section (playbook trap 3). It must appear for AWS and
   GCP prose warnings as well as Azure's `write_capable_roles`.

5. **The audit trail, per cloud.** Point the customer at their own logs, because a customer who can
   verify us independently does not have to trust our copy: AWS — CloudTrail shows the assumed-role
   identity `…/VyomGridFederatedReadRole-…/vyomgrid-<external-id-prefix>`, so **every call we make is
   attributable to a specific grant in their logs with no cooperation from us**; GCP — Cloud Audit
   Logs against the impersonated service account; Azure — the Activity Log against the consented
   enterprise application. `onboarding.md` §5 already documents all three for a security reviewer;
   link there rather than restating.

6. **Surface the GCP script's own output as connect-time evidence.** The script prints the project IAM
   policy showing the service account holds exactly one role, and the service-account policy showing a
   single `principal://…/subject/org:<uuid>` member with no `principalSet`. Echoing that back proves
   least privilege at connect time, before any validate runs.

7. **Date the evidence.** Stored evidence is shown with the timestamp it was gathered. Staleness is
   surfaced, never chased — no refresh-on-view, no background re-check (ADR 0068).

8. Reconcile `docs/help/onboarding.md` and the playbook §6 item 5 / §9 (add whatever a real
   walkthrough finds).

## Evaluation Criteria

1. A grant whose stored evidence contains a `permission_denied` denial renders that denial as
   evidence. A grant whose stored evidence contains a `service_disabled` denial renders it as
   **inconclusive**, with wording that does not claim a permission boundary. Show both renders.
2. `grep -rn "SERVICE_DISABLED\|PERMISSION_DENIED\|service_disabled\|permission_denied" <the evidence
   component>` shows the component branching on the **class**, with no regex or substring match on a
   provider message.
3. The component calls `is_evidence_of_least_privilege` (or the API field derived from it) and
   contains no second implementation of that judgment.
4. A check with `checked: false` renders in a third visual state, distinct from both pass and fail,
   with the *not verifiable from here* explanation. Show it.
5. The evidence panel renders correctly for a checks array with names it has never seen — inject an
   unknown check name and assert it appears rather than being dropped. Review Note: names are not
   stable across clouds.
6. An `active` AWS grant carrying a prose over-privilege warning and an **empty** `write_capable_roles`
   renders the warning beside the badge on a fresh page load. This is the Azure-only-field trap; it is
   a required criterion, not an optional one.
7. The warning is not inside a collapsible element — assert on the rendered structure.
8. Each cloud's panel links to that cloud's audit trail, and the AWS text names the assumed-role
   identity shape including the `external_id` prefix.
9. Evidence renders with its gathered-at timestamp, and no code path re-runs validation on view.
   `grep` the component for a validate call on mount; expect none.
10. `grep -rniE "setInterval|setTimeout\(.*validat|poll|refresh" <the evidence component>` finds no
    periodic re-check. ADR 0068.
11. `uv run pytest` — count before and after. `npx tsc -b && npm run build` exits 0.
12. The log states plainly which criteria were verified by source-level assertion rather than by a
    rendered tree, and whether a live browser walkthrough happened.

## Out of scope for this task

Running new probes to generate evidence (the panel renders what validate already stored), any model
involvement (R15), scope editing, changing what a grant can read.
