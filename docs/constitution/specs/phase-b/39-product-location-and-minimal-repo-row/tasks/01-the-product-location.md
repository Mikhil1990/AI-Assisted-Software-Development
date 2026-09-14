# U1 · tasks/01 — The Product location

**Session A — this task alone.**

## ⚠️ Before you start

- Read [ADR 0129](../../../../../decisions/0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)
  in full, and this spec's [§Verified Decisions](../spec-plan.md#verified-decisions) VD2, VD3, VD6, VD8
  and [§Review Notes](../spec-plan.md#review-notes) 4, 5, 6.
- **VD2 is closed.** Product is a location at `/orgs/:orgId/product`. Not a Settings sub-section, not a
  per-repo page, not a tab inside Activity.
- **VD1 is closed.** No stage model, no new API field, no sign-off / answer / confirm control. Those are
  U2. If a panel looks useless without one, render the VD8 honesty line — do not build the control.
- Read `components/Nav.tsx`, `App.tsx` (routes 258-270), `pages/Settings/{ReposSection,ProductProfilePanel,BaselinePanel,BenchmarkPanel}.tsx`,
  `copy.ts` (`ARC42_SECTION_LABEL`), and `api.ts` `ensureOrgProductProfile` / `fetchProductBenchmark`.
  There is no product-baseline list fetch in `api.ts` today; the route `GET /api/products/{id}/baseline`
  exists ([_app.py](../../../../../../agent_monitoring/api/_app.py) `api_get_product_baseline`) and
  returns the same row shape plus `has_stale_ratification`.
- Record `uv run pytest` and `npx vitest run` (in `agent_monitoring/frontend`) counts before the first edit.
- **Empty on production is expected, not a regression** (added 2026-09-14, no scope change): a hosted
  onboard currently saves no baseline sections, mirror files or profile answers — they spool inside the
  container (`frontend-ux.md` § *a succeeded hosted onboard saves nothing it produced*; a code-lane
  candidate in the unit catalog's U2 entry). For the author's connection the architecture description
  is empty and the profile has 0 answers. Verify rendering against locally stubbed rows and say so in
  the log; do not fix the server here.
  - *2026-09-15:* fixed in code ([ADR 0131](../../../../../decisions/0131-the-hosted-worker-stores-runtime-ingest-in-process-through-the-routes-own-function.md)) —
    the hosted worker now stores all three in-process; verified locally, **not yet on production** until
    it is deployed and the connection re-scanned. Check the latest `frontend-ux.md` entry before
    assuming production is still empty.

## Steps

1. **Route + nav.** Add `product` under the `/orgs/:orgId` shell in `App.tsx` (lazy page
   `pages/Product.tsx`). Add a *Product* `NavLink` in `Nav.tsx` between Activity and Agents. Nothing in
   either branches on role or persona.
2. **Page skeleton.** `PageHeader` title "Product", description in one plain sentence: what the
   platform has learned about your product, and what still needs a person.
3. **Product profile.** Move `ProductProfilePanel` here unchanged in behavior. Add subtitle "questions
   about your product" and the VD8 line (answers fill in when setup runs; answering here is not built
   yet). Keep its Inbox link for "awaiting your signature".
   **Fix the version mismatch (VD10):** the panel loads the question list with `fetchOntology(orgId)`,
   which sends no version and so gets the route's default (**v1** — corrected 2026-09-14, see VD10),
   while the progress numbers are computed against the *profile's stored* `ontology_version` (v2 for
   every profile created since D8). Pass the profile's `ontology_version` to `fetchOntology`
   (the route already accepts `?version=`), so both halves read the same version.
4. **Architecture description.** Add `fetchProductBaseline(productId)` to `api.ts` → `GET
   /products/{id}/baseline`. Render one list for the product: `ARC42_SECTION_LABEL` title (fallback
   "Section NN"), `vN`, **draft** for `observed`, **signed** for `ratified`, and the existing stale badge
   text. Zero rows → one line: "Not drafted yet — it's written the first time a repository is set up."
   Delete `BaselinePanel.tsx` once nothing imports it.
5. **Rework tracker.** Move `BenchmarkPanel` here, retitled per VD6; render nothing when `per_feature`
   is empty; do not render the server `note`; column header "Feature" not "Dossier".
6. **Product vision link.** For each connected repo, a link "Product vision — for a product you haven't
   built yet" to the existing `repos/:repoId/vision-sections` route. If there are no repos, one line
   pointing to Settings → Connected repos.
7. **Remove from Settings.** `ReposSection` no longer renders `ProductProfilePanel`, `BenchmarkPanel`
   or `BaselinePanel`.

## Evaluation Criteria

- [ ] `npm run build` in `agent_monitoring/frontend` exits 0. Signal: exit code.
- [ ] `grep -c "ProductProfilePanel\|BenchmarkPanel\|BaselinePanel" agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx` → **0**.
- [ ] `grep -rn "BaselinePanel" agent_monitoring/frontend/src` → no matches (file deleted, no importers).
- [ ] `Nav.tsx` renders exactly six org-shell links in the order Inbox, Activity, Product, Agents,
      Sessions, Settings (plus Help). Signal: the rendered sidebar (screenshot or DOM text) pasted.
- [ ] `git diff` on `Nav.tsx`/`App.tsx`/`pages/Product.tsx` contains no `role`, `isAdmin` or persona
      check deciding whether Product or any of its panels render (admin-only controls inside moved
      panels keep their existing gating).
- [ ] The architecture description is fetched **once per page load** from `/products/{id}/baseline`.
      Signal: the browser network log for one load of Product — one request, no per-repo baseline calls.
- [ ] On the author's org (repo `Mikhil1990/personalAgent`): Product renders the profile, the
      architecture description (rows or the "not drafted yet" line), and no rework tracker (no closed
      features). Signal: screenshot.
- [ ] No card, heading or placeholder for the documentation mirror, wiki, blocks/seams or sections
      02/04/06/08/09 exists on Product (Review Note 4). Signal: `grep -n "mirror\|wiki\|seam" pages/Product.tsx` → 0.
- [ ] The profile panel requests the ontology **at the profile's `ontology_version`**. Signal: the
      network log shows `/ontology?org_id=…&version=N` with N equal to the profile's stored version; and
      no category under "No required questions" shows a "still needed" line. Record the author's org's
      stored version in the log (it is 1 per the 2026-09-14 diagnostic, so no visible change is
      expected there; the fix matters for v2 profiles).
- [ ] `uv run pytest` count unchanged; `npx vitest run` before/after counts, with any assertion updated
      to new copy named in the log (Review Note 8).
