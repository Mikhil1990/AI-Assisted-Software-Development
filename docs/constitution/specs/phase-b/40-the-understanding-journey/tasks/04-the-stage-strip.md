# U2 · tasks/04 — The stage strip and its one next action

**Session B — first of `tasks/04`, `05`.** Session A must be closed in the implementation log with its
criteria verified; if not, stop and say so.

## ⚠️ Before you start

- Read ADR 0134 §1–§2 and the spec's VD1, VD4, VD12 and Review Notes 1–4, 9.
- **VD1 is closed.** Four stages, derived in the SPA from existing reads. No new API field, no new route,
  no migration (Review Note 9). A stage is never done from an `auto` answer, an `observed` section, or an
  opened sign-off.
- Read `pages/Product.tsx`, `pages/Settings/{ReposSection,OnboardingPanel,ProductProfilePanel}.tsx`
  (the phase-b/38 install-state rule and the Set up / Re-scan / local-command controls — reuse, never
  re-implement, Review Note 3), and `api.ts` `fetchOnboarding`, `fetchProfileCompleteness`,
  `fetchProductBaseline`, `fetchApprovals`.
- Screenshots: agree with the user at the start whether they come from a local run or app.vyomgrid.com
  after a deploy (deploy needs their yes, K8).
- Record `npx vitest run` (in `agent_monitoring/frontend`) before the first edit.

## Steps

1. **Derivation.** One pure function `deriveUnderstandingStage(inputs) → {stages: [{key, state:
   "done"|"current"|"todo"|"failed", detail}], nextAction}` in `pages/Product.tsx` (or a sibling module if
   the page passes ~300 lines), implementing VD1's table and VD4's table exactly.
2. **Reads.** Product loads repos, each repo's onboarding, completeness, the product baseline, and
   `profile_ratification` + `section_ratification` approvals for the org (existing `fetchApprovals`
   filters). Poll onboarding while any repo is `queued` or `running`.
3. **Strip.** Top of Product: four labelled steps, each with ✓ / current / failed marker and a one-line
   detail (e.g. "2 of 3 repos scanned", "Setup failed: <error>"). Stale badge per VD1. Text and icons, not
   colour alone.
4. **Next action.** One primary button per VD4, reusing the existing handlers; non-admins see the
   "An admin needs to …" line instead of a disabled button. *Review profile answers* scrolls to the
   profile section (its form is `tasks/05`); *Sign the profile* links to the Inbox filtered to
   `profile_ratification`; *Ask for sign-off* is wired in `tasks/06` — until then it is not rendered.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Each VD4 state renders its one action (or its "admin needs to" line) | screenshots, admin and member, for: install unfinished, never set up, queued, failed, Drafted-answers-missing, Confirmed |
| 2 | Queued job visible | after *Set up*, strip shows "Waiting to start" within one poll (screenshot + network log showing `status: "queued"`) |
| 3 | An `auto`-only profile does not make Confirmed | stubbed data: all required answered `auto` → Drafted current, action *Review profile answers* |
| 4 | An opened, unapproved sign-off does not make Confirmed | stubbed pending `section_ratification` → Drafted, "Waiting for sign-off by …" |
| 5 | Stale signature keeps Confirmed with the badge | stubbed `has_stale_ratification: true` → Confirmed ✓ + "needs re-signing" |
| 6 | No new API surface | `git diff agent_monitoring/api/ agent_monitoring/migrations/` → empty for this task |
| 7 | phase-b/38 controls intact | before/after screenshots of an unfinished-install and a local connection in Settings; `LocalTokenMint` still renders |
| 8 | Build | `npm run build` exit 0; `npx vitest run` count equals baseline (updated assertions named) |
