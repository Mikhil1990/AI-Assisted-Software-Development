# U1 · tasks/03 — Plain names everywhere they're visible, and the pages that describe them

**Session B, second task.** Starts only after `tasks/02`'s criteria are verified in the log.

## ⚠️ Before you start

- Read this spec's VD6 and VD9, and [§Review Notes](../spec-plan.md#review-notes) 7 and 8.
- **VD6 is closed, and it is display-only.** Every row in its table is decided; do not re-open a name,
  and do not rename an identifier, route, query key, API field or approval `type` value.
- `helpContent.generated.ts` is generated. Edit `docs/help/*.md`, then run
  `uv run python scripts/render_help_docs.py --write`, then `--check`.
- Find every visible occurrence first: `grep -rnE "Dossier|Vision Sections|arc42 §|observed|ratified|Callback benchmark" agent_monitoring/frontend/src --include=*.tsx --include=copy.ts`,
  and separate visible strings from identifiers before editing. Paste the visible list into the log.

## Steps

1. **Rename visible strings** per VD6 across `pages/`, `components/` and `copy.ts`: Feature (for
   Dossier / Feature Dossier), Product vision, Architecture description, draft / signed (only where the
   string shows a baseline or section status to a reader), Rework tracker. `APPROVAL_TITLE` copy that
   says "dossier" follows the same rule.
2. **Update existing test assertions** that match old copy (Review Note 8). No new test cases.
3. **Help pages.** In `docs/help/connect-your-repo-and-cloud.md` add a short section *After you
   connect*: Set up in the repo row, the Needed / Extras split, and the Product location (what it holds;
   that answering questions and signing the architecture description from Product are not built yet).
   In `docs/help/onboarding.md` "What onboarding creates", correct the claim that the architecture
   description is "waiting for your people to review and sign" to what is true today, and point to
   Product. Regenerate and check.
4. **Map and status rows.** `map/05-surface-map.md` — the nav sentence (six org-shell locations,
   order from ADR 0129) and the `/orgs/:orgId/product` SPA route; `map/04-data-contracts.md` — the
   "four top-level links" sentence; `docs/status/backend-ui.md` — the Settings / Connected repos
   description and a Product location line. Reconcile every section the `docs_sync` hook names.
5. **Close the spec.** Status line → `built`; implementation-log entry in
   `docs/status/phase-b-implementation-log.md` naming stream `frontend-ux`.

## Evaluation Criteria

- [ ] `grep -rnE ">[^<]*\bDossiers?\b|\"[^\"]*\bFeature Dossier\b" agent_monitoring/frontend/src --include=*.tsx`
      → 0 visible hits; any remaining `Dossier` match is an identifier. Signal: grep output pasted with a
      one-word classification per remaining line.
- [ ] `git diff agent_monitoring/frontend/src/api.ts agent_monitoring/frontend/src/types.ts` changes no
      exported name, route string or field name (Review Note 7). Signal: the diff, or "empty".
- [ ] `uv run python scripts/render_help_docs.py --check` exits 0.
- [ ] `grep -n "waiting for your people to review and sign" docs/help/onboarding.md` → 0.
- [ ] `map/05` and `map/04` diffs show the six-location list; `grep -n "four top-level" docs/constitution/product/map/04-data-contracts.md` → 0.
- [ ] `npm run build` exits 0; `npx vitest run` and `uv run pytest` before/after counts in the log, every
      changed assertion named.
- [ ] `uv run python scripts/spec_status_rollup.py --check` exits 0 after the Status flip.
