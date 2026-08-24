# Task 01: IaC Template Parsing (No Cloud Credentials)

**Spec:** [Infra & Messaging Digest](../spec-plan.md) — Implementation Plan steps 1–4
**Depends on:** Verified Decisions 1 (build, template-only), 2 (Bicep), and 6 (surface is a run
type within Activity) — all closed 2026-08-25. Do not re-open any of them here.

---

## ⚠️ Before you start

- **Bicep only.** No second format, not even a stub for one — Verified Decision 2 closed this to
  one format precisely so parsing doesn't fragment across formats before the first one proves out.
- **Zero cloud SDK imports, anywhere in this module.** That is the credential boundary Verified
  Decision 3 drew, enforced structurally, not by convention.
- Reuse `audit_reports` (`kind='infra'`) — do not add a second report table.

---

## Steps

1. Create the module under `agent_core/`. Discover `.bicep` files in the target repo.
2. Parse into a normalized `DeclaredResource` set. Keep the Bicep-specific parsing confined to a
   single adapter function, so a second format later is additive, not a rewrite.
3. Persist via the shared `audit_reports` table with `kind='infra'`.
4. Register as an `agent-cli` action.

---

## Evaluation Criteria

- [ ] Runs end to end with no cloud credentials configured
- [ ] Bicep parses correctly; no second format was started
- [ ] Format-specific logic is confined to one adapter function
- [ ] No cloud SDK is imported anywhere in this module
- [ ] Reuses `audit_reports`
