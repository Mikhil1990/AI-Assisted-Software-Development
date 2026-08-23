# Task 02: `GET /api/tenants` and the UI Switcher

**Spec:** [Multi-Tenant Registry & Scope](../spec-plan.md) — Implementation Plan steps 3–5

---

## Steps

1. Add `GET /api/tenants` to `agent_monitoring/api.py`, reading the existing `TenantRegistry`.
   Follow the `/api/runs` routes for shape.
2. Return `tenant_id`, `deployment_model`, `repos[]`, `cloud_provider` **only**. Never return
   `key_vault_uri`, `secrets_manager_arn`, `secret_manager_project`, or any credential — this
   API has no authentication.
3. Replace the free-text tenant filter in `agent_monitoring/frontend/src/RunList.tsx` with a
   dropdown populated from the endpoint. Keep free text as a fallback when the list is empty.
4. Write the manual tenant-onboarding sequence into a dated `docs/status/` entry — it is
   currently undocumented, and documenting it may satisfy Decision 2 outright.

---

## Evaluation Criteria

- [ ] The endpoint exposes no credential or secret-store binding
- [ ] The switcher lists real tenants and filters the run list
- [ ] The UI degrades gracefully when the registry is empty or unreadable
- [ ] Onboarding a second tenant can be followed from the written steps alone
