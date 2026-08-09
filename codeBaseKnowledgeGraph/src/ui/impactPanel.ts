import * as vscode from "vscode";
import * as path from "path";
import { GraphStore } from "../graph/store";
import { QueryService } from "../bridge/queryService";
import { Node } from "../graph/types";


/**
 * Impact preview panel. Renders a pre-change risk summary for the symbol or
 * file under the cursor: inbound callers, related docs, git signals (commit
 * count + bug-fix ratio from classified commits), and build failures.
 *
 * Single-instance webview per extension.
 */
export class ImpactPanel {
  private static panel: vscode.WebviewPanel | undefined;

  static createOrShow(store: GraphStore, query: QueryService): void {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
      vscode.window.showWarningMessage("Open a file to preview its impact.");
      return;
    }

    const absPath = editor.document.uri.fsPath;
    const symbol = query.symbolAt(absPath, editor.selection.active.line);
    const anchor = symbol ?? store.fileNodeForPath(absPath);
    if (!anchor) {
      vscode.window.showInformationMessage("Knowledge Graph: no node for this file. Save it first to ingest.");
      return;
    }

    const column = vscode.ViewColumn.Beside;
    if (ImpactPanel.panel) {
      ImpactPanel.panel.reveal(column, true);
    } else {
      ImpactPanel.panel = vscode.window.createWebviewPanel(
        "codebaseKgImpact",
        "Impact Preview",
        column,
        { enableScripts: false }
      );
      ImpactPanel.panel.onDidDispose(() => (ImpactPanel.panel = undefined));
    }
    ImpactPanel.panel.webview.html = ImpactPanel.render(anchor, store, query);
  }

  private static render(anchor: Node, store: GraphStore, query: QueryService): string {
    const callers = ImpactPanel.callers(anchor, store);
    const callees = ImpactPanel.callees(anchor, store);
    const docs = ImpactPanel.relatedDocs(anchor, store);
    const commits = ImpactPanel.commits(anchor, store);
    const builds = ImpactPanel.buildEvents(anchor, store);
    const apisExposed = store.outEdges(anchor.id, "EXPOSES_API");
    const apisCalled = store.outEdges(anchor.id, "CALLS_API");

    const esc = (s: string) =>
      s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

    const commitRows = commits
      .slice(0, 8)
      .map(
        (c) =>
          `<tr><td><code>${esc(c.hash)}</code></td><td>${esc(c.message)}</td><td>${esc(c.author)}</td><td>${esc(c.date)}</td><td>${esc(c.classification)}</td></tr>`
      )
      .join("");

    const bugFixes = commits.filter((c) => c.classification === "bug-fix").length;
    const risk =
      commits.length >= 8 && bugFixes / Math.max(commits.length, 1) >= 0.5
        ? '<span class="high">high</span>'
        : commits.length >= 4
        ? '<span class="med">medium</span>'
        : '<span class="low">low</span>';

    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  body { font-family: var(--vscode-font-family, sans-serif); color: var(--vscode-foreground, #333); padding: 14px; }
  h1 { font-size: 16px; margin: 0 0 4px; }
  h2 { font-size: 13px; margin: 18px 0 6px; border-bottom: 1px solid var(--vscode-panel-border, #ccc); padding-bottom: 3px; }
  .anchor { color: var(--vscode-descriptionForeground, #666); font-size: 12px; }
  ul { margin: 4px 0; padding-left: 18px; }
  li { margin: 2px 0; font-size: 12px; }
  table { border-collapse: collapse; width: 100%; font-size: 12px; }
  td, th { text-align: left; padding: 3px 6px; border-bottom: 1px solid var(--vscode-panel-border, #eee); }
  th { font-weight: 600; }
  code { background: var(--vscode-textCodeBlock-background, #eee); padding: 0 3px; border-radius: 3px; }
  .risk { font-weight: 600; }
  .high { color: #d1242f; } .med { color: #bf8700; } .low { color: #1a7f37; }
  .muted { color: var(--vscode-descriptionForeground, #888); }
</style>
</head>
<body>
  <h1>Impact Preview — ${esc(anchor.type)}: ${esc(anchor.label)}</h1>
  <div class="anchor">${esc((anchor.properties.path as string) || "")}</div>

  <h2>Summary</h2>
  <ul>
    <li>Inbound callers / dependents: <b>${callers.length}</b></li>
    <li>Outbound dependencies: <b>${callees.length}</b></li>
    <li>Related docs: <b>${docs.length}</b></li>
    <li>Commits touching this anchor: <b>${commits.length}</b> (${bugFixes} bug-fix)</li>
    <li>Build failures: <b>${builds.length}</b></li>
    <li>APIs exposed: <b>${apisExposed.length}</b> · APIs called: <b>${apisCalled.length}</b></li>
    <li>Change risk: <span class="risk">${risk}</span></li>
  </ul>

  <h2>Callers / dependents (${callers.length})</h2>
  ${ImpactPanel.list(callers, store)}

  <h2>Outbound dependencies (${callees.length})</h2>
  ${ImpactPanel.list(callees, store)}

  <h2>Related docs (${docs.length})</h2>
  ${ImpactPanel.list(docs, store)}

  <h2>API interfaces</h2>
  <ul>
    ${apisExposed.map((e) => `<li>exposes <code>${esc(store.getNode(e.target)?.label || "?")}</code></li>`).join("")}
    ${apisCalled.map((e) => `<li>calls <code>${esc(store.getNode(e.target)?.label || "?")}</code></li>`).join("")}
    ${apisExposed.length + apisCalled.length === 0 ? '<li class="muted">none</li>' : ""}
  </ul>

  <h2>Build failures (${builds.length})</h2>
  <ul>
    ${builds.map((b) => `<li>${esc(b.label)}: ${esc(b.properties.message as string)}</li>`).join("") || '<li class="muted">none</li>'}
  </ul>

  <h2>Recent commits (${commits.length})</h2>
  ${commits.length ? `<table><thead><tr><th>hash</th><th>message</th><th>author</th><th>date</th><th>type</th></tr></thead><tbody>${commitRows}</tbody></table>` : '<p class="muted">none</p>'}
</body>
</html>`;
  }

  private static list(nodes: Node[], store: GraphStore): string {
    if (!nodes.length) {
      return '<ul><li class="muted">none</li></ul>';
    }
    const items = nodes
      .map((n) => {
        const rel = n.properties.relPath
          ? n.properties.relPath
          : n.properties.path
          ? path.basename(n.properties.path as string)
          : "";
        return `<li>${n.type}: <code>${n.label}</code> <span class="muted">${rel}</span></li>`;
      })
      .join("");
    return `<ul>${items}</ul>`;
  }

  private static callers(anchor: Node, store: GraphStore): Node[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    // For a Function: dependents are represented via the owning file's IMPORTS.
    const fileNode = anchor.type === "File" ? anchor : this.owningFile(anchor, store);
    if (!fileNode) return out;
    for (const e of store.inEdges(fileNode.id, "IMPORTS")) {
      if (seen.has(e.source)) continue;
      seen.add(e.source);
      const n = store.getNode(e.source);
      if (n) out.push(n);
    }
    return out;
  }

  private static callees(anchor: Node, store: GraphStore): Node[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    for (const e of store.outEdges(anchor.id, "IMPORTS")) {
      if (seen.has(e.target)) continue;
      seen.add(e.target);
      const n = store.getNode(e.target);
      if (n) out.push(n);
    }
    if (anchor.type === "File") {
      for (const e of store.outEdges(anchor.id, "DEFINES")) {
        if (seen.has(e.target)) continue;
        seen.add(e.target);
        const n = store.getNode(e.target);
        if (n) out.push(n);
      }
    }
    return out;
  }

  private static relatedDocs(anchor: Node, store: GraphStore): Node[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    const fileNode = anchor.type === "File" ? anchor : this.owningFile(anchor, store);
    if (!fileNode) return out;
    for (const e of store.inEdges(fileNode.id, "DOCUMENTS")) {
      if (seen.has(e.source)) continue;
      seen.add(e.source);
      const n = store.getNode(e.source);
      if (n) out.push(n);
    }
    return out;
  }

  private static commits(anchor: Node, store: GraphStore): CommitRow[] {
    const fileNode = anchor.type === "File" ? anchor : this.owningFile(anchor, store);
    if (!fileNode) return [];
    const rows: CommitRow[] = [];
    const seen = new Set<string>();
    for (const e of store.outEdges(fileNode.id, "MODIFIED_BY")) {
      const c = store.getNode(e.target);
      if (c && c.type === "Commit" && !seen.has(c.id)) {
        seen.add(c.id);
        rows.push({
          hash: c.properties.hash as string,
          message: c.properties.message as string,
          author: c.properties.author as string,
          date: c.properties.date as string,
          classification: (c.properties.classification as string) || "unknown",
        });
      }
    }
    rows.sort((a, b) => (a.date < b.date ? 1 : -1));
    return rows;
  }

  private static buildEvents(anchor: Node, store: GraphStore): Node[] {
    const fileNode = anchor.type === "File" ? anchor : this.owningFile(anchor, store);
    if (!fileNode) return [];
    const out: Node[] = [];
    for (const e of store.inEdges(fileNode.id, "BROKE_IN")) {
      const n = store.getNode(e.source);
      if (n) out.push(n);
    }
    return out;
  }

  private static owningFile(symbol: Node, store: GraphStore): Node | undefined {
    const defines = store.inEdges(symbol.id, "DEFINES");
    if (!defines.length) return undefined;
    return store.getNode(defines[0].source);
  }
}

interface CommitRow {
  hash: string;
  message: string;
  author: string;
  date: string;
  classification: string;
}
