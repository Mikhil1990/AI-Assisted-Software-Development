import * as vscode from "vscode";
import { GraphStore } from "../graph/store";
import {
  buildOperationContext,
  ContextParams,
  Operation,
} from "../bridge/operationContext";
import type { LLMClient } from "../bridge/llmClient";
import { IdeSessionIngester } from "../ingestion/ideSessionIngester";

/**
 * SDLC Context panel. Builds an operation-aware context block from the graph
 * and displays it with a Copy button so the user can paste it into a coding
 * tool's chat (Cursor/Copilot/Claude Code). Single-instance webview.
 *
 * The operation is chosen via quick-pick; the anchor is resolved from the
 * active editor (tech-spec/plan-task), a Feature quick-pick (feature-doc/pbi),
 * or the last commit's files (update-docs).
 */
export class ContextPanel {
  private static panel: vscode.WebviewPanel | undefined;

  static async createOrShow(
    store: GraphStore,
    llm: LLMClient,
    session: IdeSessionIngester
  ): Promise<void> {
    const op = await vscode.window.showQuickPick(
      [
        { label: "Feature Document", op: "feature-doc" as Operation, detail: "Feature/work-item → implementation evidence" },
        { label: "PBI (New)", op: "pbi" as Operation, detail: "Area → existing work items, hotspots, API surfaces" },
        { label: "Technical Specification", op: "tech-spec" as Operation, detail: "Active file/API → dependents, contracts, cross-repo callers" },
        { label: "Plan Task", op: "plan-task" as Operation, detail: "Active file/API → blast radius, risk, work items" },
        { label: "Update Docs (after impl)", op: "update-docs" as Operation, detail: "Changed files → docs/features/APIs to update" },
      ],
      { placeHolder: "Select the SDLC operation to build context for" }
    );
    if (!op) return;

    const params = await resolveParams(store, session, op.op);
    const body = await buildOperationContext(store, llm, op.op, params);

    const column = vscode.ViewColumn.Beside;
    if (ContextPanel.panel) {
      ContextPanel.panel.reveal(column, true);
    } else {
      ContextPanel.panel = vscode.window.createWebviewPanel(
        "codebaseKgContext",
        `Context: ${op.label}`,
        column,
        { enableScripts: true }
      );
      ContextPanel.panel.onDidDispose(() => (ContextPanel.panel = undefined));
    }
    ContextPanel.panel.webview.html = ContextPanel.render(op.label, body);
  }

  private static render(title: string, body: string): string {
    const esc = (s: string) =>
      s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  body { font-family: var(--vscode-font-family, monospace); padding: 12px; color: var(--vscode-foreground); }
  .bar { position: sticky; top: 0; background: var(--vscode-editor-background); padding: 4px 0 8px; border-bottom: 1px solid var(--vscode-panel-border, #333); margin-bottom: 8px; }
  button { background: var(--vscode-button-background); color: var(--vscode-button-foreground); border: none; padding: 6px 14px; border-radius: 3px; cursor: pointer; font: inherit; }
  button:hover { background: var(--vscode-button-hoverBackground); }
  pre { white-space: pre-wrap; word-break: break-word; font-size: 12px; line-height: 1.5; }
  .ok { color: #1a7f37; margin-left: 10px; }
</style>
</head>
<body>
  <div class="bar">
    <button id="copy">Copy to clipboard</button>
    <span id="msg" class="ok" style="display:none">Copied</span>
  </div>
  <pre id="ctx">${esc(body)}</pre>
  <script>
    const vscode = acquireVsCodeApi();
    document.getElementById('copy').addEventListener('click', async () => {
      const text = document.getElementById('ctx').textContent || '';
      await navigator.clipboard.writeText(text);
      const msg = document.getElementById('msg');
      msg.style.display = 'inline';
      setTimeout(() => { msg.style.display = 'none'; }, 1800);
    });
  </script>
</body>
</html>`;
  }
}

async function resolveParams(
  store: GraphStore,
  session: IdeSessionIngester,
  op: Operation
): Promise<ContextParams> {
  const editor = vscode.window.activeTextEditor;

  if (op === "feature-doc" || op === "pbi") {
    const features = store.nodesByType("Feature");
    const mode = await vscode.window.showQuickPick(
      [
        { label: "Pick a work item", value: "pick" },
        { label: "Describe it (type a query)", value: "query" },
      ],
      { placeHolder: `How should we anchor "${op}"?` }
    );
    if (mode?.value === "query") {
      const q = await vscode.window.showInputBox({
        prompt: "Describe the feature / PBI in a sentence",
        placeHolder: "e.g. password reset for user auth",
      });
      return { query: q };
    }
    if (!features.length) {
      const ref = await vscode.window.showInputBox({
        prompt: "Work-item ref (e.g. ADO-123)",
        placeHolder: "ADO-123",
      });
      return { anchor: ref };
    }
    const picked = await vscode.window.showQuickPick(
      features
        .map((f) => ({
          label: f.label,
          description: String(f.properties.ref),
          detail: `${f.properties.workItemType ?? ""} / ${f.properties.state ?? ""} / ${f.properties.areaPath ?? ""}`,
          ref: String(f.properties.ref),
        }))
        .sort((a, b) => a.label.localeCompare(b.label)),
      { placeHolder: `Select the work item to anchor "${op}"` }
    );
    return { anchor: picked?.ref };
  }

  if (op === "update-docs") {
    // default: last commit's files; offer active session files as an option
    const choice = await vscode.window.showQuickPick(
      [
        { label: "Last commit's files", value: "last-commit" },
        { label: "Current session open files", value: "session" },
      ],
      { placeHolder: "Which changed files should we check for doc updates?" }
    );
    if (choice?.value === "session") {
      return { files: session.getSession().openFiles.map((f) => f.path).join(",") };
    }
    return {}; // last-commit default handled in builder
  }

  // tech-spec / plan-task: use active editor; optionally an API
  const apis = store.nodesByType("APIInterface");
  if (apis.length) {
    const useApi = await vscode.window.showQuickPick(
      [
        { label: "Active file / symbol", value: "file" },
        ...apis.slice(0, 50).map((a) => ({ label: `API: ${a.label}`, value: `api:${a.label}` })),
      ],
      { placeHolder: "Anchor for tech-spec / plan-task" }
    );
    if (useApi?.value.startsWith("api:")) {
      return { api: useApi.value.slice(4) };
    }
  }
  if (editor) {
    return { anchor: editor.document.uri.fsPath, line: editor.selection.active.line };
  }
  return {};
}
