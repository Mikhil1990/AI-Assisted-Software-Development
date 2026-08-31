# 0067. Each team is its own org — there are no sub-orgs

**Status:** Accepted
**Date:** 2026-08-31

## Context

Every tenant-shaped decision so far has assumed a flat org: the hosted org **is** the tenant,
`org_id ≡ tenant_id` ([ADR 0065](0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md));
the earliest Auth0 member of an org is its admin
([ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md));
the org connection is the unit that is sold
([ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)); persona
slots are assigned per org ([ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md),
[0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md),
[0063](0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)).

What was never written down is the question those assumptions dodge: **when a customer company
has several teams, is that one org with teams inside it, or several orgs?** Left unstated, every
future spec touching approvals, persona slots, dossier scope or the codebase index has to re-derive
an answer, and the cheap answer — "add a `team_id` column, we'll need it eventually" — silently
introduces a second scoping axis into a schema that currently has exactly one.

The concrete case that forces the call: two teams at one company share a monorepo.

## Decision

**We sign each team as its own org. There is no sub-org, department, or team-within-org concept,
and we are not building one.** The org is the only tenancy boundary; `org_id ≡ tenant_id` remains
the whole of it.

Two teams sharing a monorepo therefore **onboard that repository twice, into two isolated
indexes** — two orgs, two codebase graphs, two sets of dossiers, two approval queues, two persona
slot assignments. **This duplication is accepted, not a defect to be engineered away.**

The reasoning is that a second scoping axis is not free anywhere it appears. Persona slots, the
approval queue, `org_runtime_config`, the dossier, the baseline `Section` and its correspondence
edges are all currently scoped by exactly one id. Adding teams means every one of those must answer
"org-level or team-level?", and the questions that follow — does a team admin exist, can a team
override org runtime config, whose signature ratifies a section a second team also depends on — are
product questions we have no customer evidence to answer. Duplicated indexing costs storage and one
extra onboarding run; a premature hierarchy costs a schema migration and a decision model we would
have to guess at.

Rejected: **one org with teams inside it** — the shape most SaaS products converge on eventually,
but every part of it is speculative today and it contradicts ADR 0031's framing that the *connection*
is the unit sold. Also rejected: **a shared index across orgs** to de-duplicate the monorepo case —
that punctures the tenancy boundary ADR 0065 just established, in exchange for saving one index.

## Consequences

- **Easier.** Every scoping question already has its answer: org. No spec needs to ask whether a
  new table is org- or team-scoped. Isolation between customers and between teams is the same
  mechanism, tested once.
- **Accepted cost.** A monorepo shared by *n* teams is indexed *n* times, and a baseline section
  ratified by one team is invisible to the other — they will ratify it independently. If a customer
  finds this intolerable in practice, that is real evidence and this ADR is superseded, not patched.
- **Ruled out.** No `team_id`, no nested-org table, no team-scoped role beyond the binary
  `admin｜member` of ADR 0045. A future ADR may introduce hierarchy; no spec may assume it.
- **Billing and identity follow the org.** One team, one org connection, one admin.
