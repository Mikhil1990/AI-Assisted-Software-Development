# Task 03 — Packet contents beside Sign, section text at ratification, the spec on the dossier gate

**Spec:** [The signer sees what they sign](../spec-plan.md) · unit **S7** · session **3 of 3** (alone) — **the last task; it owns the Status flip**
**Migration:** none. No new route, no backend change (VD1). Every artifact below is already stored and
already readable through an existing route.

## ⚠️ Before you start

- **`tasks/01` and `tasks/02` are built** and their criteria verified. If not, stop.
- **Three places ask a person to sign something they cannot see**, verified 2026-09-11:
  1. **`Dossier.tsx::PacketInspector`** (lines 885–1062) lists each packet as type · version ·
     producer · status and, for a `draft`, a **Sign** button — never the payload. The payload is
     already on the client (`fetchPackets` returns `payload_json`). `feature_spec` carries
     `summary`, `acceptance_criteria` (**always `[]` today**), `spec_markdown` and `_recycle_*`
     (`agent_core/cli/plan_build.py::_run_feature_planning`, `feature_spec_payload`); `test_plan`
     carries `cases` (from `_derive_test_cases_from_patch` — **read its item shape**) and
     `coverage_notes`. The declared fields per type are `agent_monitoring/packet_types.py::PACKET_TYPES`
     (lines 71–159).
  2. **The `section_ratification` card** shows the attached reliability narrative and, via
     `GET /api/approvals/{id}/delta`, a delta — **only** when there is a signed snapshot to diff
     against. A first ratification shows no text at all. Its `patch_data` is
     `{baseline_section_id, arc42_section, target_version, supersedes?, audit_report_*?}`
     (`db_sqlite.create_section_ratification_approval`, line 478).
  3. **The dossier `feature_spec` gate** (section 03, `Dossier.tsx::SectionRow`, lines 228–409)
     shows status and assignee — no spec.
- **How the section text is reached without a backend change** (VD8): the org has exactly one product
  profile (ADR 0077). `ensureOrgProductProfile(orgId)` is `POST /api/orgs/{org_id}/product-profile` —
  idempotent get-or-create, member-callable, and already called on every Settings render — then
  the **existing** `GET /api/products/{product_id}/baseline/{arc42_section}` (`_app.py` ~2501)
  returns the section's `text`. A `section_ratification` cannot exist without that profile, so the
  get-or-create never creates in practice. **Do not add a route or a `patch_data` key to make this
  easier** (Review Note 7).
- **Re-ratification is a delta review** ([product-vision §6.1](../../../../../vision/product-vision.md);
  ADR 0113 §5). A superseding gate keeps the delta as its lead; only a first ratification leads with
  the full text.
- **Rendering never changes what is signed** (ADR 0113 §2). `signPacket` still posts only the packet
  id; the section still ratifies at `target_version` through `_approve_section_ratification`. This
  task changes no request body.
- **Read before writing:** ADR 0113 in full; the spec's **VD1, VD7–VD10** and **Review Notes 1–3,
  6–8**; `src/pages/Dossier.test.tsx` (it must stay green).

## Steps

1. **Record the baselines** and compare them with `tasks/02`'s log entry.
2. **`src/components/PacketContents.tsx`** — renders one packet's payload for a reader. A small
   per-type field map (labels plus field order, **mirroring** `PACKET_TYPES`' `required_fields` and
   `optional_fields`; say so in a comment, the way `copy.ts` mirrors wire keys). String → `<Markdown>`;
   list of strings → a list; list of objects → one line per item; `spec_markdown` → `<Markdown>` under
   "The spec"; an empty list → "none given" (so `acceptance_criteria: []` reads honestly). Keys
   starting `_`, and `shape_review` (already shown by `PacketInspector`), are left out of the contents
   view. The full raw payload, all keys, sits behind a `Disclosure` with `open={false}`. An unknown
   type renders the raw disclosure only.
3. **`PacketInspector`** renders `PacketContents` for every non-`absent` packet; for a `draft`, the
   contents come **before** the Sign button (ADR 0113 §1). `sign()` is unchanged.
4. **The dossier `feature_spec` gate.** Lift the dossier's `fetchPackets("dossier", id)` to page
   level, so `PacketInspector` and `SectionRow` share **one** request. The section-03 row renders the
   latest non-superseded `feature_spec` packet's `PacketContents`, or "No spec has been produced for
   this feature yet."
5. **Section text on the ratification card.** Add `fetchProductBaselineSection(productId, arc42Section)`
   to `api.ts` for the existing GET route. In `Approvals()`, resolve the product id **once per load**
   via `ensureOrgProductProfile(identity.org_id)`, and only when at least one `section_ratification`
   card is present; pass it down. Then:
   - **No `patch_data.supersedes`** (a first ratification): the section text through `<Markdown>`,
     as the lead, headed with the version being signed.
   - **`patch_data.supersedes` present**: the existing delta stays the lead; the full text sits behind
     a `Disclosure` with `open={false}`.
   - **The section's `version` ≠ `target_version`**: say so plainly — this gate was opened against an
     older version, and approving will be refused (`_approve_section_ratification`).
   - **The fetch fails**: say plainly that the text could not be loaded. The card still renders and
     the verbs stay usable (ADR 0113 §1, the fail-open-on-display rule of ADR 0110 §3).
6. **Close the loop** — this is the spec's last task:
   - `hitl-decision-model.md` rows **4** and **5**: the screen half moves to ✅ with a dated note.
   - `approval-model.md` rule 6: drop its "not built" clause.
   - `map/05` § Web UI: the Dossier slab (packet contents, the section-03 spec) and the
     `section_ratification` card slab.
   - Every section the `docs_sync` hook names.
   - Flip this spec's `**Status:**` line to `built` (date, unit S7, the pytest count), then
     `uv run python scripts/spec_status_rollup.py --write` and `--check`. **Never hand-edit a
     generated block.**
   - **One** entry in `docs/status/phase-b-implementation-log.md` (stream `frontend-ux`).

## Evaluation Criteria

1. **No Sign without its artifact.** In a throwaway jsdom harness (deleted after use, K7), render
   `PacketInspector` with a `draft` `feature_spec` whose `spec_markdown` holds a heading and a table,
   and whose `acceptance_criteria` is `[]`. Paste the DOM: the spec renders **before** the Sign
   button, the table is a `<table>`, and acceptance criteria read "none given".
2. **`test_plan` cases render.** Same harness: a `test_plan` with three cases ⇒ **three** case lines,
   plus the coverage notes.
3. **Internal keys stay internal.** `_recycle_action` and `shape_review` do not appear in the contents
   view, and do appear inside the raw `<details>`, which has **no** `open` attribute. Paste both.
4. **No request body changed.** `git diff -- src/api.ts` shows `signPacket` untouched and only
   `fetchProductBaselineSection` added (plus `fetchRecommendations` from `tasks/02`).
5. **Section text, both ways.** On the Inbox story or harness: a first `section_ratification` leads
   with the rendered text (its table included); a superseding one leads with the delta and its text
   `<details>` has no `open` attribute; a version mismatch shows the "opened against an older
   version" line; a failed fetch shows the notice **and** the verb buttons. Paste all four.
6. **One product lookup, and only when needed.** Paste the single `ensureOrgProductProfile` call site
   in `Approvals.tsx`, guarded on a `section_ratification` being present, outside the per-card
   component.
7. **One packets request per Dossier load.** `grep -n "fetchPackets(" src/pages/Dossier.tsx` ⇒ one
   call site at page level; the section-03 row renders the spec from it.
8. **No backend change across the whole spec.**
   `git diff --stat -- '*.py' agent_monitoring/api agent_core` against the commit before `tasks/01`
   ⇒ empty.
9. **Frontend signals.** `npx tsc --noEmit` clean; `npx vitest run` equals the baseline, and
   `Dossier.test.tsx` passes unedited; `npm run build` exits `0`; `npm run test:visual` passes after
   an inspected re-baseline.
10. **`uv run pytest`** equals the baseline.
11. **The docs now read true, and the rollup agrees.** Paste the reconciled hitl rows 4 and 5 and
    approval-model rule 6; `uv run python scripts/spec_status_rollup.py --check` exits `0` with this
    spec showing `built`.
