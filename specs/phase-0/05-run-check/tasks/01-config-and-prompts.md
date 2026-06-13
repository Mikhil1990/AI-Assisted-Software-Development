# Task 01: Config and Prompts

**Spec:** [Local Script Runner](../spec-plan.md)

---

## Steps

1. Ensure `config/config.example.json` exists in meta-repo (committed).
2. Ensure `config/local.json` exists locally with Fireworks key (gitignored).
3. Create `agents/prompts/change-impact-system.md` with blast-radius instructions for .NET microservices.
4. Create `agents/prompts/change-impact-user-template.md` with `{{DIFF}}` and `{{PU_CONTEXT}}`.
5. Document `RUN_CHECK_CONFIG` and `AGENTS_PROMPTS_DIR` env vars in spec plan if paths differ on CI.

---

## Evaluation Criteria

- [ ] `config.example.json` has no real secrets
- [ ] `.gitignore` includes `config/local.json`
- [ ] CIA system prompt requires all 6 report sections from spec plan
