import * as vscode from "vscode";
import { QueryService } from "../bridge/queryService";
import { GraphStore } from "../graph/store";
import { Edge } from "../graph/types";

/**
 * Hover provider that surfaces graph facts for the symbol under the cursor:
 * node type/label, inbound edges (who defines/imports this),
 * and outbound edges (what it defines/imports/contains).
 */
export class GraphHoverProvider implements vscode.HoverProvider {
  constructor(private store: GraphStore, private query: QueryService) {}

  provideHover(
    document: vscode.TextDocument,
    position: vscode.Position,
    _token: vscode.CancellationToken
  ): vscode.ProviderResult<vscode.Hover> {
    const absPath = document.uri.fsPath;
    const node = this.query.symbolAt(absPath, position.line);
    if (!node) {
      return undefined;
    }

    const md = new vscode.MarkdownString();
    md.isTrusted = true;
    md.supportThemeIcons = true;

    md.appendMarkdown(`**Knowledge Graph**\n\n`);
    md.appendMarkdown(`- Node: \`${node.type}: ${node.label}\`\n`);

    const inEdges = this.query.inbound(node.id);
    const outEdges = this.query.outbound(node.id);

    this.appendEdges(md, "Defined / imported by", inEdges, node.id);
    this.appendEdges(md, "Defines / imports / contains", outEdges, node.id);

    const stats = this.store.stats();
    md.appendMarkdown(`\n---\n*graph: ${stats.nodes} nodes, ${stats.edges} edges*\n`);

    return new vscode.Hover(md);
  }

  private appendEdges(md: vscode.MarkdownString, header: string, edges: Edge[], hoveredId: string): void {
    md.appendMarkdown(`\n**${header}** (${edges.length}):\n`);
    if (!edges.length) {
      md.appendMarkdown(`- _none_\n`);
      return;
    }
    for (const e of edges) {
      const counterpartId = e.source === hoveredId ? e.target : e.source;
      const counterpart = this.store.getNode(counterpartId);
      md.appendMarkdown(`- \`${e.type}\` → ${counterpart ? `${counterpart.type}: ${counterpart.label}` : "?"}\n`);
    }
  }
}
