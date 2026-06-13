# Task 01: Inspect Guinea Pig Repository

**Spec:** [Product Constitution Bootstrap](../spec-plan.md)  
**Depends on:** Spec 01 Task 02, Spec 02 Task 03

---

## Objective

Gather evidence from the guinea pig repo to inform product-specific constitution rules.

---

## Steps

1. Read backend folder structure; note framework (FastAPI, Express, etc.).
2. Identify 3–5 **high-churn/high-risk** files (models, shared schemas, auth deps).
3. From `codebase-map.json`, list top imported modules (by edge count).
4. Summarize findings in ≤1 page (can live in PR description or temp notes — not committed unless useful).

---

## Evaluation Criteria

- [ ] Backend root path confirmed matches Spec 01
- [ ] High-risk file list contains ≥3 paths present in codebase map
- [ ] Findings sufficient to draft Knowledge Map and Change Impact Hints sections

---

## Verify Key Decisions

- [ ] D-07: Git-native storage confirmed
