# tasks/02 — the page renders the work object: artifacts, empty states, provenance, owed evidence, one strip

**Spec:** [phase-b/58 — the dossier page shows the work object](../spec-plan.md) · **Session:** A
(same grouped session, starts only when tasks/01's criteria are all verified) · **Stream:**
`frontend-ux`
**Decides nothing** — ADR 0187 §1–§4 and the spec's Verified Decisions VD5–VD9 closed every
question below; this file renders them.

## ⚠️ Before you start

1. Read [ADR 0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
   §1–§4 in full, then the spec's §*Review Notes* — all nine name regressions a naive reading of
   this task ships. Note especially Review Notes 1 (legacy requests), 5 (the §03 line's render
   condition), 6 (owed-list double-count) and 9 (poll stability).
2. tasks/01's Evaluation Criteria are verified in full — the grouped-session rule. If the
   `section_artifacts` shape you receive differs from the spec's API Contract, stop and reconcile
   the spec first; never code against a guessed shape.
3. **Rendering is presentation only** (ADR 0113 §2): nothing here re-derives, summarises or
   filters an artifact, and no control's availability changes — every `canAct`/`canResolve`
   branch, sequence guard and server 403/409 is rendered exactly as received (ADR 0151/0185
   unchanged). A delta or artifact load failure never disables a verb (ADR 0110 §3).
4. No new component file unless one earns its keep (A5); `PacketContents`, `Markdown`, `Reveal`,
   `SectionDelta`'s load-on-open pattern and the card-parts helpers already cover the anatomy.
5. This task is verified in a **real browser** (the phase-b/54 standing rule: exercise each
   persona's path in and out of a request), not only by build output — plan the walkthrough in
   step 6 before starting.

## Steps

1. **§12/§11 render the baseline section.** In `SectionCard`, for `section_artifacts[key].source
   === "baseline_section"` with `text`: render the text as markdown above any controls — the
   full current text, with a delta lead when `prose_diff` exists (render through the shared diff
   component, `UnifiedDiff`, behind a "What changed since it was last signed" disclosure that is
   open by default — ADR 0113 §5's re-sign lead; the full text stays visible below, never
   replaced). Missing `text` → the empty state of step 3, not a blank card.
2. **§10 renders the gate's build evidence.** When the live `test_coverage` gate's
   `patch_data.build_evidence` exists, render its `report` as markdown, labelled as the build's
   test run, with a link to run detail for `build_evidence.run_id` (VD9). In
   `waiting_for_build`/`waiting_for_pr` states (no gate row), render the step-3 empty state —
   never a client-side PR lookup (Review Note 4).
3. **The empty-state contract (ADR 0187 §3), for every card:**
   - §01, no value estimate: name the open-dossier pass and link the primary run; when
     `primary_run_id` is null keep the existing "Preparing the request…" state; a failed run is
     said and linked.
   - §03, no spec: "written when the Tech Lead marks the plan ready to build" + a link to the
     bound session (`session_id`) when one exists; the honest why-line when none does.
   - §10 waiting-for-build: the build chain produces it; link the bound session.
   - §10 waiting-for-PR: the honest why — no PR was given when the request opened; evidence
     arrives when a build run against a PR exists. No fake affordance (ADR 0187 §3).
   - §12/§11, baseline not derived: "an org admin re-runs understanding on Product" + the Product
     page link (VD9's route). Every state names its actor in words (persona label per ADR 0151's
     vocabulary) — never colour or icon alone (ADR 0145).
4. **Provenance links (VD9).** The page header (or §01 card) links `primary_run_id` →
   `/orgs/:orgId/runs/:runId`; the bound session → `/orgs/:orgId/sessions/:sessionId` (no link
   when `session_id` is null); each baseline-backed card links the Product section anchor. Add
   matching `id={`section-<key>`}`-style anchors to Product's section list
   (`pages/product/sections.tsx`) so the anchor resolves — read-only, no behaviour change there.
5. **The collapsed Evidence header leads with what is owed (VD6).** Derive one list from
   `required.entries` (`packet === null`) plus `dossier.yellow.reasons` conditions that add a
   *different* condition for an already-listed or existing document (Review Note 6), each item
   "«label» («persona») — «condition»" in `EVIDENCE_GAP` wording, readable without opening the
   card. "N documents" stays, as the count of what exists; "0 documents" still renders for a
   request with no packets and nothing owed when that is true (Review Note 7).
6. **Copy and strips (VD7–VD8).** Reword `Dossier.tsx:470` to state the consequence ("There is no
   separate spec sign-off — the scope decision ratified this section."), keeping its render
   condition byte-for-byte (Review Note 5). On a sequenced open request render only the
   `sequenceStages` strip; the `featureStages` strip stays for grandfathered and closed requests.
7. **Poll stability.** The 3-second poll re-renders everything; keep collapse/disclosure state,
   scroll position and the delta lead stable across polls — no reset, no flash (Review Note 9).
8. **Real-browser walkthrough** (record what you verified, and what you could not):
   - A sequenced open request, as the §12 step holder: the baseline text renders above the sign
     controls; the delta lead shows when the product section moved since its last signature; Send
     back still works.
   - The same request as the §10 holder before the build exists (the waiting empty state with its
     actor + session link), and after the `test_coverage` gate opens (report + run link).
   - A grandfathered (`sequenced: false`) request: cards render artifacts the same way, both
     strips behave per VD7, §03's gate renders unchanged.
   - A closed request: no owed-list regression, the feature strip renders, "What was learned"
     unchanged.
   - A member with no assignment: read-only everywhere — no verb appears that the server would
     403 (the phase-b/57 verification shape).

## Evaluation Criteria

All verified with real signals before the spec's Status flip (**no test suite is run** — owner's
instruction 2026-09-21, spec VD10; pytest/vitest are owed by the user, never claimed verified):

- `npx tsc -b` and `npm run build` in `agent_monitoring/frontend/` both exit 0.
- Source-level checks (grep, named in the log with their output): `Dossier.tsx` renders
  `section_artifacts` for keys `12` and `11`; the §10 branch reads `patch_data.build_evidence`
  only when the gate exists; `EVIDENCE_GAP` is the only condition-wording source for the owed
  list; the :470 render condition is unchanged while its text changed; a sequenced open request
  renders `sequenceStages` and not `featureStages` (exactly one `StageStrip` call site active per
  request shape).
- The browser walkthrough of step 8 is recorded in the implementation log entry with, per screen,
  what was seen — and any screen not walked is named as not verified, with why (per CLAUDE.md §5;
  the phase-b/54 standing rule for request-path sessions).
- `docs/status/phase-b-implementation-log.md` gains the session's dated entry (files touched,
  criteria verified and by what signal, the suite run named as owed by the user, where the next
  session starts), and the spec's Status line is flipped only after the criteria above are met.
