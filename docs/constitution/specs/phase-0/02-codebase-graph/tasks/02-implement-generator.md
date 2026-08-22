# Task 02: Run Graphify and Adapter

**Spec:** [Codebase Graph Generation](../spec-plan.md)  
**Depends on:** Task 01, Spec 01 complete

---

## Steps

1. From eShop fork root, run:
   ```bash
   uv run --directory /path/to/meta-repo/tools/graphify graphify extract ./src --no-cluster
   ```
2. Run adapter:
   ```bash
   python /path/to/meta-repo/scripts/graphify_to_codebase_map.py graphify-out/graph.json -o codebase-map.json
   ```
3. Record node/edge/endpoint counts in task notes.

---

## Evaluation Criteria

- [ ] `graphify-out/graph.json` exists
- [ ] `codebase-map.json` at repo root passes JSON parse
- [ ] Meets spec success criteria thresholds (≥20 edges, ≥5 endpoints)

