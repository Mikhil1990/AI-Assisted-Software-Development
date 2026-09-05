# R17 · tasks/02 — GCP resource IDs become per-grant

## ⚠️ Before you start

- Read [ADR 0090](../../../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
  §2 in full — including the rejected idempotent-describe-or-create alternative and *why* it is
  rejected as unsafe, not merely as more complex. Do not re-propose it.
- Read `agent_core/cloud_credentials/aws.py::aws_grant_name_suffix` and
  `agent_core/cloud_credentials/gcp.py::render_gcp_grant_template` in full. `_gcp_adapter` and
  `validate_gcp_grant` do not change in this task (VD7) — validation already reads the workload
  identity provider resource name and service-account email the customer pasted back, never
  reconstructs them from a base string.
- **GCP resource-name character limits are real constraints, not suggestions**: a service-account
  `account_id` is `^[a-z](?:[-a-z0-9]{4,28}[a-z0-9])$` — 6 to 30 characters total. Compute the
  suffixed default before choosing where to shorten the base string (Review Note 3).
- Record the `uv run pytest` baseline before the first edit.
- K7: the tests named in Evaluation Criteria only.

## Steps

1. **Lift the suffix derivation to a shared helper.** Move `aws_grant_name_suffix`'s logic (or the
   function itself) into `agent_core/cloud_credentials/types.py` as `grant_name_suffix(external_id:
   str) -> str` — the identical 8-character alnum-filtered slice, used by both `aws.py` and `gcp.py`.
   Keep `aws_grant_name_suffix` as a thin wrapper (or a direct re-export) so `tasks/01`'s AWS
   behavior and its existing tests are untouched.
2. **Shorten the GCP base names to leave suffix room.** `GCP_DEFAULT_SERVICE_ACCOUNT_ID =
   "vyomgrid-federated-read"` is 23 characters; an 8-char suffix plus a separator needs at most 9
   more, so rename the base to something that fits within 30 total once suffixed (e.g.
   `"vyomgrid-fed-read"`, 17 chars + `-` + 8 = 26). Do the same length check for
   `GCP_DEFAULT_POOL_ID` / `GCP_DEFAULT_PROVIDER_ID` against their own limits (pool and provider IDs:
   4–32 characters) — they have more headroom, but confirm rather than assume.
3. **Make the three defaults per-grant.** Change `render_gcp_grant_template`'s signature so
   `pool_id`, `provider_id`, `service_account_id` default to
   `f"{GCP_DEFAULT_POOL_ID}-{grant_name_suffix(external_id)}"` (and the provider/service-account
   equivalents) when the caller does not override them, taking a new `external_id: str = ""`
   parameter — mirroring `render_aws_cloudformation_template`'s `external_id` parameter exactly. An
   empty `external_id` yields the unsuffixed pre-task names (only reachable for the same reason AWS's
   is: never re-rendered for an existing grant, VD4).
4. **Wire the call site.** Find where `render_gcp_grant_template` is invoked (the `GET
   …/cloud-grants/gcp/template` route) and pass the grant's `external_id`, exactly as the AWS route
   already passes it to `render_aws_cloudformation_template`.
5. **No panel change is required for the common case.** Unlike AWS, GCP needs no branching question —
   every render is suffixed, always, so there is no first-connection/subsequent-connection
   distinction to ask about (ADR 0090 §2 — GCP has no per-account singleton to route around).

## Evaluation Criteria

- [ ] `grant_name_suffix("abcd1234efgh")` returns the same 8-character result
      `aws_grant_name_suffix` returned before this task, for the same input — the AWS suffix behavior
      is unchanged (assert byte-for-byte on a fixed `external_id` fixture).
- [ ] `render_gcp_grant_template(..., external_id="abcd1234efgh")`'s `pool_id`, `provider_id`, and
      `service_account_id` (read back from the generated `gcloud`/Terraform output) each end in the
      same 8-character suffix, and none collides with the unsuffixed pre-task defaults.
- [ ] The generated `service_account_id` string is **at most 30 characters** and matches
      `^[a-z](?:[-a-z0-9]{4,28}[a-z0-9])$` — assert both the length and the regex, not just eyeball it
      (Review Note 3).
- [ ] `render_gcp_grant_template(..., external_id="")` (or omitted) reproduces the exact pre-task
      unsuffixed defaults (`"vyomgrid"` / `"vyomgrid-oidc"` / whatever the shortened base name is) —
      confirming an existing grant's re-render path, were it ever exercised, would not silently
      rename resources out from under it (VD4).
- [ ] A grant fixture carrying the pre-task unsuffixed `gcp_workload_identity_provider` and
      `gcp_service_account_email` still validates `active` against a stubbed exchange —
      `validate_gcp_grant` is untouched and this is a regression check (Review Note 2).
- [ ] Two calls to `render_gcp_grant_template` with different `external_id` values produce
      non-colliding `pool_id`/`provider_id`/`service_account_id` triples — the direct test of the bug
      this task fixes.
- [ ] `uv run pytest` — report the count before and after.

## Out of scope for this task

AWS (`tasks/01`), Azure (`tasks/03`), any change to `_gcp_adapter` or `validate_gcp_grant`'s pass/fail
assertions (VD7), and an idempotent describe-or-create branch — rejected in ADR 0090 §2, not deferred.
