# Task 02: Live Cloud Queries and Drift Detection

**Spec:** [Infra & Messaging Digest](../spec-plan.md) — Implementation Plan steps 5–7
**Depends on:** Task 01; **Decisions 3, 4, and 5**
**Note:** This crosses the credential boundary and should be a **separate approval** from
Task 01 under `99-execution-enforcement.md`'s anti-bloat limits.

---

## Steps

1. Add read-only cloud queries under `agent_core/integrations/`, for the single cloud chosen
   in Decision 4.
2. Resolve credentials via `SecretResolver` + `TenantEnvironment`'s existing per-cloud
   bindings (`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project`). These
   schema fields already exist — do not add new ones.
3. **Read-only by construction:** use read-only SDK clients and require credentials scoped to
   read-only roles, so a write is *impossible* rather than merely absent.
4. Diff declared (Task 01) against actual. Emit drift items filtered per Decision 5 — the
   Success Criteria require actionable items, not a resource inventory.
5. Narrate via the `LLMClient` protocol with cloud-agnostic prompts.

---

## Evaluation Criteria

- [ ] No code path can modify cloud infrastructure — verified by reading every SDK call site
- [ ] Credentials come only from `SecretResolver` / `TenantEnvironment`
- [ ] Output is drift, not an inventory listing
- [ ] Prompts contain no cloud-specific vocabulary
- [ ] Task 01 still runs standalone with no credentials
