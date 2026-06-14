# Task 04: Document Model B Contract (Vendor-hosted — Phase 1 prep)

**Spec:** [CI Trigger & Deployment Topology](../spec-plan.md)  
**Deployment model:** **B** — vendor Azure Function + GitHub App  
**Executed in:** Spec 09 (serverless framework); this task locks the contract early

---

## Objective

Capture the API and permission contract for Model B so Spec 09 implementation does not drift from this spec.

---

## Steps

1. Draft GitHub App permission matrix (minimum scopes) in Spec 09 or link from here:
   - `contents: read`
   - `pull_requests: write`
   - `metadata: read`
2. Define webhook payload handling: events `pull_request` (opened, synchronize, reopened).
3. Specify signature validation: HMAC SHA-256 `X-Hub-Signature-256` (D-20).
4. Define tenant config schema stub:
   ```json
   {
     "tenant_id": "...",
     "deployment_model": "B",
     "github_installation_id": 12345,
     "repos": ["org/eshop-fork"],
     "artifacts": { "codebase_map_uri": "...", "constitution_uri": "..." }
   }
   ```
5. Confirm **mutual exclusion** with Model A on same repo (config flag or install-time check).
6. Add cross-reference from Spec 09 plan when created.

---

## Evaluation Criteria

- [ ] Model B steps in spec plan match this task contract
- [ ] No requirement for customer `.github/workflows/` when Model B alone is selected
- [ ] Agent History / audit requirement noted for Spec 09

---

## Verify Key Decisions

- [ ] D-19: Both models remain supported in product
- [ ] D-20: Webhook signature validation required for Model B
- [ ] D-21: Azure Function is Phase 1 implementation target
