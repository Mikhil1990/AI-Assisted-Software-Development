# Task 02 — the vision-section authoring/viewing surface

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D5 · **Governing ADR:** [0076](../../../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md)
**Depends on:** `tasks/01` (the `produced_by` stamping this surface relies on to distinguish authored
from derived rows).

## ⚠️ Before you start

- Read the spec's **Start here** and **Review Notes**, plus ADR 0076 §1–§3.
- **There is no existing baseline-sections viewing page to extend.** `Dossier.tsx` renders dossier
  gates (five fixed sections, dossier-scoped), not arbitrary `baseline_sections` rows for a repo
  connection — read it first so you don't try to bolt this onto it; build a separate page/route.
- **`Approvals.tsx`'s `isSectionRatification` branch is already generic** — read it before assuming you
  need to touch it. This task's job is to get an authored section *into* the approvals queue via the
  existing `POST /api/baseline/sections/{id}/ratification` open path (find where that's currently
  triggered for a derived section and reuse the same call), not to render it differently once there.
- Read `GET /api/orgs/{org_id}/repos/{repo_id}/baseline` and
  `GET /api/orgs/{org_id}/repos/{repo_id}/baseline/{arc42_section}` (both already built,
  `agent_monitoring/api.py`) — this is the data source for the list view.
- Record `uv run pytest` before your first edit (frontend changes should not move this number, but
  record it as the baseline check).

## Steps

1. **List view.** New page (route of your choosing, consistent with the app's existing routing
   conventions — check `App.tsx`/router config for the pattern other repo-scoped pages use) showing,
   for the current repo connection, all twelve arc42 section slots: present ones show
   `arc42_section`, `status`, `version`, `produced_by` (and visibly whether it starts `authored:` vs
   an agent label — Review Note 1 in the spec), absent ones show as authorable-but-empty with the
   section's accountable-persona label from `spec-ontology.md` § Section ownership (hard-code this
   small lookup table client-side; it is stable reference data, not something to fetch).
2. **Author/edit form.** Selecting a slot opens a text editor for that section's prose, saving via
   `POST /api/baseline/sections` with `{ repo_connection_id, arc42_section, text }` and nothing
   else — no `produced_by`, `input_digest`, or `correspondence` fields sent from this surface (the
   backend ignores/strips them for a cookie-authenticated call per `tasks/01`, but the client should
   not send them either, so the surface is honest about what it does). On response, refresh the row
   from the returned object; if the returned `version` equals the pre-save `version`, show a
   "no change" state rather than a generic success toast (Requirement 6 — a byte-identical resubmit is
   a real no-op).
3. **Ratify affordance.** For an `observed` row the current user's persona owns (per the
   accountable-persona table), surface a "submit for ratification" action that opens a
   `section_ratification` gate the same way the existing derived-section flow does — find and reuse
   that call site rather than writing a new one. Once opened, the gate is worked entirely through the
   existing `Approvals.tsx` inbox; this surface does not duplicate approve/reject controls.
4. **Navigation.** Wire the new page in from wherever a repo connection's other repo-scoped surfaces
   are reachable (follow the existing pattern — do not invent a new top-level nav location without
   checking `product/map/05-surface-map.md` for where repo-scoped pages already live).

## Evaluation Criteria

- Manually verified in the running dev app (per this project's `run` skill): create an org, connect an
  empty scaffold repo, open the new page, author section `"01"`, confirm it appears `status=observed`,
  `produced_by` starting `authored:`. Screenshot or terminal note of this walkthrough recorded in the
  implementation log — this is a UI feature, and the top-level CLAUDE.md requires exercising it in a
  browser, not just type-checking it.
- Re-saving the identical text shows the "no change" state, not a version bump.
- Submitting for ratification produces a row in `Approvals.tsx`'s inbox rendered by the existing
  `isSectionRatification` branch with **no code change to that component** (grep the diff for
  `Approvals.tsx` — if it appears, explain why in the implementation log, since Existing System Fit
  said it should not need to).
- Authoring section `"02"` (no derived counterpart exists anywhere in the system) works identically to
  authoring `"01"`.
- `npm run build` (or this repo's equivalent frontend build/typecheck command) passes.
- `uv run pytest` unaffected (frontend-only change) — recorded before/after in the implementation log
  for completeness, not because a difference is expected.

## Out of scope

Any backend change (done in `tasks/01`). Rendering authored sections inside `Dossier.tsx`. Any
comparison/diff UI between an authored section and a later-derived one — Review Note 5 in the spec
forbids building anything that reads as scoring reality against the authored vision.
