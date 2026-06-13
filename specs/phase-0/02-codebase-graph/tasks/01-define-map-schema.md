# Task 01: Define Codebase Map Schema

**Spec:** [Codebase Graph Generation](../spec-plan.md)

---

## Objective

Lock the v1 JSON schema for `codebase-map.json` before implementation.

---

## Steps

1. Confirm guinea pig stack from Spec 01 D-01.
2. Finalize output path (D-05).
3. Document required top-level keys: `version`, `generated_at`, `root`, `files`, `edges`, `endpoints`, `entities`.
4. Add optional `limitations` string array for static analysis gaps.
5. Add one minimal valid example JSON (5–10 lines) inline in spec plan or a `schema.example.json` in guinea pig fork at implementation time.

---

## Evaluation Criteria

- [ ] Schema documented in spec plan or companion file referenced from spec plan
- [ ] D-05 path recorded in Verified Decisions
- [ ] Schema is sufficient for PU Agent to resolve: file → imports, file → endpoints, model → fields

---

## Verify Key Decisions

- [ ] D-04: Custom script vs external graphify tool — **must be explicit**
- [ ] D-06: Test file inclusion policy documented
