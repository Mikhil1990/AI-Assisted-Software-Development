# Spec Plan: Vision section for a greenfield product

**Unit:** D5 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d5--vision-section-for-a-greenfield-product--agent-context)

**Status:** `built` · 2026-09-01 · unit D5 · stream `agent-context` · [ADR 0076](../../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md). Decisions closed 2026-09-01; two task files, both **built and verified 2026-09-01** — see the phase-d implementation log. *(Line reordered 2026-09-07: the rollup's Status grammar reads the unit tag only in the `state · date · unit · prose` order — the previous "decisions closed … · unit D5" order left the tag inside the prose group and D5's row silently dropped out of `unit-catalog.md`'s generated table.)*

---

## Start here

- Enables a greenfield organization to author a vision section directly in the platform.
- The vision section is stored as a normal `baseline_sections` row with `produced_by="authored:<email>"`.
- It is ratified through the existing `section_ratification` gate like any derived section.
- When real code is later derived, the version bumps and the authored section can become stale automatically.
- This provides the missing entry point for orgs that have no existing product to derive a baseline from.

---

## Review Notes

Regressions that pass a naive reading of the Success Criteria — read these before reviewing.

1. **A migration in this diff is a defect.** ADR 0076's whole point is that D1's schema already
   suffices. If a task adds a column or a table, it has drifted from the decision.
2. **Trusting a client-supplied `produced_by` for a cookie-authenticated write defeats VD2.** The
   stamping must happen server-side, unconditionally, for every cookie-auth call to this endpoint — not
   only when the field is absent from the body.
3. **Do not build a second ratification UI or a second approvals-resolve path.** If `Approvals.tsx`
   needs a code change to show an authored section correctly, that is worth flagging as a surprise
   (Existing System Fit said it is already generic) — investigate why before assuming a new component
   is needed.
4. **Do not touch `cmd_open_dossier`, `BaselineDeriver`, or `recompute_section_staleness`.** VD6/VD7
   are explicit that the transition and the dossier path are unmodified. A diff touching any of them
   has built the rejected "gate re-derivation" alternative, not this spec.
5. **The vision section must not become a scored target.** Nothing built here may compare a later
   derived section's text against the authored text and report a "match"/"drift" score — that is
   exactly the authored-ideal-as-reference ADR 0034 forbids. The only comparison that exists is the
   plain content-hash-differs check D1/D3 already do for the version bump.
6. **A missing `repo_connection_id` should fail exactly like it already does today** (404, per the
   existing check in `api_ingest_baseline_section`) — no new error path for "no repo connected yet."

## Success Criteria

- A cookie-authenticated `POST /api/baseline/sections` call with a forged `produced_by` value in the
  body is stored with `produced_by == "authored:<the calling user's email>"`, not the forged value.
- The same call with `input_digest`/`correspondence` present in the body ignores both — no
  `section_correspondence_edges` rows are written, and a second identical call is **not** short-circuited
  by a stale digest (there is none to check).
- A PAT-authenticated call to the same endpoint is byte-for-byte unaffected — its own `produced_by`
  value is stored as sent, matching current (pre-this-spec) behavior exactly.
- An authored section for any arc42 number 01–12 can be created, including ones with no built drafting
  agent (e.g. 02, 04) — `upsert_baseline_section` applies no coverage check.
- An authored, unratified section, then re-derived by `cmd_open_dossier` against a repo that now has
  real content differing from the authored text: `version` increments, `produced_by` no longer starts
  `authored:`, and — if it had been ratified — the existing `stale` flag on its approval row is set by
  the unmodified `recompute_section_staleness`, verified by re-running D3's existing test path against
  this scenario's inputs, not a new mechanism.
- The frontend surface lists all `baseline_sections` rows for a repo connection (present sections shown
  with status/version/produced_by, absent sections shown as authorable-but-empty), lets an authorized
  user save text for any section, and a save that reproduces byte-identical text visibly does not bump
  the shown version.
- `Approvals.tsx` renders and resolves a `section_ratification` gate opened against an authored section
  with no code change to that component.
- `uv run pytest` passes at or above the recorded baseline.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
