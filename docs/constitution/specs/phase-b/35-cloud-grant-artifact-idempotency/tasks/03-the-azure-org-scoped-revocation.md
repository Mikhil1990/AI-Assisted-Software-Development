# R17 · tasks/03 — Azure revocation defaults to removing this org's own role assignments

## ⚠️ Before you start

- Read [ADR 0090](../../../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
  §3 in full, and [ADR 0080](../../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
  §3 — Azure isolation is the tenant boundary, consent, and role assignments, **never a per-org
  value**. This task must not attempt to add one (e.g. a per-org FIC subject, a per-org app
  registration) — that is explicitly rejected, not merely undiscussed.
- Read `agent_core/cloud_credentials/azure.py::render_azure_grant_template` in full — the
  `assignments` list (role + scope + why) it already builds is what Step 2 below mirrors for
  removal. `_azure_adapter` and `validate_azure_grant` do not change in this task (VD7).
- Read `agent_monitoring/api/_helpers.py::CLOUD_GRANT_REVOCATION_STEP` (Python, backend response
  copy) and `agent_monitoring/frontend/src/components/ConnectCloud/copy.ts`'s
  `CLOUD_REVOCATION_STEP` / `CLOUD_REVOCATION_COMMAND` / `cloudRevocationCommand` (TypeScript, panel
  copy) — **two places carrying the same fact**, both need the primary/last-resort restructuring.
- Read `agent_monitoring/api/_app.py::api_delete_cloud_grant` (~line 1264) and
  `db_sqlite.py`/`db_postgres.py::get_org_cloud_grant` / `list_org_cloud_grants` — the new sibling
  query in Step 1 sits beside these, same file, same backend-mirroring convention.
- **VD5**: the sibling check returns a count, never the other org's id or name. **VD6**: deleting the
  enterprise application is kept, not removed — it is demoted, and remains the only complete path for
  an org that is the tenant's sole connection.
- Record the `uv run pytest` baseline before the first edit.
- K7: the tests named in Evaluation Criteria only.

## Steps

1. **Add the sibling-tenant count query**, both backends: `count_other_active_cloud_grants_by_tenant
   (conn, org_id: str, cloud: str, tenant_id: str) -> int` — `SELECT COUNT(*) FROM
   org_cloud_grants WHERE cloud = ? AND azure_tenant_id = ? AND org_id != ? AND status = 'active'`.
   Generalize the parameter name (`cloud`, `tenant_id`) rather than hardcoding `"azure"` even though
   only Azure calls it today — the query has no azure-specific SQL, only an azure-specific caller.
2. **Generate the removal commands.** Add `azure_role_removal_commands(grant: dict) -> List[str]` in
   `agent_core/cloud_credentials/azure.py`, mirroring `render_azure_grant_template`'s `assignments`
   construction: for each role this grant's `feature_scopes` implies (`azure_role_assignments`), at
   the same scope (`azure_grant_scope` / the workspace scope), emit
   `az role assignment delete --assignee-object-id "$SP_OBJECT_ID" --role "<role>" --scope
   "<scope>"`, prefixed by a line deriving `SP_OBJECT_ID` the same way `render_azure_grant_template`
   does (`az ad sp show --id <app_client_id> --query id -o tsv`). Read the object id, never assume the
   caller already has it.
3. **Wire the sibling check into the delete route.** In `api_delete_cloud_grant`, when `cloud ==
   "azure"` and the existing row's `status == "active"`, call the new count query with the row's
   `azure_tenant_id`. If it is `> 0`, add a field to the response — e.g. `"other_orgs_share_tenant":
   true` — never the count or any identifying detail beyond the boolean, and never block the delete
   itself (our row is always ours to forget; VD7 from R12 is unchanged).
4. **Surface the same check pre-delete, not only in the response.** Add a `GET`-safe read (e.g. a
   field on the existing grant-fetch response, or a small dedicated endpoint) the panel calls before
   rendering the disconnect confirm dialog, so the warning is visible **before** the irreversible
   click — mirroring how `CLOUD_RECONNECT_COST` is already shown pre-delete (2026-09-05 entry), not
   only in the `DELETE` response nobody reads.
5. **Restructure the revocation copy**, both the Python `CLOUD_GRANT_REVOCATION_STEP["azure"]`
   response string and the TypeScript `CLOUD_REVOCATION_STEP.azure` / `CLOUD_REVOCATION_COMMAND.azure`
   / `cloudRevocationCommand`: the primary instruction becomes "remove this org's role assignments"
   with the Step 2 commands rendered inline (parameterized by the grant, the way
   `cloudRevocationCommand` already takes `grant` for AWS); "delete the enterprise application" is
   kept as a clearly labeled secondary action, with copy stating it affects every org sharing the
   tenant.
6. **Render the sibling warning in the confirm dialog** (`CloudGrantCard.tsx`), shown only when
   `other_orgs_share_tenant` is true and only for Azure, recommending the role-assignment-removal
   action explicitly rather than leaving the admin to infer it from two now-visible options.

## Evaluation Criteria

- [ ] `count_other_active_cloud_grants_by_tenant` returns `0` for an org with no Azure-tenant
      siblings, and the correct count (not `0` and not the requesting org's own row counted) for a
      fixture with two orgs sharing one `azure_tenant_id`, both `active` — test both backends.
- [ ] The count excludes a sibling row that is `pending` or `invalid` — only `active` counts.
- [ ] `azure_role_removal_commands(grant)` returns one `az role assignment delete` line per role in
      `azure_role_assignments(grant["feature_scopes"])`, each naming the exact scope
      `render_azure_grant_template` would have assigned that role to (assert set equality between the
      `create` assignments and the `delete` commands' role+scope pairs, for the same grant).
- [ ] `DELETE …/cloud-grants/azure` against a fixture with a sibling returns
      `other_orgs_share_tenant: true`; against one with none, `false` or the field omitted — and in
      neither case does the count or the sibling org's id/name appear anywhere in the response body
      (grep the JSON) (VD5).
- [ ] The delete still succeeds (our row is removed) regardless of the sibling count — the check is
      informational only, never a block (VD7 precedent from R12 holds).
- [ ] `CLOUD_REVOCATION_STEP.azure` and the Python `CLOUD_GRANT_REVOCATION_STEP["azure"]` both name
      role-assignment removal as the primary action and enterprise-application deletion as a
      secondary/last-resort one — assert on the text (both files), not just that it changed.
- [ ] The confirm dialog renders the sibling warning when (and only when) the panel's pre-delete read
      reports a sibling, for an `active` Azure grant — `npx vitest run` covers both branches.
- [ ] A grant fixture with an empty `azure_subscription_id`/`azure_resource_group` (half-configured)
      does not crash `azure_role_removal_commands` — it returns an empty list or a clear
      "not enough information" marker, never an unhandled exception.
- [ ] `uv run pytest` and `npx vitest run` — report both counts before and after; `npx tsc --noEmit`
      clean.

## Out of scope for this task

AWS (`tasks/01`), GCP (`tasks/02`), any change to `_azure_adapter`, `validate_azure_grant`, or the
federation/identity model (VD7, and explicitly rejected in ADR 0090 §3: per-org app registrations,
any per-org claim on the FIC). Naming the sibling org to the disconnecting admin — rejected (VD5).
