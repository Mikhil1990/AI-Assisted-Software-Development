# U2 · tasks/06 — Sign-off requests, the product import, blocks and seams, and the docs

**Session C — this task alone.** Session B must be closed in the implementation log first.

## ⚠️ Before you start

- Read ADR 0134 §2, §3, §5 and the spec's VD7, VD8, VD10, VD11, VD12 and all ten Review Notes.
- **Closed:** *Ask for sign-off* only **opens** a `section_ratification` (existing
  `openSectionRatification`); the substitute label is computed from `persona ∉ ALLOWED_ORG_PERSONAS`, no
  new field; import is admin-only and synchronous; blocks/seams read-only and hidden when empty; no mirror,
  wiki or sections 02/04–11 cards.
- Read `api.ts` `openSectionRatification`; `pages/Inbox*` / approval card rendering for
  `section_ratification`; `Dossier.tsx:600-684` (how blocks/seams are already labelled); `_helpers.py`
  `ProductImportRequest` and `agent_core/agents/product_import.py` (the conflict response shape).
- The persona label source is the existing SPA persona label map; `sre_ops` is the only org-scoped persona
  today (`personas.py`). Hard-code nothing else as org-scoped.

## Steps

1. **Ask for sign-off.** On the architecture description, each `observed` section with no open
   `section_ratification` shows **Ask for sign-off**, calling `openSectionRatification` with the section's
   accountable persona. A section with an open one shows "Waiting for <assignee name>" and, when the
   persona is not org-scoped, "signing as substitute for <persona label>". The strip's Drafted action
   (`tasks/04`) now renders *Ask for sign-off* and opens all unrequested sections at once. Stale *Re-sign*
   uses the same call.
2. **Inbox label.** The `section_ratification` card shows the same substitute label.
3. **Import.** `api.ts` `importProduct(productId, {order?, resolutions?})` and `fetchProductBlocks` /
   `fetchProductSeams`. For admins, once the `repositories` answer exists and no blocks exist: **Import your
   product**. A conflict response renders one row per `block_key` with the four plain-word choices (VD8)
   and **Continue**; success refetches blocks.
4. **Blocks and seams (VD10).** "Parts of your product" and "Connections between parts", read-only, hidden
   when `blocks` is empty.
5. **Not built (VD11).** Under the architecture description: "Other sections are not drafted automatically
   yet."
6. **Help and map.** `docs/help/onboarding.md` and `connect-your-repo-and-cloud.md`: the four stages and
   what each needs from a person (plain words, ADR 0045 audience); regenerate with
   `uv run python scripts/render_help_docs.py --write` then `--check` (never hand-edit
   `helpContent.generated.ts`). `map/05-surface-map.md` Product row; `map/01-feature-map.md` U2 row;
   `docs/status/backend-ui.md` Product description.
7. **Close the spec.** Flip Status to `built` with the test counts, append the implementation-log entry,
   `uv run python scripts/spec_status_rollup.py --check` exit 0.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Ask for sign-off opens, never approves | click on section 01 → network: one `POST /api/baseline/sections/{id}/ratification` 201, `assigned_to` = earliest admin; no `/approve` call; section still `observed` |
| 2 | Substitute label on Product and Inbox | screenshots of both for a section 01 request |
| 3 | The signer's approve still works from the Inbox and Product then shows **signed** | approve in Inbox → `GET …/baseline` row `ratified`; Product screenshot |
| 4 | Import conflict round-trip | local DB with an existing block of the same key: first import → conflict rows rendered (screenshot + body); choose *Keep what's there* → Continue → 200; blocks list renders |
| 5 | Member sees no import button | member screenshot |
| 6 | No empty cards | with zero blocks: `Parts of your product` absent from the DOM; no mirror/wiki text: `grep -rn "mirror\|wiki" agent_monitoring/frontend/src/pages/Product.tsx` → no output |
| 7 | Help regenerated, not hand-edited | `render_help_docs.py --check` exit 0 |
| 8 | Rollup | `spec_status_rollup.py --check` exit 0 after the Status flip |
| 9 | Build and tests | `npm run build` exit 0; `npx vitest run` and `uv run pytest` counts in the log |
