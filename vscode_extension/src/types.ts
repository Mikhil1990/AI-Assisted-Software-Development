// Mirrors agent_monitoring/frontend/src/types.ts (phase-d/04's entity model) — this extension is
// a consumer of the same platform, not an inventor of IDE-specific entities (spec 07 Contracts).
// Only the fields this task's status-bar count and task 02's inbox panel need are ported; pull in
// more (Run, etc.) when a later task actually consumes them.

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

export interface RunContextResponse {
  context: Record<string, unknown> | null;
  pipeline_stages: unknown[];
}
