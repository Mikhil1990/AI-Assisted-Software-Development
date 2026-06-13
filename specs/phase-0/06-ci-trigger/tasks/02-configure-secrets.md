# Task 02: Configure Secrets

**Spec:** [CI Trigger](../spec-plan.md)

---

## Steps

1. Open guinea pig fork on GitHub → Settings → Secrets and variables → Actions.
2. Add repository secret `FIREWORKS_API_KEY` (value from local config — do not commit).
3. Document in team notes that secret lives on fork only.

---

## Evaluation Criteria

- [ ] Secret exists on fork
- [ ] Workflow env references `secrets.FIREWORKS_API_KEY` only (not inline key)

---

## Security

Rotate key if it was ever pasted in chat or committed. Never log secret value.
