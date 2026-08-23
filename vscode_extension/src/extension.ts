import * as vscode from "vscode";
import * as cp from "child_process";
import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import { parseDiffHunks } from "./diffHunks";
import { InboxPanel } from "./inboxPanel";
import { renderMarkdown } from "./markdown";
import { PlatformSession } from "./platformSession";

// State for the current run's gutter decorations — re-created per run since the
// severity color (and therefore the decoration type) can change between runs.
let currentDecorationType: vscode.TextEditorDecorationType | undefined;
let pendingDecorations: Map<string, number[]> = new Map(); // absolute file path -> 0-based line numbers

function severityColor(label: string): string {
  if (label.includes("High")) return "rgba(255, 0, 0, 0.15)";
  if (label.includes("Medium")) return "rgba(255, 200, 0, 0.15)";
  return "rgba(0, 200, 0, 0.12)";
}

function execAsync(command: string, cwd: string): Promise<{ stdout: string; stderr: string }> {
  return new Promise((resolve, reject) => {
    cp.exec(command, { cwd, maxBuffer: 1024 * 1024 * 20 }, (err, stdout, stderr) => {
      if (err) {
        reject(new Error(stderr || stdout || err.message));
      } else {
        resolve({ stdout, stderr });
      }
    });
  });
}

function getConfig() {
  const cfg = vscode.workspace.getConfiguration("agentPlatform");
  return {
    agentCliCommand: cfg.get<string>("agentCliCommand", "agent-cli"),
    repoPath: cfg.get<string>("repoPath", ""),
    detectionMode: cfg.get<string>("detectionMode", ""),
  };
}

function resolveRepoRoot(configuredRepoPath: string): string | undefined {
  if (configuredRepoPath.trim()) return configuredRepoPath.trim();
  const folders = vscode.workspace.workspaceFolders;
  if (folders && folders.length > 0) return folders[0].uri.fsPath;
  return undefined;
}

function quote(value: string): string {
  return `"${value.replace(/"/g, '\\"')}"`;
}

function applyDecorations(changedFiles: Map<string, number[]>, color: string) {
  if (currentDecorationType) {
    currentDecorationType.dispose();
  }
  currentDecorationType = vscode.window.createTextEditorDecorationType({
    isWholeLine: true,
    backgroundColor: color,
    overviewRulerColor: color,
    overviewRulerLane: vscode.OverviewRulerLane.Full,
  });
  pendingDecorations = changedFiles;

  for (const editor of vscode.window.visibleTextEditors) {
    applyToEditor(editor);
  }
}

function applyToEditor(editor: vscode.TextEditor) {
  if (!currentDecorationType) return;
  const lines = pendingDecorations.get(editor.document.uri.fsPath);
  if (!lines) {
    editor.setDecorations(currentDecorationType, []);
    return;
  }
  const ranges = lines.map((lineNo) => {
    const line = Math.max(0, Math.min(lineNo, editor.document.lineCount - 1));
    return new vscode.Range(line, 0, line, 0);
  });
  editor.setDecorations(currentDecorationType, ranges);
}

function applyDecorationsFromContext(repoRoot: string, contextData: any) {
  const diff: string = contextData.git_diff || "";
  const hunks = parseDiffHunks(diff);
  if (hunks.length === 0) return;

  const severityLabel: string = contextData.product_understanding?.blast_radius_score?.severity_label || "🟢 Low";
  const color = severityColor(severityLabel);

  const fileMap = new Map<string, number[]>();
  for (const hunk of hunks) {
    const absolutePath = path.isAbsolute(hunk.path) ? hunk.path : path.join(repoRoot, hunk.path);
    fileMap.set(
      absolutePath,
      hunk.changedLines.map((l) => l - 1) // agent-cli's diff is 1-based; VS Code Ranges are 0-based.
    );
  }

  applyDecorations(fileMap, color);
}

// Web -> IDE deep link (spec 07 task 03 step 6): "a finding" is the run's git_diff, the same
// field applyDecorationsFromContext already parses for the local on-demand check — there is no
// separate "finding" entity anywhere in the data model (see tasks/03 Before-you-start #2).
async function openFirstChangedLocation(repoRoot: string, contextData: any): Promise<boolean> {
  const diff: string = contextData.git_diff || "";
  const hunks = parseDiffHunks(diff).filter((h) => h.changedLines.length > 0);
  if (hunks.length === 0) return false;

  applyDecorationsFromContext(repoRoot, contextData);

  const first = hunks[0];
  const absolutePath = path.isAbsolute(first.path) ? first.path : path.join(repoRoot, first.path);
  const line = Math.max(0, first.changedLines[0] - 1); // agent-cli's diff is 1-based.

  const document = await vscode.workspace.openTextDocument(absolutePath);
  const editor = await vscode.window.showTextDocument(document, vscode.ViewColumn.Active);
  const range = new vscode.Range(line, 0, line, 0);
  editor.selection = new vscode.Selection(range.start, range.end);
  editor.revealRange(range, vscode.TextEditorRevealType.InCenter);
  return true;
}

function showReportWebview(reportMarkdown: string) {
  const panel = vscode.window.createWebviewPanel(
    "agentPlatformChangeImpact",
    "Change Impact Report",
    vscode.ViewColumn.Beside,
    { enableScripts: false }
  );
  const bodyHtml = renderMarkdown(reportMarkdown);
  panel.webview.html = `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body { font-family: var(--vscode-font-family); padding: 16px 24px; line-height: 1.5; }
  h1, h2, h3 { border-bottom: 1px solid var(--vscode-panel-border); padding-bottom: 4px; }
  code { background: var(--vscode-textCodeBlock-background); padding: 1px 4px; border-radius: 3px; }
  pre { background: var(--vscode-textCodeBlock-background); padding: 10px; overflow-x: auto; border-radius: 4px; }
</style>
</head>
<body>${bodyHtml}</body>
</html>`;
}

async function runChangeImpact() {
  const { agentCliCommand, repoPath, detectionMode } = getConfig();
  const repoRoot = resolveRepoRoot(repoPath);
  if (!repoRoot) {
    vscode.window.showErrorMessage(
      "Agent Platform: no workspace folder open and agentPlatform.repoPath is not set."
    );
    return;
  }

  await vscode.window.withProgress(
    {
      location: vscode.ProgressLocation.Notification,
      title: "Agent Platform: Change Impact Analysis",
      cancellable: false,
    },
    async (progress) => {
      const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "agent-platform-"));
      const contextJsonPath = path.join(tmpDir, "impact-context.json");
      const reportPath = path.join(tmpDir, "impact-report.md");

      try {
        // Step 1 — deterministic context (diff + Product Understanding, no LLM call,
        // no credentials needed) drives the gutter decorations immediately, before the
        // slower LLM-calling report finishes.
        progress.report({ message: "Gathering context (diff + Product Understanding)…" });
        await execAsync(
          `${agentCliCommand} context --local --repo-path ${quote(repoRoot)} --output ${quote(contextJsonPath)}`,
          repoRoot
        );
        const contextData = JSON.parse(fs.readFileSync(contextJsonPath, "utf-8"));
        applyDecorationsFromContext(repoRoot, contextData);

        // Step 2 — the actual narrative report (calls the LLM; needs credentials
        // configured the same way `agent-cli impact` needs them from a terminal).
        progress.report({ message: "Running Change Impact Analysis (calls the LLM)…" });
        const detectionFlag = detectionMode ? ` --detection-mode ${detectionMode}` : "";
        await execAsync(
          `${agentCliCommand} impact --local --repo-path ${quote(repoRoot)} --output ${quote(reportPath)}${detectionFlag}`,
          repoRoot
        );
        const reportMarkdown = fs.readFileSync(reportPath, "utf-8");
        showReportWebview(reportMarkdown);
      } catch (err: any) {
        vscode.window.showErrorMessage(
          `Agent Platform: Change Impact Analysis failed — ${err.message ?? err}`
        );
      } finally {
        try {
          fs.rmSync(tmpDir, { recursive: true, force: true });
        } catch {
          // best-effort cleanup — a leftover temp dir isn't worth failing the command over
        }
      }
    }
  );
}

export function activate(context: vscode.ExtensionContext) {
  context.subscriptions.push(
    vscode.window.onDidChangeVisibleTextEditors((editors) => {
      for (const editor of editors) applyToEditor(editor);
    })
  );

  context.subscriptions.push(
    vscode.commands.registerCommand("agentPlatform.clearDecorations", () => {
      if (currentDecorationType) {
        currentDecorationType.dispose();
        currentDecorationType = undefined;
      }
      pendingDecorations = new Map();
    })
  );

  context.subscriptions.push(
    vscode.commands.registerCommand("agentPlatform.runChangeImpact", runChangeImpact)
  );

  // Shared-platform session (spec 07 task 01) — additive; on-demand check above is unaffected
  // whether or not the user ever signs in.
  const session = new PlatformSession(context);
  context.subscriptions.push(session);
  context.subscriptions.push(
    vscode.commands.registerCommand("agentPlatform.signIn", () => session.signIn())
  );
  context.subscriptions.push(
    vscode.commands.registerCommand("agentPlatform.signOut", () => session.signOut())
  );

  // Webview inbox (spec 07 task 02) — the status-bar item's click target, wired here since task
  // 01 left it as command: undefined pending this panel's existence.
  const inboxPanel = new InboxPanel(
    () => session.getClient(),
    () => resolveRepoRoot(getConfig().repoPath),
    () => session.refreshCount(),
    () => session.getOrgId(),
    () => session.getApiBaseUrl()
  );
  context.subscriptions.push(inboxPanel);
  context.subscriptions.push(
    vscode.commands.registerCommand("agentPlatform.openInbox", () => inboxPanel.show())
  );

  // Web -> IDE deep link (spec 07 task 03 step 7): vscode://agent-platform.
  // agent-platform-change-impact/openRun?runId=<id>, matching package.json's publisher/name.
  context.subscriptions.push(
    vscode.window.registerUriHandler({
      handleUri: async (uri: vscode.Uri) => {
        if (uri.path !== "/openRun") return;
        const runId = new URLSearchParams(uri.query).get("runId");
        if (!runId) return;

        const client = await session.getClient();
        if (!client) {
          vscode.window.showErrorMessage("Agent Platform: sign in to open this run's finding.");
          return;
        }
        const repoRoot = resolveRepoRoot(getConfig().repoPath);
        if (!repoRoot) {
          vscode.window.showErrorMessage("Agent Platform: no workspace folder open to open this run's finding in.");
          return;
        }
        try {
          const { context: contextData } = await client.getRunContext(runId);
          if (!contextData || !(await openFirstChangedLocation(repoRoot, contextData))) {
            vscode.window.showInformationMessage("Agent Platform: this run has no diff to jump to.");
          }
        } catch (err: any) {
          vscode.window.showErrorMessage(`Agent Platform: could not open run — ${err.message ?? err}`);
        }
      },
    })
  );

  void session.restore();
}

export function deactivate() {
  if (currentDecorationType) {
    currentDecorationType.dispose();
  }
}
