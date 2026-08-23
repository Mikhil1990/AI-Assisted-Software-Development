# Task 01: IaC Template Parsing (No Cloud Credentials)

**Spec:** [Infra & Messaging Digest](../spec-plan.md) — Implementation Plan steps 1–4
**Depends on:** **Decision 1 — whether this belongs in the product at all. The spec's Review
Notes make resolving that the precondition for any work here. Do not skip it.**

---

## Steps

1. Confirm Decision 1 with the user. This is the *"least connected item on the roadmap"* and
   the spec openly questions whether it should exist.
2. Create the module under `agent_core/`. Discover IaC files for the **one** format chosen in
   Decision 2.
3. Parse into a normalized `DeclaredResource` set. Keep format-specific parsing confined to a
   single adapter function so a second format is additive, not a rewrite.
4. Persist via the shared `audit_reports` table with `kind='infra'` — no second report table.
5. Register as an `agent-cli` action.
6. **This task must run with zero cloud credentials.** Nothing here may import a cloud SDK.

---

## Evaluation Criteria

- [ ] Runs end to end with no cloud credentials configured
- [ ] One IaC format parses correctly; no second format was started
- [ ] Format-specific logic is confined to one adapter function
- [ ] No cloud SDK is imported anywhere in this module
- [ ] Reuses `audit_reports`
