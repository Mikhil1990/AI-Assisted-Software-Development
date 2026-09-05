# Task 04 — free customer editing, content-hash versions, and the Settings panel

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D9 · **Governing ADR:** [0096](../../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) §4/§5 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0096 §4 and §5 **in full**, and the spec's Review Note 4. **No approval row is created for
  an edit — ever.** Every other write surface in this codebase has a gate, so the gated shape is what
  your hands will reach for. VD9 forbids it, and adding one later needs a superseding ADR.
- Read [ADR 0047](../../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  §2 for the content-hash version bump **only**. §1's ratification machinery is exactly what this
  document does not get: no `status`, no `ratified_against_version`, no staleness state.
- Record `uv run pytest` before your first edit. `tasks/01` (the `repo_profile_version` column) must
  be done.
- Read, before writing: `agent_monitoring/api/_app.py::api_repo_product_rules_action` (renamed in
  `tasks/01`), `_require_org_membership`, `require_csrf_header`, and
  `vscode_extension/`'s or the SPA's `Settings/OnboardingPanel.tsx`.

## Steps

1. **`GET /api/orgs/{org_id}/repos/{repo_id}/repo-profile`** — returns `{body, version, updated_at}`.
   Org membership required. This is also what the runtime reads at materialization time.
2. **`PUT` on the same path** — replaces the body, recomputes the content hash into
   `repo_profile_version`, returns the new version. **Org membership only.** Not admin-gated: ADR 0045
   gates *configuration* mutation, and the point of §5 is that a wrong test command is a thirty-second
   fix by whoever hit it. State that reasoning in the route's docstring so it is not "tightened" later
   by reflex.
3. **No approval, no notification, no run.** The handler creates no `approvals` row and calls no
   `notify_*`. Assert this in the docstring with the ADR reference.
4. **Version semantics.** The hash is over the body text only. An edit that produces identical text is
   a no-op and does not bump. The version is what `tasks/06`'s nudge de-duplicates against, so it must
   be stable.
5. **SPA panel.** The renamed checklist row in the onboarding panel gains an editor: the profile body
   in a plain textarea, its version, and a Save. No diff view, no approval affordance, no "propose"
   language — it is the customer's document and the UI must not imply otherwise. Show the five section
   headings as guidance text, not as enforced structure.
6. **Concurrent edit.** The `PUT` takes the version the editor loaded and refuses with `409` when it no
   longer matches, returning the current body. **Refuse and hand back — never merge, never overwrite.**
7. Reconcile whatever the `docs_sync` hook names; `map/` rows for the two routes and the SPA surface.

## Evaluation Criteria

- `PUT` with a new body returns a changed version; a second `PUT` with the same body returns the same
  version. Show both responses.
- `SELECT count(*) FROM approvals` is unchanged across a `PUT` (query before and after; paste both).
- A `PUT` carrying a stale version returns `409` with the current body, and the stored body is
  unchanged.
- A non-member of the org gets `404`; a plain member (not admin) succeeds. Show both status codes.
- The next materialization writes the edited body into the tree, not the drafted one.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The drafting pass (`tasks/03`). Precedence and the plugin (`tasks/05`). Staleness, the growth note and
the guardrail writer (`tasks/06`). Any versioning richer than one content hash — no history table, no
revert UI.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` — as `tasks/01`, plus where `tasks/05`
starts. Stream `agent-context`. No stream-ledger entry, no `direction-wedge.md` line.
