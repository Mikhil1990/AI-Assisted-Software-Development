# Task 03: Merge Memory Map

**Spec:** [Product Constitution Bootstrap](../spec-plan.md)  
**Depends on:** Task 02, Spec 02 complete

---

## Objective

Establish the consolidated Product Memory Map the PU Agent will query in Spec 05.

---

## Steps

1. Ensure `codebase-map.json` lives at repo root (D-05/D-08 verified).
2. Add **Knowledge Map** section cross-links in `product-rules.md`:
   - How to find entities by file path
   - How to walk `edges` for downstream impact
3. Document PU Agent lookup contract (preview for Spec 05):

```
Input:  list[str] modified_file_paths
Output: {
  "files": [...],      // nodes from map
  "edges": [...],      // inbound/outbound within 2 hops
  "entities": [...],
  "endpoints": [...],
  "rules": [...]       // excerpts from product-rules matching paths
}
```

4. Manual dry-run: pick one model file, hand-trace expected output, compare to map contents.

---

## Evaluation Criteria

- [ ] Map + rules co-located under `constitution/product/`
- [ ] Lookup contract documented in `product-rules.md` or spec plan appendix
- [ ] Manual dry-run documented (1 example, pass/fail)

---

## Success Criteria (spec-level)

All items in spec plan Success Criteria section checked.
