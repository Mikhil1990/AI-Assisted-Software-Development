import * as vscode from "vscode";
import { ApiClient, ApiError } from "./apiClient";
import { renderMarkdown } from "./markdown";
import { filterApprovalsForRepo, filterRunsForRepo } from "./repoFilter";
import { Approval, Run } from "./types";

// The Webview inbox (spec 07 D4, task 02 steps 4-5): reuses markdown.ts to render approval
// artifacts properly rather than a native tree view, which can't show enough of a patch/spec
// to decide on. The panel's script only ever calls acquireVsCodeApi().postMessage — it never
// calls fetch itself, and it never sees the PAT. All API calls (and the token) stay in the
// extension host, inside this class and the ApiClient it's handed.

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// "Open in web" links (task 03 Before-you-start #3-#5): built only when both the api base
// URL and org id are known — omitted rather than pointing at a broken URL otherwise.
function webLink(webBaseUrl: string | undefined, path: string, label: string): string {
  if (!webBaseUrl) return "";
  return `<a class="open-web" data-url="${escapeHtml(webBaseUrl + path)}" href="#">${label}</a>`;
}

function renderApprovalHtml(approval: Approval, webBaseUrl: string | undefined): string {
  const isPatch = approval.type === "code_correction_patch";
  let bodyHtml = "";
  if (isPatch && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      const explanation = typeof data.explanation === "string" ? data.explanation : "";
      const patch = typeof data.patch === "string" ? data.patch : "";
      bodyHtml = renderMarkdown(explanation) + (patch ? `<pre>${escapeHtml(patch)}</pre>` : "");
    } catch {
      // patch_data wasn't valid JSON — leave the body blank rather than crash the panel.
    }
  } else if (approval.pr_url) {
    bodyHtml = `<p><a href="${escapeHtml(approval.pr_url)}">${escapeHtml(approval.pr_url)}</a></p>`;
  }

  // No per-approval canonical route exists yet (spec 04 Planned Scope row 3) — reuse the
  // `run-${run_id}` anchor Approvals.tsx already renders instead of inventing a new route.
  const openInWeb = webLink(webBaseUrl, `/approvals#run-${approval.run_id}`, "Open in web");

  return `
    <div class="approval" data-id="${escapeHtml(approval.id)}">
      <div class="approval-header">
        <strong>${isPatch ? "Patch pending pre-apply approval" : "PR pending merge approval"}</strong>
        <span class="muted">${escapeHtml(approval.created_at)}</span>
      </div>
      ${bodyHtml}
      <div class="actions">
        <button class="approve" data-id="${escapeHtml(approval.id)}">Approve</button>
        <input class="reason" type="text" placeholder="Reason (required to reject)" />
        <button class="reject" data-id="${escapeHtml(approval.id)}">Reject</button>
        ${openInWeb}
      </div>
      <div class="error" data-error-for="${escapeHtml(approval.id)}"></div>
    </div>`;
}

function renderRunHtml(run: Run, webBaseUrl: string | undefined): string {
  const openInWeb = webLink(webBaseUrl, `/runs/${run.run_id}`, "Open in web");
  return `
    <div class="run">
      <div class="approval-header">
        <strong>${escapeHtml(run.repo)} — ${escapeHtml(run.action)}</strong>
        <span class="muted">started ${escapeHtml(run.started_at)}</span>
      </div>
      <div class="actions">${openInWeb}</div>
    </div>`;
}

function renderPanelHtml(approvals: Approval[], runs: Run[], webBaseUrl: string | undefined): string {
  const approvalsBody =
    approvals.length === 0
      ? '<p class="muted">No pending approvals for this repo.</p>'
      : approvals.map((a) => renderApprovalHtml(a, webBaseUrl)).join("\n");
  const runsBody =
    runs.length === 0
      ? '<p class="muted">No runs in flight for this repo.</p>'
      : runs.map((r) => renderRunHtml(r, webBaseUrl)).join("\n");

  return `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body { font-family: var(--vscode-font-family); padding: 12px 16px; line-height: 1.5; }
  h2 { font-size: 13px; text-transform: uppercase; color: var(--vscode-descriptionForeground); margin: 16px 0 8px; }
  .approval, .run { border: 1px solid var(--vscode-panel-border); border-radius: 4px; padding: 10px 12px; margin-bottom: 12px; }
  .approval-header { display: flex; justify-content: space-between; margin-bottom: 6px; }
  .muted { color: var(--vscode-descriptionForeground); font-size: 12px; }
  pre { background: var(--vscode-textCodeBlock-background); padding: 8px; overflow-x: auto; border-radius: 4px; }
  .actions { display: flex; gap: 8px; margin-top: 8px; align-items: center; }
  .reason { flex: 1; }
  .error { color: var(--vscode-errorForeground); font-size: 12px; margin-top: 4px; }
  .open-web { font-size: 12px; }
</style>
</head>
<body>
  <h2>Runs in flight</h2>
  <div id="runs">${runsBody}</div>
  <h2>Pending approvals</h2>
  <div id="root">${approvalsBody}</div>
  <script>
    const vscodeApi = acquireVsCodeApi();
    document.body.addEventListener("click", (event) => {
      const target = event.target;
      if (target.classList.contains("approve")) {
        vscodeApi.postMessage({ command: "approve", id: target.dataset.id });
      } else if (target.classList.contains("reject")) {
        const container = target.closest(".approval");
        const reason = container.querySelector(".reason").value;
        vscodeApi.postMessage({ command: "reject", id: target.dataset.id, reason });
      } else if (target.classList.contains("open-web")) {
        event.preventDefault();
        vscodeApi.postMessage({ command: "openExternal", url: target.dataset.url });
      }
    });
  </script>
</body>
</html>`;
}

export class InboxPanel implements vscode.Disposable {
  private panel: vscode.WebviewPanel | undefined;

  constructor(
    private readonly getClient: () => Promise<ApiClient | undefined>,
    private readonly resolveRepoRoot: () => string | undefined,
    private readonly onActioned: () => Promise<void>,
    private readonly getOrgId: () => Promise<string | undefined>,
    private readonly getApiBaseUrl: () => string,
  ) {}

  async show(): Promise<void> {
    if (!this.panel) {
      this.panel = vscode.window.createWebviewPanel(
        "agentPlatformInbox",
        "Agent Platform: Approvals",
        vscode.ViewColumn.Beside,
        { enableScripts: true, retainContextWhenHidden: true },
      );
      this.panel.onDidDispose(() => {
        this.panel = undefined;
      });
      this.panel.webview.onDidReceiveMessage(
        async (message: { command: string; id: string; reason?: string; url?: string }) => {
          await this.handleMessage(message);
        },
      );
    } else {
      this.panel.reveal(vscode.ViewColumn.Beside);
    }
    await this.refresh();
  }

  /** `{apiBaseUrl}/app/orgs/{orgId}` — undefined when either half is unknown, so links are
   * omitted rather than built broken (task 03 Before-you-start #4). */
  private async webOrgBase(): Promise<string | undefined> {
    const apiBaseUrl = this.getApiBaseUrl();
    if (!apiBaseUrl.trim()) return undefined;
    const orgId = await this.getOrgId();
    if (!orgId) return undefined;
    return `${apiBaseUrl}/app/orgs/${orgId}`;
  }

  async refresh(): Promise<void> {
    if (!this.panel) return;
    const client = await this.getClient();
    if (!client) {
      this.panel.webview.html = renderPanelHtml([], [], undefined);
      return;
    }
    try {
      const [approvals, runs, webOrgBase] = await Promise.all([
        client.listPendingApprovals(),
        client.listRuns(),
        this.webOrgBase(),
      ]);
      const repoRoot = this.resolveRepoRoot();
      const scopedApprovals = repoRoot ? filterApprovalsForRepo(approvals, runs, repoRoot) : approvals;
      const scopedRuns = repoRoot ? filterRunsForRepo(runs, repoRoot) : runs.filter((r) => r.status === "running");
      this.panel.webview.html = renderPanelHtml(scopedApprovals, scopedRuns, webOrgBase);
    } catch (err) {
      const detail = err instanceof ApiError ? err.message : String(err);
      vscode.window.showErrorMessage(`Agent Platform: could not load approvals — ${detail}`);
    }
  }

  private async handleMessage(message: { command: string; id: string; reason?: string; url?: string }): Promise<void> {
    if (message.command === "openExternal") {
      if (message.url) void vscode.env.openExternal(vscode.Uri.parse(message.url));
      return;
    }
    const client = await this.getClient();
    if (!client) return;
    try {
      if (message.command === "approve") {
        await client.approve(message.id);
      } else if (message.command === "reject") {
        if (!message.reason || !message.reason.trim()) {
          vscode.window.showErrorMessage("Agent Platform: a reject reason is required.");
          return;
        }
        await client.reject(message.id, message.reason);
      }
      await this.refresh();
      await this.onActioned();
    } catch (err) {
      const detail = err instanceof ApiError ? err.message : String(err);
      vscode.window.showErrorMessage(`Agent Platform: action failed — ${detail}`);
    }
  }

  dispose(): void {
    this.panel?.dispose();
    this.panel = undefined;
  }
}
