# Task 01: Select Breaking Change Target

**Spec:** [Victim Branch & Breaking Change](../spec-plan.md)  
**Depends on:** Spec 03 Task 01 (high-risk file list)

---

## Objective

Choose a single breaking change with strong dependency fan-out for CIA demo.

---

## Steps

1. Review high-risk files from Product Constitution inspection.
2. Query `codebase-map.json` for nodes with highest outbound `edges`.
3. Propose 2 candidates; team picks one (record **D-10**).
4. Fill Expected Impact Summary appendix in spec plan.

---

## Evaluation Criteria

- [ ] Selected change affects a model/schema or shared helper
- [ ] Map shows ≥2 dependent files (inbound edges)
- [ ] D-10 recorded in Verified Decisions
- [ ] Expected Impact Summary appendix complete

---

## Verify Key Decisions

- [ ] Change is breaking by design (not backward-compatible alias)
