export interface Run {
  run_id: string;
  tenant_id: string;
  repo: string;
  pr_number: number;
  action: string;
  deployment_model: string;
  status: string;
  started_at: string;
  completed_at: string | null;
  error: string | null;
  report_chars: number | null;
  comment_action: string | null;
  initiated_by: string | null;
}

export interface Approval {
  id: string;
  run_id: string;
  type: string;
  status: string;
  pr_url: string | null;
  reason: string | null;
  patch_data: string | null;
  created_at: string;
  resolved_at: string | null;
  resolved_by: string | null;
}

export interface PipelineStage {
  name: string;
  label: string;
  status: "reached" | "skipped" | "failed";
}

export interface RunContextResponse {
  context: Record<string, unknown> | null;
  pipeline_stages: PipelineStage[];
}

export interface Stats {
  total_runs: number;
  runs_by_status: Record<string, number>;
  runs_by_action: Record<string, number>;
  pass_fail_by_action: Record<string, { succeeded: number; failed: number }>;
  pending_approvals: number;
  avg_approval_turnaround_seconds: number | null;
}

export interface OrgSummary {
  id: string;
  name: string;
}

export interface Me {
  user_id: string | null;
  org_id: string;
  auth_mode: "local" | "hosted";
  orgs: OrgSummary[];
}

export interface Org {
  id: string;
  name: string;
  created_at: string;
}

export interface OrgMember {
  user_id: string;
  email: string;
  display_name: string | null;
  joined_at: string;
}

export interface RepoConnection {
  id: string;
  org_id: string;
  provider: string;
  remote_url: string;
  default_branch: string | null;
  cache_mode: string;
  cache_config: string | null;
  created_at: string;
}

export interface ApiToken {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
}

export interface MintedApiToken extends ApiToken {
  token: string;
}

export interface AgentCard {
  name: string;
  skill_path: string | null;
  architecture_blocks_link: string | null;
  hitl_doc: string;
  hitl_rows: number[];
  provider: string;
  model: string | null;
  enabled: boolean;
}

export interface AgentDetail extends AgentCard {
  recent_runs: Run[];
}

// Reserved entity (phase-d/04 D3): the durable context a run leaves behind (spec 09).
// Placeholder shape only — no backing API route exists yet, so the fields beyond id/
// run_id/created_at are not named here until 09 defines them.
export interface Session {
  id: string;
  run_id: string;
  created_at: string;
}
