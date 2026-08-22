import type { Approval, Run, RunContextResponse, Stats } from "./types";

// Relative paths only: in prod the SPA is served by the same FastAPI process (mounted
// at /app, API at /api — see agent_monitoring/api.py), and in dev vite.config.ts
// proxies /api to the backend port. Either way "/api/..." resolves correctly without
// hardcoding a host/port.
const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { Accept: "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // response body wasn't JSON — keep statusText
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

export function fetchStats(): Promise<Stats> {
  return request<Stats>("/stats");
}

export function fetchRuns(params: { tenant_id?: string; status?: string } = {}): Promise<Run[]> {
  const qs = new URLSearchParams();
  if (params.tenant_id) qs.set("tenant_id", params.tenant_id);
  if (params.status) qs.set("status", params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request<Run[]>(`/runs${suffix}`);
}

export function fetchRun(runId: string): Promise<Run> {
  return request<Run>(`/runs/${runId}`);
}

export function fetchRunContext(runId: string): Promise<RunContextResponse> {
  return request<RunContextResponse>(`/runs/${runId}/context`);
}

export function fetchApprovals(status?: string): Promise<Approval[]> {
  const suffix = status ? `?status=${status}` : "";
  return request<Approval[]>(`/approvals${suffix}`);
}

export function approveApproval(id: string): Promise<Approval> {
  return request<Approval>(`/approvals/${id}/approve`, { method: "POST" });
}

export function rejectApproval(id: string, reason: string): Promise<Approval> {
  const form = new FormData();
  form.set("reason", reason);
  return request<Approval>(`/approvals/${id}/reject`, { method: "POST", body: form });
}
