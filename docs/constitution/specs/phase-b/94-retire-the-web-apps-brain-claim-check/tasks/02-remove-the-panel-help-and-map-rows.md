# Task 02 — Remove the claim panel from the sign-off cards, the help question and the map rows

**Spec:** [phase-b/94](../spec-plan.md) · VD1, VD3, VD6 · session A (second half) · no migration

## ⚠️ Before you start

- `tasks/01` criteria must all be verified in this session first.
- Read the spec's VD3, VD6 and Review Notes 1, 2.
- Old cards may still hold `claim_checks` in stored data (VD3). The SPA must ignore them, not crash on them.
- No new test (K7). No commit, no deploy (K8).

## Steps

1. Delete `agent_monitoring/frontend/src/components/ClaimChecksPanel.tsx`. Remove its uses in
   `pages/Approvals.tsx` (`:270-299`, `:997-1009`), `applyClaimActions` and the claim types in `api.ts`
   (`:512-522`, `:783-830`), and `CLAIM_CHECKS` in `copy.ts` (`:461`).
2. `docs/help/roles-and-reviews.md:263-269`: remove the "Why are some lines flagged…" question (VD6). Run
   `uv run python scripts/render_help_docs.py`.
3. map rows: remove F24's claim rows (map/01 `:405-414`, `:426`), the runtime flow (map/03 `:1646-1658`), the
   contract (map/04 `:1643-1659`) and the surfaces (map/05 `:109-110`). Each removal names ADR 0254 in the
   neighbouring row or the file's change note, as the map's own convention does.
4. Check the arc42 and workflow docs for live mentions:
   `grep -rln "claim check\|ClaimChecks\|claim-actions" docs --include=*.md | grep -v archive | grep -v decisions | grep -v implementation-log | grep -v specs/`.
   Fix each hit.
5. Flip the spec-plan `**Status:**` line to `partial` (not verified: the deploy and Postgres), or to `built` if
   every criterion here and in `tasks/01` is verified. Run `uv run python scripts/spec_status_rollup.py`.
6. Append the implementation-log entry for the whole session.

## Evaluation Criteria

1. `cd agent_monitoring/frontend && npm run build` exits 0.
2. `grep -rn "ClaimChecks\|claim_checks\|applyClaimActions\|CLAIM_CHECKS" agent_monitoring/frontend/src` prints nothing.
3. On a local stack, a pending close card whose stored `patch_data.close_proposal` still has `claim_checks`
   renders without error and shows its proposal (Playwright or a screenshot). A plain section sign-off card also
   renders.
4. `uv run python scripts/render_help_docs.py --check` and `uv run python scripts/spec_status_rollup.py --check`
   exit 0.
5. The step 4 grep prints nothing.
6. Whole-repo check: `grep -rn "brain_claims" --include=*.py --include=*.ts --include=*.tsx --include=*.json . | grep -v node_modules | grep -v "migrations/versions/00(69|70)"`
   prints nothing. Use `grep -E` for the last pattern.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md` for the session (stream `agent-context`).
- map/01, 03, 04, 05 updated; help re-rendered.
- Spec Status flipped and the rollup run.
