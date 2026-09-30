# Task 04 — the marks on the sign-off card

**Spec:** [phase-b/85](../spec-plan.md) · ADR 0234 §2, ADR 0236 §2 · VD10, VD11 · session B · no migration

## ⚠️ Before you start

- `tasks/03` is done and its log entry is written.
- The card reads the marks through the section lookup it already calls: one added field on
  `GET /api/products/{product_id}/baseline/{arc42_section}` (owner #32, #36 K3). No new read route. The
  gate's `patch_data` is not used.
- Flags never disable Approve or Reject (ADR 0039).
- Only `Approvals.tsx`'s `isSectionRatification` branch changes. `Dossier.tsx`, the request page,
  `SectionDelta` and the §11 attached-digest `Reveal` are not edited.
- This task shows the marks and the three-way choice. The **Apply changes** button and its route are
  `tasks/05`; until then the choice controls are not rendered.
- No new tests (K7); no commit or push (K8).

## Steps

1. **Read field (VD11).** In `api_get_product_baseline_section` (`agent_monitoring/api/_app.py:2887-2902`),
   add `claim_checks`: `get_latest_section_claim_check(conn, org_id, row["id"], row["version"])` with
   `claims_json`/`limits_json` parsed, or `None`. The list route is unchanged.
2. **Types.** `BaselineSectionDetail` in `agent_monitoring/frontend/src/api.ts` (`:735`) gains an optional
   `claim_checks` of VD5's shape.
3. **Panel (VD10).** In `Approvals.tsx`, inside the `isSectionRatification && !sectionLoadFailed &&
   sectionDetail` block, render a "Checked against the code" panel **before** the section text box
   (`:914`):
   - flagged claims first (quote, "from your docs, not found in code", cited lines with source chips,
     reusing the chip rendering from `pages/product/RepoDocs.tsx`);
   - then a collapsed "N found · M not checked" line opening to the list, and the limits line;
   - "Claims not checked yet" when `claim_checks` is `null`, and "Couldn't check: <reason>" when
     `status = error`.

## Evaluation Criteria

1. Local `agent-cli serve` on `tasks/03`'s scratch DB. The section route, called with the org's session
   cookie for §12, includes `claim_checks` with VD1's two claims (response pasted). The same route under
   another org returns `404`.
2. `cd agent_monitoring/frontend && npx tsc --noEmit` exits 0; `npm run build` exits 0.
3. Playwright walk on the built SPA (screenshots saved under the request's `evidence/`):
   - §12's pending card shows the panel **above** the section text, with the where-claim flagged and
     its cited lines linked;
   - Approve is enabled while the flag is open;
   - a §01 card with no row reads "Claims not checked yet".
4. The Product → §12 section view renders as before (screenshot). The added field is not shown there.
5. `git diff --stat agent_monitoring/frontend/src/pages/Dossier.tsx` prints nothing.
6. The request page for a dossier whose §12 artifact is shown has the same DOM before and after (saved
   `outerHTML` of the §12 artifact, `diff` empty).

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Session B ends here; `tasks/05` is
session C.
