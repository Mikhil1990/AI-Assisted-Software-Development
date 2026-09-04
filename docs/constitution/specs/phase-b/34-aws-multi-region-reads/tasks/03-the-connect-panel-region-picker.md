# R16 · tasks/03 — The connect-panel region picker

## ⚠️ Before you start

- **`tasks/01` must be built** — this task PATCHes `aws_regions`, which does not exist server-side
  until then. It does not depend on `tasks/02`.
- Read [ADR 0087](../../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
  §2 and this spec's VD2 — the picker's entire job is to make blocking-on-empty visible and
  actionable, not to soften it.
- Read `agent_monitoring/frontend/src/components/ConnectCloud.tsx` around `AWS_REGION_LIMITATION_COPY`
  (currently ~line 168 and its two render sites ~1336/1372) and the existing `feature_scopes`
  checkbox rendering in the same component — the region picker is the same *kind* of control
  (a set the admin selects from) and should follow that component's existing conventions for
  multi-value selection rather than inventing a new pattern.
- Read [docs/help/onboarding.md](../../../../../help/onboarding.md)'s AWS section — it states
  today's single-region limitation in customer-facing language and must be regenerated to match
  this unit's actual behavior, not hand-edited out of sync with the renderer.
- K7: ask before adding tests. There is no frontend test runner in this repo (established
  precedent, phase-b/32 tasks/01) — say what "verified" means here before starting, matching that
  task's approach (source-level assertion + a manual walkthrough, not an automated render).

## Steps

1. **Remove `AWS_REGION_LIMITATION_COPY` and its two render sites.** It described a limitation
   this unit removes; leaving it in place beside a working region picker would misstate the
   product.

2. **Add a region multi-select to the AWS card only** (Review Note 5 — GCP/Azure cards are
   untouched). Starts empty for a new grant. A short list of common AWS regions is enough for v1
   (matching the closed-list precedent this codebase already uses for feature scopes) — do not
   build a searchable/paginated picker for this; ask before scoping up if the region list needs to
   be exhaustive.

3. **Wire selection to `PATCH …/cloud-grants/aws` with `aws_regions`**, following the exact pattern
   `aws_role_arn`/`feature_scopes` already use in this component — same request shape, same
   optimistic-update-or-refetch behavior, nothing new invented.

4. **Block "finish connecting" / the validate action while the list is empty (VD2, Review Note
   matching ADR 0087 §2).** A clear inline message naming what's missing, not a disabled button
   with no explanation. This must degrade the same way a missing Role ARN already blocks validate
   today — reuse that existing precondition-check pattern rather than adding a parallel one.

5. **Render per-region validate results once `tasks/01` ships them.** If `validation_checks` now
   carries `region`-tagged entries, group the AWS card's check display by region so a customer with
   3 regions and 2 scopes sees which of the 6 pairs passed, rather than an undifferentiated list
   losing the region axis. Follow the existing three-state (`passed` / `could not verify` /
   `failed`) rendering convention (playbook F6) — this task extends its grouping, not its states.

6. **Regenerate `docs/help/onboarding.md`'s AWS section** from the actual renderer/copy, matching
   the existing generation path R14's `tasks/01`/`tasks/03` already established — no hand-written
   drift from what the panel actually shows.

7. **Reconcile `map/05-surface-map.md`** for the changed AWS card surface and any doc section the
   `docs_sync` hook names.

## Evaluation Criteria

1. `grep -rn "AWS_REGION_LIMITATION_COPY" agent_monitoring/frontend/src/` returns nothing.
2. `npx tsc -b && npm run build` exits 0.
3. The AWS card's "finish connecting" / validate control is disabled (or otherwise blocked) with an
   explanatory message when the region list is empty, and becomes available once at least one
   region is selected. Show both states.
4. A region selection round-trips: pick regions, PATCH, reload the panel, confirm the same regions
   render as selected — mirroring `tasks/01` Evaluation Criterion 1 from the frontend side.
5. `grep -rn "aws_region\b" agent_monitoring/frontend/src/components/ConnectCloud.tsx` shows only
   the new `aws_regions` multi-select code — no remaining reference to the old singular
   limitation-copy concept.
6. GCP and Azure cards are byte-for-byte unchanged by this task — diff the component to confirm no
   edit touched either cloud's render branch.
7. `docs/help/onboarding.md`'s AWS section states the region requirement in terms matching what the
   renderer actually shows (no `SecurityAudit`/`ReadOnlyAccess`-style drift — same discipline
   R14 tasks/01 Evaluation Criterion 13 already established for this document).
8. The log states plainly what "verified" meant for the rendering criteria (no frontend test
   runner exists), matching phase-b/32 tasks/01's precedent.

## Out of scope for this task

Region-list storage and the validator (`tasks/01`, already built), the read-path fan-out
(`tasks/02`), any change to GCP or Azure's connect cards, an exhaustive/searchable region list.
