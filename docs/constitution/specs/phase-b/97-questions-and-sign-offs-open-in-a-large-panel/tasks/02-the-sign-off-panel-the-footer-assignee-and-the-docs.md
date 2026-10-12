# Task 02 — Sign-offs open in the same panel with a rail; "Assigned to · Change" in the footer; docs reconciled

**Spec:** [phase-b/97](../spec-plan.md) · VD10, VD11, VD13, VD15, VD18 · ADR 0262 §7, §10, §11 · session B · no migration · SPA and docs

## ⚠️ Before you start

- `tasks/01` must be logged done with every criterion verified. Reuse its scratch DB and fixture.
- Read the spec's VD10, VD15, VD18 and Review Notes 6, 7, 12.
- Read before editing: `pages/Dossier.tsx:803`–`:1010` (`SectionCardBody`), `:1277`–`:1480`
  (`SignoffTabBody`), `:2841`–`:2905` (`QuestionAssigneeRow`); `pages/requestFlow.ts:117`–`:139`.
- `SectionCardBody` stays the one render path of a sign-off's content (ADR 0113 §1). Do not fork it.
- Nothing under `agent_core/`, no route, no migration. No new test (K7). No commit (K8). Do not deploy.

## Steps

1. **Sign-off layout.** For a `signoff` item the panel (960 px, VD1) shows two columns that scroll
   separately (VD10): the document (`SectionCardBody`, non-interactive content) and the rail.
2. **Rail rows** (VD15 — each only when its source exists): "You sign — Version N"; "Risks — N named" with
   the titles; "Open questions — N" (VD18, from the page's `requestFlowController` items with
   `kind === "question"` and the sign-off's `stageKey`); Sign and Send back (the existing ratify /
   send-back calls for §11/§12, the existing `DecisionActions` for gated sections; the reason box opens
   in the rail); "In this document" — the document's `h2`/`h3` headings, the one at the top of the
   document column marked current, a click scrolls the document column to it.
3. **Phone.** Below 768 px: the rail becomes one summary line at the top; Sign / Send back fill the footer.
4. **Footer assignee (ADR 0262 §11).** On every question and sign-off the footer line shows
   "Assigned to <name> · Change". "Change" (admin only, ADR 0050) opens the existing picker —
   `QuestionAssigneeRow`'s for a question, `SignoffTabBody`'s `<select>` for a sign-off — and, on a sign-off
   whose persona is in `COVERED_AUTO_PERSONAS`, the existing Auto checkbox. Non-admins see the name with
   no "Change". Remove the old in-body assignee rows so each control exists once.
5. **Read-only sign-off.** VD13 applies: no Sign / Send back, the waiting line in the footer.
6. **Docs.**
   - `docs/help/roles-and-reviews.md:47` and `:207`: "pop-up in the corner" → the panel that opens from the
     corner list. Then `uv run python scripts/render_help_docs.py`.
   - `docs/constitution/product/map/05-surface-map.md:308`; `map/01-feature-map.md:93`, `:161`, `:188`;
     `map/03-runtime-flows.md:124`: name the panel (ADR 0262) where they name the corner pop-up.
   - ADR 0219 and ADR 0221: append one dated note each — "2026-MM-DD: §… superseded in part by ADR 0262
     §11" — and edit nothing else in them.
7. **Owner demo** — only after a deploy the owner asks for: on app.vyomgrid.com, the owner opens today's
   questions and one sign-off on a real request's page in the panel.
8. Append the implementation-log entry; flip the spec's Status line per the log (`built` only after
   criterion 6; otherwise `partial` naming what is left).

## Evaluation Criteria

Local stack and seed as in `tasks/01`, plus one dossier with §11 `pending_review`, a §11 `section_artifacts`
version and a `feature_spec` packet with 2 `risks`, and one pending question in §11's stage.

1. `cd agent_monitoring/frontend && npx tsc --noEmit && npm run build` — both exit 0.
2. The §11 sign-off opens in a dialog ≤ 960 px wide with two scroll containers; scrolling the document
   leaves the rail's `scrollTop` at 0. The rail shows "Version N" (N = the seeded version), "2 named" with
   both risk titles, "Open questions" with 1, Sign, Send back, and one "In this document" link per document
   heading; clicking Send back shows the reason box inside the rail. With the packet and version removed
   from the seed, the rail shows only Sign, Send back and the headings, and the dialog still has two columns.
   **(A10)**
3. As an admin, the footer of a question and of a sign-off each reads "Assigned to <name> · Change";
   "Change" opens a `<select>` of members; on the §11 sign-off the Auto checkbox is present. As a
   non-admin member, the footer shows the name and 0 "Change" controls. The old in-body assignee rows
   count 0. **(A11)**
4. `grep -rn -i "corner pop-up\|pop-up in the corner" docs/help docs/constitution/product/map` → 0 hits;
   `grep -c "ADR 0262" docs/decisions/0219-*.md docs/decisions/0221-*.md` → ≥ 1 each; `git diff` on those two
   ADRs shows only appended lines. `uv run python scripts/render_help_docs.py --check` exits 0. **(A12)**
5. Screenshots `signoff-half` at 1440, 1024, 768 and 390 px, light and dark, compared by name with
   `mockup/shots/`; differences listed in the log.
6. The owner has opened today's questions and a sign-off in the panel on app.vyomgrid.com and said so;
   their words are a row in request 11's `statements.md` and a line in the request's *Checks and
   corrections*. **(A13)**
