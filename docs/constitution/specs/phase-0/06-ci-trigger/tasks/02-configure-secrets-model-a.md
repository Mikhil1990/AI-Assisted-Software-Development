# Task 02: Configure Secrets (Model A — Customer-hosted)

**Spec:** [CI Trigger & Deployment Topology](../spec-plan.md)  
**Deployment model:** **A**

---

## Steps

1. Open guinea pig fork → Settings → Secrets and variables → Actions.
2. Add repository secret `FIREWORKS_API_KEY` (customer-owned; value from local config — never commit).
3. Document that in production Model A, **customer** owns this secret in **their** GitHub org.

---

## Evaluation Criteria

- [ ] Secret exists on fork
- [ ] Workflow env references `secrets.FIREWORKS_API_KEY` only (not inline key)
- [ ] Team notes record: Model A = secrets live in customer GitHub, not vendor Key Vault

---

## Security

Rotate key if exposed. For enterprise Model A, document optional GitHub Environment secrets (itemList #13 Option B).
