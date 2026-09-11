# Task 04 — One layout for everyone, and one-click recycle reasons

**Spec:** [The plain-language layer and agent-proposed options](../spec-plan.md) · unit **A7** · session **B** (with `03`)
**Migration:** none. SPA and docs only — **no Python file in `agent_core/` or `agent_monitoring/api/`
is edited by this task.**

## ⚠️ Before you start

- Read [ADR 0114](../../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  §3, §4 **in full**; [ADR 0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  §1–§4; [ADR 0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §2 and its Consequences (a recycle costs a model call); and the spec's **VD6, VD7, VD9, VD10** and
  **Review Notes 7, 8, 9**.
- **Verify `03`'s Evaluation Criteria are met first** — this task renders the payloads `01`–`03`
  produce, and building against a guessed shape is what the session grouping exists to prevent.
- **Read first:** `agent_monitoring/frontend/src/components/PacketContents.tsx` (the `FIELD_MAP`, its
  comment about how a field's *value* decides its rendering, and the raw-payload `Disclosure`);
  `components/DecisionActions.tsx` (the reason `Field`, `hideRecycle`, `answers`, `approveBlocked`,
  and the recycle confirmation dialog); `pages/Approvals.tsx` (the `feature_spec_build` branch at
  ~line 415 and the `planning_question` branch at ~line 590); `pages/Dossier.tsx` (the section-03 gate
  that already renders `PacketContents` and a full `DecisionActions`); `src/copy.ts`.
- **There is no frontend test runner.** "Verified" here means: a source-level assertion you paste,
  `npx tsc -b && npm run build` exiting 0, and a real round-trip against the running app with seeded
  data. Say which is which.
- **Use the existing primitives** (`ui.tsx`: `Disclosure`, `Card`, `Chip`, `Field`, `Button`) and the
  size scale in `index.css`. **No inline `style={{}}`, and no new dependency.**

## Steps

1. **The summary leads, everywhere those artifacts are shown** (VD6). In `PacketContents`' `FIELD_MAP`,
   `plain_summary` is the **first** entry for `feature_spec` and `deployment_view`, with
   `alternatives_considered` placed after the detail it explains. The existing fields keep their
   order, their labels and their renderers. **The detail stays on screen, uncollapsed** — the summary
   never replaces it, and the raw payload stays behind the existing disclosure.
2. **The Inbox `feature_spec_build` card leads with the same summary**, read from `patch_data` (where
   task `01` put it), above the existing "The plan" disclosure. Nothing else about that card moves.
3. **An absent summary is said plainly** (VD7). On both types, when the key is missing, render one
   short line saying no plain-language summary was produced and that the detail below is the
   artifact — text in `copy.ts`, not inline. **The verbs stay usable** and nothing is hidden.
4. **Alternatives become one-click recycle reasons** (VD10, Review Note 9). `DecisionActions` gains an
   optional list of suggested reasons; each renders as a control that **sets the reason box text and
   nothing else**. It does not submit, does not open the recycle confirmation, and does not choose a
   verb — the reviewer still picks `recycle` and still confirms. Pass the alternatives on **both**
   surfaces that show a `feature_spec`: the Inbox `feature_spec_build` card and the Dossier
   section-03 gate.
5. **Answer options become fill controls** (VD9, Review Note 8). On the `planning_question` card each
   question with `options` renders them beneath its answer box; clicking one **fills that question's
   answer box** with the option text, and the reviewer may then edit it. The recommended option is
   visibly marked. **Nothing is preselected**: `answerDraft` still starts empty and `approveBlocked`
   is unchanged, so approve stays disabled until every answer has text.
6. **No per-viewer anything** (VD6). No toggle, no layout preference, no `localStorage`, no
   role-keyed or persona-keyed branch anywhere in this diff.
7. **Reconcile the docs the `docs_sync` hook names, at minimum:**
   - [`docs/product/approval-model.md`](../../../../../product/approval-model.md) — the
     `planning_question` row gains the optional answer options (the resolve contract and both 422s are
     unchanged, and say so).
   - [`map/04-data-contracts.md`](../../../../../constitution/product/map/04-data-contracts.md) — the
     packet `payload_json` section (the two new optional fields and which types carry them, beside the
     existing note on the private `_recycle_*` keys) and the `type='planning_question'` payload
     section.
   - [`map/01-feature-map.md`](../../../../../constitution/product/map/01-feature-map.md) and
     [`map/05-surface-map.md`](../../../../../constitution/product/map/05-surface-map.md) — the card
     controls this task adds.
8. **Close the spec.** Flip the spec-plan's `**Status:**` line to `built` with the date, unit, test
   count and a one-paragraph summary per task, then run `uv run python scripts/spec_status_rollup.py`
   and confirm `--check` exits 0. **Never hand-edit a generated block**, and do not edit
   `unit-catalog.md`'s prose by hand in this task beyond what the rollup writes. Append the dated
   entry to `docs/status/phase-3-implementation-log.md` (create it if absent), naming stream
   `agent-context`.

## Evaluation Criteria

1. **The summary leads on the packet renderer.** With a seeded `feature_spec` packet carrying
   `plain_summary`, paste the rendered field order (source assertion from `FIELD_MAP` **plus** a
   screenshot or the DOM order from the running app): `plain_summary` first, the existing fields after
   it, raw payload last and closed.
2. **The detail is not collapsed or replaced** (VD6, Review Note 7). From the same view, show
   `spec_markdown` rendered on screen without a click.
3. **The absent case is stated, not blank** (VD7). Seed a `deployment_view` packet with **no**
   `plain_summary` (task `02` criterion 2's real packet). Paste the rendered card showing the "none
   produced" line, and show the sign/verb controls still enabled.
4. **The Inbox `feature_spec_build` card leads with the summary.** Paste the rendered card for an
   approval whose `patch_data` carries `plain_summary`.
5. **An alternative fills the reason box and submits nothing** (Review Note 9). In the running app,
   click an alternative on the `feature_spec_build` card. Paste: the reason input's value afterwards,
   the network tab showing **no** request issued, and the packet's `status` still `draft`/`signed` as
   before (nothing superseded). Then paste the source of the click handler.
6. **Both `feature_spec` surfaces offer them.** Show the same controls on the Dossier section-03 gate.
7. **An option fills one answer box, and nothing is preselected** (VD9, Review Note 8). On a
   `planning_question` card with options: paste the initial state (**every** answer box empty, approve
   **disabled**, the recommended option visibly marked), then the state after clicking one option
   (that box filled, the others still empty, approve still disabled).
8. **The 422 guard still bites.** With one answer still empty, confirm approve cannot be submitted
   from the UI; then issue the same `approve` directly against the API with no answers and paste the
   **422**.
9. **No per-viewer state anywhere** (VD6). Paste
   `git diff -- agent_monitoring/frontend/src | grep -ci 'localStorage\|sessionStorage\|persona ===\|role ===' ` ⇒ **0**.
10. **No backend change in this task.** Paste `git diff --stat -- agent_core/ agent_monitoring/ ':!agent_monitoring/frontend'`
    ⇒ empty.
11. **The SPA builds.** `npx tsc -b && npm run build` in `agent_monitoring/frontend` ⇒ exit **0**;
    paste the tail.
12. **Docs reconciled.** List every doc section the `docs_sync` hook named and what you changed in
    each; paste `uv run python scripts/spec_status_rollup.py --check` exit code ⇒ **0**.
13. **Test suite.** `uv run pytest` — real count against the baseline, and state plainly that no
    Python changed in this task. No new tests (K7).
