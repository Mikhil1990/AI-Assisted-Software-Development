// Fixtures for the visual story's session-5 views: `?view=settings&section=team|cloud|
// notifications|advanced`, `?view=agents`, `?view=agent`, `?view=sessions`, `?view=session`,
// `?view=help`. Matched by URL, like productFixtures. Query flags (read from location.search):
//   role=member   the viewer is a member (the story reads it for the identity too)
//   grants=b      the second set of cloud grants (check failed, two awaiting setup)
//   empty=1       no sessions / no schedules / no tokens

const ago = (m: number) => new Date(Date.now() - m * 60_000).toISOString();

const MEMBERS = [
  { user_id: "user-1", display_name: "Dana Reed", email: "dana@example.invalid", role: "admin", joined_at: ago(60 * 24 * 90) },
  { user_id: "user-2", display_name: "Bob Builder", email: "bob@example.invalid", role: "member", joined_at: ago(60 * 24 * 40) },
  { user_id: "user-3", display_name: null, email: "sam@example.invalid", role: "member", joined_at: ago(60 * 24 * 3) },
];

const GRANT = (cloud: string, over: Record<string, unknown>) => ({
  cloud, audience: `aud-${cloud}`, external_id: "ext12345678", feature_scopes: ["infra_read"],
  preflight_can_create_identity: "yes", aws_role_arn: null, aws_regions: [], aws_stack_name: null,
  gcp_workload_identity_provider: null, gcp_service_account_email: null, azure_tenant_id: null,
  azure_consent_status: null, azure_subscription_id: null, azure_resource_group: null,
  azure_log_analytics_workspace_id: null, azure_role_removal_commands: [], status: "pending",
  last_validated_at: null, last_error: null, created_at: ago(5000), updated_at: ago(60), updated_by: "user-1",
  checks: [], warnings: [], write_capable_roles: [], validation_failure_class: null,
  validation_denial_is_evidence: false, validation_raw_error: null, validated_by: null,
  last_check_attempted_at: null, delegation: null, other_orgs_share_tenant: false, ...over,
});

const CHECKS_OK = [
  { check: "assume_role", ok: true, checked: true, detail: "Assumed the role." },
  { check: "read:infra_read", ok: true, checked: true, detail: "Listed 14 resources.", region: "us-east-1" },
  { check: "read:observability_read", ok: false, checked: true, detail: "AccessDenied: not authorized to perform logs:FilterLogEvents", failure_class: "permission_denied", denial_is_evidence: true, region: "us-east-1" },
];

const GRANTS_A = [
  GRANT("aws", { status: "active", aws_role_arn: "arn:aws:iam::123456789012:role/VyomGridFederatedReadRole", aws_regions: ["us-east-1"], last_validated_at: ago(90), last_check_attempted_at: ago(90), checks: CHECKS_OK }),
  GRANT("gcp", { status: "invalid", gcp_workload_identity_provider: "projects/1/locations/global/workloadIdentityPools/p/providers/v", gcp_service_account_email: "vyomgrid@acme.iam.gserviceaccount.com", last_error: "PERMISSION_DENIED: The caller does not have permission", validation_failure_class: "permission_denied", last_check_attempted_at: ago(20), checks: [{ check: "exchange", ok: false, checked: true, detail: "PERMISSION_DENIED: The caller does not have permission", failure_class: "permission_denied" }] }),
];
const GRANTS_B = [
  GRANT("aws", { status: "check_failed", aws_role_arn: "arn:aws:iam::123456789012:role/VyomGridFederatedReadRole", aws_regions: ["us-east-1"], last_error: "Our check timed out.", last_check_attempted_at: ago(10), last_validated_at: ago(600), checks: CHECKS_OK }),
  GRANT("gcp", { status: "pending" }),
  GRANT("azure", { status: "pending", preflight_can_create_identity: "no", azure_tenant_id: "11111111-1111-1111-1111-111111111111", azure_subscription_id: "22222222-2222-2222-2222-222222222222", azure_resource_group: "rg-acme" }),
];

const TEMPLATE = (cloud: string) =>
  cloud === "gcp"
    ? { cloud, format: "shell", filename: "connect-gcp.sh", gcloud: "gcloud iam workload-identity-pools create vyomgrid \\\n  --location=global", instructions: ["Open Cloud Shell in your project.", "Paste and run the script."] }
    : cloud === "azure"
      ? { cloud, format: "shell", filename: "connect-azure.sh", commands: "az ad sp create --id 0000\naz role assignment create --role Reader --scope /subscriptions/2222", instructions: ["Open Cloud Shell.", "Paste and run the commands."] }
      : { cloud, format: "json", filename: "vyomgrid.template.json", template: { AWSTemplateFormatVersion: "2010-09-09" }, instructions: ["Open CloudFormation.", "Upload the template."] };

const AGENTS = [
  ["product_understanding", true, [1]], ["change_impact", true, [7]], ["code_correction", true, [8, 9]],
  ["feature_planning", true, [1, 2, 3, 4]], ["feature_build", false, [5, 6]], ["incident_learning", true, []],
  ["infrastructure", true, [11]], ["devops", true, [11]], ["sre", true, []], ["audit", true, []],
  ["infra_audit", true, []], ["onboarding", true, []], ["product_import", true, []], ["pr_review", true, []],
  ["session_digest", true, []],
].map(([name, enabled, hitl]) => ({
  name, enabled, hitl_rows: hitl, hitl_doc: "docs/product/hitl-decision-model.md",
  skill_path: `claude_plugin/skills/${name}/SKILL.md`,
  architecture_blocks_link: `docs/architecture/blocks/${String(name).replace(/_/g, "-")}.md`,
  provider: "anthropic", model: "claude-sonnet-5",
}));

const RUN = (id: string, action: string, status: string, m: number, over: Record<string, unknown> = {}) => ({
  run_id: id, tenant_id: "org-1", repo: "acme-api", pr_number: 42, action, deployment_model: "hosted", status,
  started_at: ago(m), completed_at: null, error: null, report_chars: 100, comment_action: null,
  initiated_by: "dana@example.invalid", cost_usd: null, input_tokens: null, output_tokens: null, prompt_hash: null, ...over,
});

const DIGEST =
  "---\nfiles:\n  - billing/resolve.py\n---\n# Session digest\n\nThe resolver returns `None` instead of an empty string, and both callers already cope with that.\n\n" +
  "## What we learned\n\n- The **invoice** path reads the resolver result directly\n- Nothing outside billing calls it\n\n## Open questions\n\nShould an empty string ever be valid?\n";

const SESSIONS = [
  { id: "s1", org_id: "org-1", repo: "acme-api", title: "Fix the resolver's empty result", opened_by: "dana@example.invalid", opened_at: ago(240),
    closed_at: ago(200), digest_markdown: DIGEST, digest_path: null, expires_at: null, reviewed_by: "dana@example.invalid", reviewed_at: ago(180) },
  { id: "s2", org_id: "org-1", repo: "acme-web", title: "Add the nightly digest email", opened_by: "sam@example.invalid", opened_at: ago(30),
    closed_at: null, digest_markdown: null, digest_path: null, expires_at: null, reviewed_by: null, reviewed_at: null },
  { id: "s3", org_id: "org-1", repo: "acme-api", title: "Investigate the duplicate invoice", opened_by: "bob@example.invalid", opened_at: ago(60 * 30),
    closed_at: ago(60 * 29), digest_markdown: "Invoices were created twice when the webhook retried; an idempotency key fixes it.\n\n- One more line", digest_path: null, expires_at: null, reviewed_by: null, reviewed_at: null },
];

export function settingsResponse(url: string, qs: URLSearchParams): unknown | undefined {
  const empty = Boolean(qs.get("empty"));
  if (url.includes("/orgs/") && url.endsWith("/members")) return MEMBERS;
  if (url.endsWith("/personas")) return [{ persona: "tech_lead", user_id: "user-2", assigned_by: "user-1", assigned_at: ago(600) }];
  if (url.includes("/me/notification-preferences")) return [];
  if (url.endsWith("/tokens")) {
    return empty ? [] : [
      { id: "t1", name: "laptop VS Code", prefix: "vg_ab12", created_at: ago(60 * 24 * 10), last_used_at: ago(120), expires_at: null, revoked_at: null },
      { id: "t2", name: "old CI", prefix: "vg_cd34", created_at: ago(60 * 24 * 60), last_used_at: null, expires_at: null, revoked_at: ago(60 * 24) },
    ];
  }
  if (url.endsWith("/schedules")) {
    return empty ? [] : [
      { schedule_id: "sc1", tenant_id: "org-1", name: "Nightly audit", cron: "0 2 * * *", action: "audit", args_json: "[]", overlap_policy: "skip", timeout_seconds: 600, enabled: true,
        last_fired_at: ago(600), last_job_id: "j1", created_at: ago(9000), next_fire_at: new Date(Date.now() + 3600_000).toISOString(), last_job_status: "succeeded", last_run_id: "run-done" },
      { schedule_id: "sc2", tenant_id: "org-1", name: "Weekly digest", cron: "0 8 * * 1", action: "sre-digest", args_json: "[]", overlap_policy: "queue", timeout_seconds: 600, enabled: false,
        last_fired_at: null, last_job_id: null, created_at: ago(9000), next_fire_at: new Date(Date.now() + 86400_000).toISOString(), last_job_status: null, last_run_id: null },
    ];
  }
  if (url.includes("/cloud-grants/") && url.includes("/template")) return TEMPLATE(url.match(/cloud-grants\/([^/?]+)/)?.[1] ?? "aws");
  if (url.endsWith("/cloud-grants")) return { grants: qs.get("grants") === "b" ? GRANTS_B : GRANTS_A };
  if (url.endsWith("/runtime-config")) {
    return { cloud_provider: "gcp", key_vault_uri: null, secrets_manager_arn: null, secret_manager_project: null, github_installation_id: 1,
      ado_organization: null, ado_project: null, updated_at: ago(600), updated_by: "user-1", configured: true, expected_repo_count: 2,
      repos: { declared: 2, connected: 2, read: 2, all_read: true }, last_understood_at: ago(60), code_changed_since_understood: false };
  }
  const agent = url.match(/\/agents\/([^/?]+)$/);
  if (agent) {
    const a = AGENTS.find((x) => x.name === agent[1]) ?? AGENTS[1];
    return { ...a, recent_runs: [
      RUN("run-a", "impact", "succeeded", 30), RUN("run-b", "impact", "failed", 300, { error: "The model returned an empty report." }),
      RUN("run-c", "impact", "pending_approval", 900),
    ] };
  }
  if (url.endsWith("/agents")) return AGENTS;
  const session = url.match(/\/sessions\/([^/?]+)$/);
  if (session) {
    const s = SESSIONS.find((x) => x.id === session[1]) ?? SESSIONS[0];
    return { ...s, participants: ["dana@example.invalid", "sam@example.invalid"], runs: [RUN("run-a", "impact", "succeeded", 230), RUN("run-d", "correct", "succeeded", 210)] };
  }
  if (url.includes("/sessions")) return empty ? [] : SESSIONS;
  if (url.includes("/files/context")) {
    return { docs: [], digests: [{ session_id: "s1", title: "Fix the resolver's empty result", digest_markdown: DIGEST, reviewed: true },
      { session_id: "s3", title: "Investigate the duplicate invoice", digest_markdown: "Idempotency keys fix duplicate webhooks.", reviewed: false }] };
  }
  return undefined;
}

// `?view=product&tab=repos&stage=repos`: two repositories, one mid-onboarding with a failed
// step, one whose GitHub install was never finished.
export const REPOS_STAGE = {
  repos: [
    { id: "c1", org_id: "org-1", provider: "github", remote_url: "https://github.com/acme/billing-api.git", default_branch: "main", cache_mode: "none", cache_config: null, github_installation_id: 1, created_at: ago(9000) },
    { id: "c2", org_id: "org-1", provider: "github", remote_url: "https://github.com/acme/billing-web.git", default_branch: "main", cache_mode: "none", cache_config: null, github_installation_id: null, created_at: ago(8000) },
  ],
  checklist: {
    c1: { repo_id: "c1", status: "failed", error: "Reading stopped at the architecture step.", has_repo_profile: false, last_push_seen_at: null, last_reindexed_at: ago(600), stale: true,
      steps: {
        repo_reachable: { status: "done" }, map_built: { status: "done", files: 212, edges: 640, endpoints: 18, entities: 9 },
        derive_baseline: { status: "error", error: "No model credentials are configured." },
        docs_bridge: { status: "done", docs_indexed: 12, sections_indexed: 40, mentions_indexed: 7 },
        repo_profile: { status: "done", found: false },
        repo_profile_growth: { status: "warning", note: "The notes are long; agents may skim them." },
      },
      prerequisites: [{ key: "llm", label: "A model is configured", status: "missing", detail: "No credentials found.", action: "Add credentials in Model & connection settings." }] },
    c2: { repo_id: "c2", status: "not_started", error: null, steps: {}, has_repo_profile: false, last_push_seen_at: null, last_reindexed_at: null, stale: false },
  },
  runtime: { cloud_provider: null, github_installation_id: null, configured: true, expected_repo_count: 3,
    repos: { declared: 3, connected: 2, read: 0, all_read: false }, last_understood_at: null, code_changed_since_understood: false },
};
