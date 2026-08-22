# Task 02: PU Context Module

**Spec:** [Local Script Runner](../spec-plan.md)

---

## Steps

1. Add `pu_context.py` to guinea pig fork.
2. Load `codebase-map.json` from repo root.
3. Parse `git diff --name-only` paths; match nodes in map.
4. Walk inbound/outbound edges up to 2 hops.
5. Load `constitution/product/product-rules.md`; extract lines mentioning matched paths (simple substring match Phase 0).
6. Return JSON bundle per spec plan schema.

---

## Evaluation Criteria

- [ ] Unit smoke: given `CatalogItem.cs` path, returns ≥1 endpoint or entity
- [ ] Handles missing map file with clear error message
- [ ] No LLM calls in this module
