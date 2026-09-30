# GCP connect — IAM propagation delay, lesson from testing (2026-09-13)

**What this is.** A short, dated note capturing one specific failure mode hit while testing the
GCP cloud-grant connect flow against a real project (`personal-agent-vyomgrid`), and the UI
follow-up it suggests. It is not a decision record and does not close anything — the
recommendation below still needs its own Mode A pass against the Settings → Connect cloud panel
(`tasks/05`, unit R12) before it is built.

**What this is not.** Not a repeat of the full first-run field report — see
[gcp-cloud-connector-field-report.md](gcp-cloud-connector-field-report.md) for that — and not the
current-state description of the panel, which is
[connector-experience-playbook.md](../../roadmap/connector-experience-playbook.md).

---

## What happened

The `gcloud` setup script (rendered by `render_gcp_grant_template`,
[agent_core/cloud_credentials/gcp.py:251](../../agent_core/cloud_credentials/gcp.py#L251)) was run
cleanly in Cloud Shell: pool, provider, service account, project role binding, and the
`roles/iam.workloadIdentityUser` binding on the service account all created successfully, and
`gcloud iam service-accounts get-iam-policy` immediately showed the binding correctly scoped to
this grant's single subject (`org:21fb7204-78dc-4a5f-bee7-bcc75bfee683`).

Clicking **Connect** in Settings right after finishing the script failed with:

```
The GCP cloud grant for this org could not be exercised: ('Unable to acquire impersonated
credentials', '... "message": "Permission \'iam.serviceAccounts.getAccessToken\' denied ..."')
```

Everything about the configuration was correct — audience, subject, attribute condition, and IAM
policy all matched what `_gcp_adapter` (`agent_core/cloud_credentials/gcp.py:146`) sends. Retrying
the same connect action roughly 30+ seconds to a couple of minutes later succeeded with no changes
made in GCP.

## Root cause

IAM policy propagation delay. Google documents that a newly created `roles/iam.workloadIdentityUser`
binding — particularly right after the pool/provider/service-account it applies to were also just
created — can take up to a few minutes to become visible to the impersonation
(`iamcredentials.generateAccessToken`) call, even though a policy-read call
(`get-iam-policy`) already reflects it. The error text is real and accurate at the moment it's
returned; it just doesn't mean the setup is wrong.

This is the same *shape* of problem already documented for `SERVICE_DISABLED` (GCP returns an
ambiguous `403` for more than one underlying cause — see
[connector-experience-playbook.md §6.5](../../roadmap/connector-experience-playbook.md)), but a different cause:
here the API is enabled and the policy is correct, it just hasn't propagated yet.

## Suggested UI follow-up (not yet built, not yet decided)

Two small additions to the Connect-cloud flow, for whoever runs `tasks/05`'s or a follow-up Mode A:

1. **Before the first connect attempt** — show a short note alongside the GCP "Verify connection"
   button: *"If you just ran the setup script, GCP's IAM policy can take a minute or two to
   propagate — this may fail once before it succeeds."* Sets expectations instead of reading as a
   hard failure.
2. **On a failed verify** — when the failure is the `exchange` step specifically (as opposed to a
   read-scope failure), suggest waiting ~30 seconds and retrying once before treating it as a real
   misconfiguration, since this exact error is indistinguishable from a real IAM problem at the
   text level.

Neither of these changes anything about `validate_gcp_grant` or `_gcp_adapter`'s behavior — they
are copy/UX only, and don't need a new failure class or retry logic on the backend (a client-side
retry hint costs nothing and doesn't risk masking a real, persistent misconfiguration since the
underlying error message is left untouched).
