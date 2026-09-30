# Task 05 — keep as a plan or remove; help, map and the audit docstring

**Spec:** [phase-b/85](../spec-plan.md) · ADR 0236 §4 · VD10, VD12, VD13, VD14 · session C · no migration

## ⚠️ Before you start

- Session B is done and its log entries are written.
- Code applies the signer's choices through `agent_core/baseline_ops.py::apply_ops` and
  `SECTION_SHAPES`, then the new version is signed (owner #35). All choices go in **one** POST, which
  makes **one** new version (Review Note 6).
- `upsert_baseline_section` already withdraws the open card when the version moves (ADR 0168).
  `recompute_section_staleness` is called unchanged, as drafting calls it. The new card is opened only
  if `find_open_section_ratification` finds none (Review Note 7).
- `agent_core/baseline_ops.py`, `staleness.py` and the drafting path are not edited.
- The ADR notes of VD13 were written in the Mode A session. This task changes only the `cli/audit.py`
  docstring.
- No new tests (K7); no commit or push (K8).

## Steps

1. **Route (VD12).** `POST /api/products/{product_id}/baseline/{arc42_section}/claim-actions` in
   `agent_monitoring/api/_app.py`, beside `api_open_section_ratification` (`:2779`). It uses the same
   `require_cookie_decider` / `require_org_csrf_header` dependencies, and implements VD12's refusals and
   its six ordered effects in one transaction.
2. **Apply changes (VD10).** In `Approvals.tsx`, each flagged claim on a pending, version-current card
   gets *Leave* / *Keep as a plan* / *Remove*. One **Apply changes** button is enabled once any choice
   is not *Leave*. It posts all choices, then reloads the card, which now shows the new version's
   pending gate. `api.ts` gains `applyClaimActions(productId, section, version, actions)`.
3. **Help (VD14).** Add the FAQ to `docs/help/roles-and-reviews.md` after `:256`, then run
   `uv run python scripts/render_help_docs.py --write`.
4. **Docstring (VD13).** Extend the `cmd_audit` docstring (`agent_core/cli/audit.py:196-199`) with
   VD13's sentence.
5. **`map/`.**
   - `map/01` — the feature row for U42 (module, route, table, card).
   - `map/03` — the setup and Re-run flows gain the `brain_claims` step after `repo_docs`.
   - `map/04` — `section_claim_checks`.
   - `map/05` — the `claim_checks` field and the `claim-actions` route.

## Evaluation Criteria

1. **One POST, one version.** On `tasks/03`'s scratch DB, send one POST with two actions on §12 (keep
   one flagged claim, remove another). The results:
   - §12 `version` rises by exactly 1;
   - the previous pending gate is `withdrawn` with `decision = 'stale'`;
   - exactly 1 `pending` gate exists at the new version, with the same persona and `assigned_to`;
   - a `section_claim_checks` row exists for the new version, with the kept claim's `action = kept_as_plan`
     and the removed claim absent;
   - the stub call counter reads 0.

   Paste the rows.
2. The new §12 text has the kept term's definition starting `Planned: ` and no row for the removed
   term. Every other row is byte-identical to before (diff pasted).
3. A POST that would drop a term the table lacks returns `422` with the reason, and `version` is
   unchanged. A POST with a stale `version` returns `409`. A member who is not the gate's approver gets
   `403`. Another org's product gets `404`.
4. Playwright on the built SPA: choosing *Remove* on the flagged claim and clicking **Apply changes**
   shows the card at the new version, with that claim gone from the panel. Screenshot saved under the
   request's `evidence/`.
5. `npx tsc --noEmit` and `npm run build` exit 0.
   `uv run python scripts/render_help_docs.py --check` exits 0.
6. `grep -c "brain_claims\|section_claim_checks\|claim-actions\|claim_checks" docs/constitution/product/map/01-*.md docs/constitution/product/map/03-*.md docs/constitution/product/map/04-*.md docs/constitution/product/map/05-*.md`
   is ≥ 1 for each file.
7. `sed -n 196,202p agent_core/cli/audit.py` shows VD13's sentence.
   `git diff --stat agent_monitoring/staleness.py agent_core/baseline_ops.py agent_core/agents/product_import.py` prints nothing.

## Close the loop

- One dated entry in `docs/status/phase-b-implementation-log.md`.
- Flip the spec-plan's Status line to `built` (the rollup regenerates the tables).
- Add the demo row to request 05's *Checks and corrections* table when the owner is shown the scenario
  on app.vyomgrid.com after a deploy they ask for.
