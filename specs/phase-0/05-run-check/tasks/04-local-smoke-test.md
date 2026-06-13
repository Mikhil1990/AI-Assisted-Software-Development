# Task 04: Local Smoke Test

**Spec:** [Local Script Runner](../spec-plan.md)  
**Depends on:** Task 03, Spec 04 victim branch

---

## Steps

1. Checkout `test/breaking-change` in guinea pig fork.
2. Run `python run_check.py --local` with `config/local.json` or env vars.
3. Verify report mentions expected downstream files from Spec 04 appendix.
4. Record sample report excerpt in spec plan (redact if needed).

---

## Evaluation Criteria

- [ ] Fireworks call returns 200
- [ ] Report severity is 🔴 or 🟡 for intentional breaking change
- [ ] At least one API and one schema/db bullet present
