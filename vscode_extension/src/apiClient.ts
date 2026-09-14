import { Approval, Me, Run, RunContextResponse } from "./types";

// Thin client over the hosted platform's read API (agent_monitoring/api.py). Uses the Node
// runtime's global `fetch` (bundled with VS Code 1.85+) rather than a new npm dependency —
// vscode_extension/package.json has no runtime dependencies today, matching diffHunks.ts/
// markdown.ts being deliberately dependency-free.

export class ApiError extends Error {}

const REQUEST_TIMEOUT_MS = 15_000;

export class ApiClient {
  constructor(
    private readonly baseUrl: string,
    private readonly token: string,
  ) {}

  // AbortSignal.timeout guards against a stale keep-alive socket: after the machine sleeps,
  // a reused connection can hang indefinitely instead of erroring, freezing the status-bar poll.
  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${path}`, {
        ...init,
        headers: { ...(init?.headers ?? {}), Authorization: `Bearer ${this.token}` },
        signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
      });
    } catch (err) {
      if (err instanceof Error && err.name === "TimeoutError") {
        throw new ApiError(`Request to ${path} timed out after ${REQUEST_TIMEOUT_MS}ms`);
      }
      throw err;
    }
    if (!response.ok) {
      let detail = `${response.status} ${response.statusText}`;
      try {
        const body: unknown = await response.json();
        if (body && typeof body === "object" && typeof (body as { detail?: unknown }).detail === "string") {
          detail = (body as { detail: string }).detail;
        }
      } catch {
        // Response body wasn't JSON — the status line is all we have.
      }
      throw new ApiError(detail);
    }
    return (await response.json()) as T;
  }

  getMe(): Promise<Me> {
    return this.request<Me>("/api/me");
  }

  listPendingApprovals(): Promise<Approval[]> {
    return this.request<Approval[]>("/api/approvals?status=pending");
  }

  listRuns(): Promise<Run[]> {
    return this.request<Run[]>("/api/runs");
  }

  getRunContext(runId: string): Promise<RunContextResponse> {
    return this.request<RunContextResponse>(`/api/runs/${runId}/context`);
  }

  // No CSRF token: a bearer PAT has auth_source == "token", which api.py's _check_csrf
  // (api.py:354-361) exempts by construction — CSRF only applies to cookie sessions.
  approve(approvalId: string): Promise<Approval> {
    return this.request<Approval>(`/api/approvals/${approvalId}/approve`, { method: "POST" });
  }

  reject(approvalId: string, reason: string): Promise<Approval> {
    const body = new URLSearchParams({ reason });
    return this.request<Approval>(`/api/approvals/${approvalId}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    });
  }
}
