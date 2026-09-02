# R12 · tasks/05 — The *Connect cloud* panel and reconciliation

## ⚠️ Before you start

- `tasks/01` plus **at least one** of `tasks/02`–`04` must be done. The panel renders whichever
  clouds are built; do not stub a cloud that has no adapter — show it as unavailable instead.
- Read the spec plan's **Verified Decisions** and **Review Notes** in full. VD7 (deleting our row
  revokes nothing) is a **UI obligation** in this task, not just an API one.
- Read `agent_monitoring/frontend/src/pages/Settings.tsx` — the org runtime-config panel and D6's
  `ProductProfilePanel` are the shape to match. This is a new panel in an existing page, not a new
  route.
- Read `agent_monitoring/frontend/src/api.ts` and `types.ts` — add the grant types and calls there,
  as every other feature does.
- Admin-only, per [ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md).
  A non-admin member sees the grant's **state**, never the mutation controls — the same read/write
  split the existing config panels use.
- Record the `uv run pytest` baseline before the first edit.
- K7: the tests named in Evaluation Criteria only.

## Steps

1. **`ConnectCloudPanel` in `Settings.tsx`.** For each of Azure / AWS / GCP: current grant state
   (`not connected | pending | active | invalid | revoked`), `last_validated_at`, and any warning
   from the last validate (including the over-privilege warning — VD5 makes it a warning, so it has
   to be **visible**, or warning-not-blocking becomes warning-not-existing).
2. **The connect flow**, in the order the spec's *Functional Behavior* diagram gives:
   pick cloud → tick feature scopes (with `pipeline_read` shown **only** for AWS, per ADR 0078 §5 —
   do not render a disabled checkbox on the other two, render nothing) → create → **render the
   template/consent artifact for copy-paste or download** → the admin deploys it in their own
   console → they paste back the role ARN / WIF provider + service-account email, or confirm Azure
   consent → **Validate** → the panel shows the result.
3. **Never present the artifact as something we run.** The copy is explicit that the admin deploys it
   in their own account and that we never hold a credential — this is the panel where the product's
   central security claim is either made legible or lost.
4. **The disconnect flow** (VD7): deleting a grant must state, before confirming, that it removes our
   record but **does not revoke access** — and name the exact action still theirs (delete the IAM
   role + OIDC provider / the WIF pool + service account / the enterprise application). Show that
   text on the confirm dialog, not only in the response body.
5. **Finalize the read-only test** over the whole family: confirm
   `tests/agent_core/test_cloud_query_readonly.py` covers `cloud_credentials.py` plus every adapter
   file this spec touched, and that the STS/token-exchange allowance added in `tasks/02` is a named
   per-file exception rather than a loosened pattern (VD8).
6. **Reconcile the map** — every row this unit changed:
   - `map/01-feature-map.md` — a new **F21 — Customer-granted cloud access** section (feature → file),
     and the reverse index rows for the new and changed files.
   - `map/02-module-graph.md` — a new edge-table row for `agent_core/cloud_credentials.py` (may
     import: `models/tenant.py`, `secrets.py`, lazily `agent_monitoring.db` and the per-cloud SDK
     inside an adapter; must not import: `cli.py`, any agent, `agent_monitoring/api.py`), and updates
     to the `{azure,aws,gcp}_resource_query.py`, `observability/`, and `pipeline_query_*` rows to
     name the new credential source.
   - `map/04-data-contracts.md` §3 — the `org_cloud_grants` table, with the
     references-never-credentials rule stated as `org_runtime_config`'s entry states it.
   - `map/05-surface-map.md` — §2 the new HTTP routes **including the two unauthenticated
     `/.well-known/` ones** (call out that they are deliberately public — Review Note 2), and §5 the
     new environment variables for the issuer URL and signing-key secret names.
   - `map/03-runtime-flows.md` — a new flow for the grant connect + per-run credential resolution.
7. **Reconcile the docs**: [connectors.md](../../../../../status/connectors.md) (the three cloud
   grants as a connector family), [deployment.md](../../../../../status/deployment.md) (the issuer as
   a new operational dependency, its key-rotation procedure, and — if `tasks/04` fell back to a
   certificate — that certificate's expiry and rotation), and
   `docs/architecture/07-deployment-view.md` (the issuer endpoints and the multi-tenant Entra app as
   infrastructure).
8. **Close the loop**: flip this spec's `**Status:**` line to `built` with the date, unit, test
   count and stream; append the dated `docs/status/phase-b-implementation-log.md` entry per
   CLAUDE.md §2.3.1; run `uv run python scripts/spec_status_rollup.py --write` and confirm
   `--check` exits `0`. **Never hand-edit a generated block.**

## Evaluation Criteria

- [ ] `npm run build` in `agent_monitoring/frontend/` exits `0` with no new TypeScript errors.
- [ ] As an **admin**, the panel shows create/validate/delete controls; as a **member**, it shows
      state only and no mutation control (verify both, in the browser or by asserting on the
      rendered tree).
- [ ] The AWS scope list shows `pipeline_read`; the Azure and GCP lists do not render it at all
      (not "render it disabled").
- [ ] Creating a grant renders the template/consent artifact in the panel and it is copyable.
- [ ] An `invalid` grant shows its `last_error`; an `active` grant with an over-privilege warning
      shows the warning (VD5 — assert the warning text is present, not just the `active` badge).
- [ ] The delete confirm dialog contains the customer-side revocation text (assert on the string).
- [ ] `test_cloud_query_readonly.py` lists `cloud_credentials.py` and every adapter this spec
      touched; the token-exchange allowance is a named per-file exception, verifiable by reading the
      test.
- [ ] Every `map/` file named in Step 6 has a diff, and `docs_sync` reports no unreconciled section
      for any file this spec touched.
- [ ] `uv run python scripts/spec_status_rollup.py --check` exits `0`.
- [ ] `uv run pytest` — report the count before and after, and state which criteria across all five
      task files could **not** be verified and why (the live-cloud ones almost certainly could not;
      say so plainly rather than letting them pass silently).

## Out of scope for this task

Any new backend capability. If the panel wants an endpoint that does not exist, that is a gap in
`tasks/01`–`04` — go back and add it there rather than growing this task into a second backend step.
