# Task 02: Route Mapping and Digest Delivery

**Spec:** [Prod UX Error Digest](../spec-plan.md) — Implementation Plan steps 4–8
**Depends on:** Task 01; **Decisions 3, 5, and 6**

---

## Steps

1. **Test Decision 6's assumption before building on it.** Planned Scope item 3 assumes
   `codebase-map.json`'s `endpoints[]` is the trace target, but those are *backend* routes
   (`Endpoint.handler_file`) — a frontend console error may map to no endpoint at all. Verify
   against real data first; if it does not hold, the mapping approach changes.
2. Map each error group to a route via `CodebaseMap.get_relevant_endpoints(files)`.
3. Per Decision 5, handle unmapped errors explicitly — report them ungrouped rather than
   dropping them. Silent dropping hides exactly the errors you most need.
4. Persist via the shared `audit_reports` table with `kind='ux_errors'`. Do **not** add a
   second report table.
5. Deliver to the surface chosen in Decision 3. **A digest is not an approval** — if it lands
   in the inbox it needs an item type carrying no approve/reject semantics, or the inbox's
   meaning is diluted into a notification feed.

---

## Evaluation Criteria

- [ ] Each mapped entry names a route and a handler file
- [ ] Unmapped errors are visible, not dropped
- [ ] Digests are visually and structurally distinguishable from pending decisions
- [ ] No approve/reject action is offered on a digest
- [ ] Reuses `audit_reports`, adding no second table
