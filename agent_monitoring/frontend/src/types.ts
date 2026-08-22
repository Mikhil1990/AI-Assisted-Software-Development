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
