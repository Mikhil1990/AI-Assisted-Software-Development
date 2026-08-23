import * as vscode from "vscode";
import { ApiClient, ApiError } from "./apiClient";
import { renderMarkdown } from "./markdown";
import { filterApprovalsForRepo } from "./repoFilter";
import { Approval } from "./types";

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

function renderApprovalHtml(approval: Approval): string {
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
      </div>
      <div class="error" data-error-for="${escapeHtml(approval.id)}"></div>
    </div>`;
}

function renderPanelHtml(approvals: Approval[]): string {
  const body =
    approvals.length === 0
      ? '<p class="muted">No pending approvals for this repo.</p>'
      : approvals.map(renderApprovalHtml).join("\n");

  return `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body { font-family: var(--vscode-font-family); padding: 12px 16px; line-height: 1.5; }
  .approval { border: 1px solid var(--vscode-panel-border); border-radius: 4px; padding: 10px 12px; margin-bottom: 12px; }
  .approval-header { display: flex; justify-content: space-between; margin-bottom: 6px; }
  .muted { color: var(--vscode-descriptionForeground); font-size: 12px; }
  pre { background: var(--vscode-textCodeBlock-background); padding: 8px; overflow-x: auto; border-radius: 4px; }
  .actions { display: flex; gap: 8px; margin-top: 8px; align-items: center; }
  .reason { flex: 1; }
  .error { color: var(--vscode-errorForeground); font-size: 12px; margin-top: 4px; }
</style>
</head>
<body>
  <div id="root">${body}</div>
  <script>
    const vscodeApi = acquireVsCodeApi();
    document.getElementById("root").addEventListener("click", (event) => {
      const target = event.target;
      if (target.classList.contains("approve")) {
        vscodeApi.postMessage({ command: "approve", id: target.dataset.id });
      } else if (target.classList.contains("reject")) {
        const container = target.closest(".approval");
        const reason = container.querySelector(".reason").value;
        vscodeApi.postMessage({ command: "reject", id: target.dataset.id, reason });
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
      this.panel.webview.onDidReceiveMessage(async (message: { command: string; id: string; reason?: string }) => {
        await this.handleMessage(message);
      });
    } else {
      this.panel.reveal(vscode.ViewColumn.Beside);
    }
    await this.refresh();
  }

  async refresh(): Promise<void> {
    if (!this.panel) return;
    const client = await this.getClient();
    if (!client) {
      this.panel.webview.html = renderPanelHtml([]);
      return;
    }
    try {
      const [approvals, runs] = await Promise.all([client.listPendingApprovals(), client.listRuns()]);
      const repoRoot = this.resolveRepoRoot();
      const scoped = repoRoot ? filterApprovalsForRepo(approvals, runs, repoRoot) : approvals;
      this.panel.webview.html = renderPanelHtml(scoped);
    } catch (err) {
      const detail = err instanceof ApiError ? err.message : String(err);
      vscode.window.showErrorMessage(`Agent Platform: could not load approvals — ${detail}`);
    }
  }

  private async handleMessage(message: { command: string; id: string; reason?: string }): Promise<void> {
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
