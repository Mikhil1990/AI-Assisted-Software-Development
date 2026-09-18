# U3 · tasks/06 — Widen the part label vocabulary to eight roles

**Session F.** Stream `frontend-ux`. No migration. Reopens the spec (Status line moves off `built`
until this task closes it again).

## ⚠️ Before you start

- Read ADR 0141's 2026-09-18 amendment in full — it is the whole of what this task implements. No
  decisions remain open; this task states what was decided, it does not re-open it.
- **Closed:** the label set is `backend｜frontend｜database｜deploy｜docs｜tests｜config｜other` (eight,
  `other` stays last as the catch-all). Every label writes a real roster block with its own `kind`
  (no "doc-priority only" exemption for any label). No migration — `product_blocks.kind` is free-text.
- Read before editing: `agent_monitoring/frontend/src/pages/Product.tsx` (the `PART_ROLES` constant
  and `PartLabel` component, ~lines 727-838), `agent_core/agents/product_import.py` (`_ROLE_TO_KIND`
  and its two call sites, ~lines 37-129), `agent_monitoring/api/_helpers.py` (`PRODUCT_BLOCK_KINDS`
  and `ProductBlockUpsertRequest`, ~line 687), `agent_core/ontology/product_ontology.v3.json` (the
  `parts.role` item field, ~lines 53-58), `agent_core/prompts/onboarding_interview/skills/repos-and-parts.md`.
  Record `uv run pytest` and `npx vitest run` counts before the first edit.

## Steps

1. `agent_monitoring/frontend/src/pages/Product.tsx` — widen `PART_ROLES` to
   `["backend", "frontend", "database", "deploy", "docs", "tests", "config", "other"]`. No other
   change to `PartLabel` — it already maps the array to `<option>`s.
2. `agent_core/agents/product_import.py` — add to `_ROLE_TO_KIND`: `"deploy": "infra"`,
   `"docs": "docs"`, `"tests": "test"`, `"config": "config"`.
3. `agent_monitoring/api/_helpers.py` — widen `PRODUCT_BLOCK_KINDS` to add `"infra"`, `"docs"`,
   `"test"`, `"config"` to the existing six.
4. `agent_core/ontology/product_ontology.v3.json` — widen the `parts.role` item field's
   `enum_values` to the eight labels; update its `question` text to name all eight so the AI can
   actually propose the new roles during the onboarding interview, not just a human via the dropdown.
5. `agent_core/prompts/onboarding_interview/skills/repos-and-parts.md` — update the prose at the two
   places listing the four roles (the intro and the ambiguity-check line) to the eight.
6. Grep for any other place hard-coding the four-only list and update it if it describes *current*
   behavior (not historical ADR prose, which stays as written per the append-only convention):
   `docs/vision/the-product-brain.md`, `docs/help/onboarding.md`,
   `docs/constitution/product/map/04-data-contracts.md`. Confirm `product_ontology.v2.json` is
   superseded by v3 before deciding whether it needs the same edit (it may be dead and out of scope).
7. Close the spec: Status line back to `built · <date>` naming this task, implementation log entry,
   `map/04` data-contracts row for the widened `kind`/`role` enums if that row lists the old four.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | All four touch points agree | `PART_ROLES`, `_ROLE_TO_KIND` keys, ontology `enum_values`, and `PRODUCT_BLOCK_KINDS` each list the same eight labels / ten kinds — diff the four lists by hand or a one-off script |
| 2 | No stale four-only list left in live docs/prompts | `grep -rn "backend.*frontend.*database.*other\|backend｜frontend｜database｜other" agent_core/ agent_monitoring/frontend/src docs/help docs/vision docs/constitution/product/map` → no hits outside historical ADR text |
| 3 | New label writes a real roster block | fixture: tick a folder as `deploy`, run `sync_roster_from_parts` (or the onboarding path that calls it) → resulting `product_block.kind == "infra"` (DB read or unit-level call) |
| 4 | SPA edit route accepts the new kinds | `POST /api/products/{id}/blocks` with `kind: "infra"` (and the other three) → 200, not 422 |
| 5 | AI can propose the new roles | onboarding-interview fixture with a Terraform-only folder → interview response's `role` is `deploy`, not silently `other` (grep the ontology enum is read from v3, not a cached v2 copy) |
| 6 | No regressions | `uv run pytest` count ≥ baseline; `npx vitest run` count ≥ baseline; `npx tsc --noEmit` exit 0; no new tests added unless asked (K7) |
| 7 | Doc/status close-out | Status line updated, implementation log entry appended, `map/04` row current if it named the old four |
