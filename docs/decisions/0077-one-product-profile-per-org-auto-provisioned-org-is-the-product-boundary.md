# 0077. One product profile per org, auto-provisioned — the org is the product boundary for v1

**Status:** Accepted — **built** (unit D6, spec phase-d/13, 2026-09-01: the auto-provisioned per-org profile wired into onboarding; amended by [0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md))
**Date:** 2026-09-01
**Builds on:** [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
(the ontology is authored, the interview is LLM-run, answers land in a `product_profile` store — this
ADR only decides the *grain and lifecycle* of that store, which §4 left to a task file),
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (each team is its own org,
`org_id ≡ tenant_id`, no hierarchy — the same reasoning applies one level down: a second product is a
second org, not a sub-structure inside one).
**Scopes:** unit **D6** in [roadmap/unit-catalog.md](../roadmap/unit-catalog.md); spec
[phase-d/13](../constitution/specs/phase-d/13-product-ontology-and-onboarding-interview/spec-plan.md)
`tasks/03`, and the carried-over open item from `tasks/02` (no defined `product_profile_id` for a
live onboarding run).

## Context

[ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) §4
put interview answers in a new `product_profiles` / `product_profile_answers` store and said "a
product may span repos; `repo_connections` rows associate to it" — but deferred *how* a profile is
created, *who* names it, and *how* a repo associates, explicitly to a task file (spec §Risks — the
`product_id` grain row). `tasks/01` created the tables with no repo FK and no creating route;
`tasks/02` built `RepoOnboarder.run(run_interview=…)` and `run_and_report_onboarding_interview`, both
taking a `product_profile_id`, but could not wire them into `cmd_onboard_repo` because nothing
resolves that id for a real run. `tasks/03` — the admin checklist and the onboarding sequence — is
where the profile becomes visible, so it is where the grain must be decided.

Three shapes were on the table:

1. **One profile per org**, auto-provisioned on first onboard, named after the org.
2. **One profile per `repo_connection`**, auto-provisioned per repo.
3. **Admin explicitly creates and names each product** and associates repos in the SPA.

## Decision

**An org has exactly one product profile. It is auto-provisioned — created on demand the first time
anything needs it (a live onboarding run, or the admin opening the checklist) — and named after the
org.** A product that spans several repositories is simply several `repo_connections` in the same
org, all answering the same profile. There is no per-repo profile, no `repo_connections` →
`product_profiles` foreign key, and no create/name UI.

**A team with a genuinely separate second product connects it as a separate org** — the same answer
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) gives for two teams sharing a
monorepo. `org_id` is the product boundary.

Mechanically: `db.get_or_create_org_product_profile(conn, org_id, name, ontology_version)` (both
backends, ADR 0007) returns the earliest-created profile row for the org, creating it pinned to the
current authored ontology version if absent. `POST /api/orgs/{org_id}/product-profile` exposes the
same get-or-create to any org member and to the org's scoped PAT; `_resolve_org_product_profile_id`
in `cmd_onboard_repo` calls it — directly against the DB on the hosted worker, over HTTP
(`hosted_client.ensure_org_product_profile`) from the customer's own runtime.

## Consequences

- **The `tasks/02` open item is closed.** `cmd_onboard_repo` now wires the interview in for every
  org-scoped onboard, best-effort (a resolution or LLM failure is the `interview` step's reported
  state, never a failed onboard — same posture as `derive_baseline`).
- **`product_profiles.name` and `ontology_version` stay as designed**; a later unit that needs
  several products per org adds a create route and a repo-association table without a migration to
  the answer store — the `product_profile_id` column already carries the grain.
- **The checklist is one profile's completeness**, not a product picker — matching `tasks/03`'s
  stated scope (a category checklist, not product management).
- **This is a v1 scoping call, revisitable on evidence.** If a real customer needs two products under
  one billing org before we build multi-product, that is a new ADR, not a silent schema change.
- Does **not** touch [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
  §4's write-through rule: `org_runtime_config` and `repo_connections` stay authoritative for the
  facts they own; the single profile still only records that a field was asked and answered.
