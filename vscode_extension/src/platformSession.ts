import * as vscode from "vscode";
import { ApiClient, ApiError } from "./apiClient";

// The shared-platform half of the extension (spec 07 task 01): a bearer PAT in SecretStorage,
// and a status-bar count polled off the same endpoint the web nav badge reads. Entirely additive
// — activate() must stay silent and cheap when no PAT is stored, so the existing on-demand
// change-impact command (runChangeImpact, extension.ts) keeps working unchanged whether or not
// the user has ever signed in.

const SECRET_KEY = "agentPlatform.pat";
const POLL_INTERVAL_MS = 60_000;

export class PlatformSession implements vscode.Disposable {
  private statusBarItem: vscode.StatusBarItem | undefined;
  private pollTimer: ReturnType<typeof setInterval> | undefined;
  private orgId: string | undefined;

  constructor(private readonly context: vscode.ExtensionContext) {}

  getApiBaseUrl(): string {
    return vscode.workspace.getConfiguration("agentPlatform").get<string>("apiBaseUrl", "");
  }

  async getClient(): Promise<ApiClient | undefined> {
    const token = await this.context.secrets.get(SECRET_KEY);
    if (!token) return undefined;
    return new ApiClient(this.getApiBaseUrl(), token);
  }

  /** Called once at activation — resumes a prior session's status bar without re-prompting. */
  async restore(): Promise<void> {
    const token = await this.context.secrets.get(SECRET_KEY);
    if (token) {
      this.startStatusBar();
      await this.refreshCount();
    }
  }

  async signIn(): Promise<void> {
    const baseUrl = this.getApiBaseUrl();
    if (!baseUrl.trim()) {
      vscode.window.showErrorMessage(
        "Agent Platform: set agentPlatform.apiBaseUrl before signing in."
      );
      return;
    }

    const token = await vscode.window.showInputBox({
      title: "Agent Platform: Sign In",
      prompt: "Paste a Personal Access Token minted from the web app's Settings screen.",
      password: true,
      ignoreFocusOut: true,
    });
    if (!token) return;

    let me;
    try {
      const client = new ApiClient(baseUrl, token);
      me = await client.getMe();
    } catch (err) {
      const detail = err instanceof ApiError ? err.message : String(err);
      vscode.window.showErrorMessage(`Agent Platform: sign-in failed — ${detail}`);
      return;
    }

    this.orgId = me.org_id;
    await this.context.secrets.store(SECRET_KEY, token);
    this.startStatusBar();
    await this.refreshCount();
    vscode.window.showInformationMessage("Agent Platform: signed in.");
  }

  async signOut(): Promise<void> {
    await this.context.secrets.delete(SECRET_KEY);
    this.orgId = undefined;
    this.stopStatusBar();
  }

  /** Cached after signIn()/restore(); resolved lazily on a cold restore so task 03's deep
   * links (web URL needs the org id) don't force every activation to make an extra call. */
  async getOrgId(): Promise<string | undefined> {
    if (this.orgId) return this.orgId;
    const client = await this.getClient();
    if (!client) return undefined;
    try {
      const me = await client.getMe();
      this.orgId = me.org_id;
      return this.orgId;
    } catch {
      return undefined;
    }
  }

  private startStatusBar(): void {
    if (!this.statusBarItem) {
      this.statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 100);
      this.context.subscriptions.push(this.statusBarItem);
    }
    this.statusBarItem.text = "$(bell) …";
    this.statusBarItem.command = "agentPlatform.openInbox";
    this.statusBarItem.show();

    if (!this.pollTimer) {
      this.pollTimer = setInterval(() => {
        void this.refreshCount();
      }, POLL_INTERVAL_MS);
    }
  }

  private stopStatusBar(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = undefined;
    }
    if (this.statusBarItem) {
      this.statusBarItem.dispose();
      this.statusBarItem = undefined;
    }
  }

  /** Public so the inbox panel can refresh the same count right after an approve/reject,
   * instead of leaving a stale number until the next poll tick. */
  async refreshCount(): Promise<void> {
    if (!this.statusBarItem) return;
    const client = await this.getClient();
    if (!client) return;
    try {
      const approvals = await client.listPendingApprovals();
      this.statusBarItem.text = `$(bell) ${approvals.length} waiting`;
    } catch {
      this.statusBarItem.text = "$(warning) Agent Platform";
    }
  }

  dispose(): void {
    this.stopStatusBar();
  }
}
