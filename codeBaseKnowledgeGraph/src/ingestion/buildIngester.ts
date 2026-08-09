import * as vscode from "vscode";
import { GraphStore } from "../graph/store";
import { Edge, nodeId } from "../graph/types";

/**
 * Build output ingester. Uses VS Code's Diagnostics API as the source of build
 * failures (native, free, file+line). Reconciles BuildEvent nodes on every
 * diagnostics change: errors become BuildEvent nodes with BROKE_IN edges to
 * the file; resolved errors are removed.
 */
export class BuildIngester {
  private diagSub: vscode.Disposable | undefined;

  constructor(private store: GraphStore) {}

  start(): void {
    this.diagSub = vscode.languages.onDidChangeDiagnostics((e) => {
      for (const uri of e.uris) {
        this.reconcileUri(uri);
      }
    });
  }

  /** Force a full reconcile across all currently-known diagnostics. */
  reconcileAll(): void {
    const all = vscode.languages.getDiagnostics();
    for (const [uri] of all) {
      this.reconcileUri(uri);
    }
  }

  private reconcileUri(uri: vscode.Uri): void {
    const absPath = uri.fsPath;
    const fileId = nodeId("File", absPath);

    // remove existing BuildEvent nodes for this file
    this.removeBuildEventsForFile(fileId);

    const diags = vscode.languages.getDiagnostics(uri);
    const errors = diags.filter(
      (d) => d.severity === vscode.DiagnosticSeverity.Error
    );
    if (!errors.length) {
      this.store.save();
      return;
    }

    // ensure file node exists
    if (!this.store.getNode(fileId)) {
      this.store.upsertNode({
        id: fileId,
        type: "File",
        label: absPath.split(/[\\/]/).pop() || absPath,
        properties: { path: absPath },
      });
      this.store.linkFileToRepository(fileId);
    }

    for (const err of errors) {
      const key = `${absPath}#${err.range.start.line}#${err.message}`;
      const eventId = nodeId("BuildEvent", key);
      this.store.upsertNode({
        id: eventId,
        type: "BuildEvent",
        label: `error@${err.range.start.line + 1}`,
        properties: {
          path: absPath,
          line: err.range.start.line,
          message: err.message,
          severity: "error",
          source: err.source,
        },
      });
      const edge: Edge = {
        id: `BROKE_IN:${eventId}->${fileId}`,
        type: "BROKE_IN",
        source: eventId,
        target: fileId,
      };
      this.store.upsertEdge(edge);
    }
    this.store.save();
  }

  private removeBuildEventsForFile(fileId: string): void {
    const inEdges = this.store.inEdges(fileId, "BROKE_IN");
    for (const e of inEdges) {
      // e.source is the BuildEvent node
      this.removeNodeAndEdges(e.source);
    }
  }

  private removeNodeAndEdges(id: string): void {
    this.store.removeNode(id);
  }

  dispose(): void {
    this.diagSub?.dispose();
  }
}
