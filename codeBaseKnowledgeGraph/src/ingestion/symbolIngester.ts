import * as vscode from "vscode";
import * as path from "path";
import { GraphStore } from "../graph/store";
import { Edge, Node, nodeId } from "../graph/types";

/**
 * Ingester for a single TS/JS file.
 *
 * Uses VS Code's built-in document symbol provider (executeDocumentSymbolProvider)
 * for File/Class/Function nodes — no tree-sitter dependency. Imports are parsed
 * with a regex since the symbol API does not expose them.
 */
export class SymbolIngester {
  constructor(private store: GraphStore, private workspaceRoot: string) {}

  async ingestFile(uri: vscode.Uri): Promise<void> {
    const absPath = uri.fsPath;
    const relPath = this.relPath(absPath);

    // remove previous graph for this file
    this.store.removeFile(absPath);

    const symbols = await this.getDocumentSymbols(uri);
    if (!symbols) {
      return;
    }

    // File node
    const fileNode: Node = {
      id: nodeId("File", absPath),
      type: "File",
      label: path.basename(absPath),
      properties: { path: absPath, relPath, language: this.langFor(uri) },
    };
    this.store.upsertNode(fileNode);
    this.store.linkFileToRepository(fileNode.id);

    // Symbol nodes
    for (const sym of symbols) {
      this.ingestSymbol(sym, fileNode);
    }

    // Imports (regex over file text)
    const doc = await vscode.workspace.openTextDocument(uri);
    this.ingestImports(doc.getText(), fileNode);

    this.store.save();
  }

  private async getDocumentSymbols(
    uri: vscode.Uri
  ): Promise<vscode.DocumentSymbol[] | undefined> {
    try {
      const result = await vscode.commands.executeCommand<vscode.DocumentSymbol[]>(
        "vscode.executeDocumentSymbolProvider",
        uri
      );
      return result;
    } catch {
      return undefined;
    }
  }

  private ingestSymbol(
    sym: vscode.DocumentSymbol,
    parent: Node
  ): void {
    const type = this.symbolNodeType(sym);
    if (!type) {
      // still recurse into children for nested symbols
      for (const child of sym.children) {
        this.ingestSymbol(child, parent);
      }
      return;
    }

    const key = `${parent.properties.path}#${sym.name}#${sym.range.start.line}`;
    const node: Node = {
      id: nodeId(type, key),
      type,
      label: sym.name,
      properties: {
        path: parent.properties.path,
        startLine: sym.range.start.line,
        endLine: sym.range.end.line,
        kind: vscode.SymbolKind[sym.kind],
      },
    };
    this.store.upsertNode(node);

    const definesEdge: Edge = {
      id: `DEFINES:${parent.id}->${node.id}`,
      type: "DEFINES",
      source: parent.id,
      target: node.id,
    };
    this.store.upsertEdge(definesEdge);

    const containsEdge: Edge = {
      id: `CONTAINS:${parent.id}->${node.id}`,
      type: "CONTAINS",
      source: parent.id,
      target: node.id,
    };
    this.store.upsertEdge(containsEdge);

    for (const child of sym.children) {
      this.ingestSymbol(child, node);
    }
  }

  private symbolNodeType(sym: vscode.DocumentSymbol): Node["type"] | undefined {
    switch (sym.kind) {
      case vscode.SymbolKind.Class:
      case vscode.SymbolKind.Interface:
        return "Class";
      case vscode.SymbolKind.Function:
      case vscode.SymbolKind.Method:
      case vscode.SymbolKind.Constructor:
        return "Function";
      case vscode.SymbolKind.Variable:
      case vscode.SymbolKind.Constant:
        return "Variable";
      default:
        return undefined;
    }
  }

  private ingestImports(text: string, fileNode: Node): void {
    // matches: import ... from '...';  import '...';  require('...')
    const importRe =
      /(?:import\s+[^;]*?\s+from\s+|import\s+|require\s*\(\s*)['"]([^'"]+)['"]/g;
    let match: RegExpExecArray | null;
    const seen = new Set<string>();
    while ((match = importRe.exec(text)) !== null) {
      const specifier = match[1];
      if (seen.has(specifier)) {
        continue;
      }
      seen.add(specifier);
      const resolved = this.resolveImport(specifier, fileNode);
      if (!resolved) {
        continue;
      }
      const targetFileId = nodeId("File", resolved);
      // create a stub target file node only if it does not already exist
      if (!this.store.getNode(targetFileId)) {
        this.store.upsertNode({
          id: targetFileId,
          type: "File",
          label: path.basename(resolved),
          properties: { path: resolved, relPath: this.relPath(resolved) },
        });
        this.store.linkFileToRepository(targetFileId);
      }
      const edge: Edge = {
        id: `IMPORTS:${fileNode.id}->${targetFileId}`,
        type: "IMPORTS",
        source: fileNode.id,
        target: targetFileId,
      };
      this.store.upsertEdge(edge);
    }
  }

  private resolveImport(specifier: string, fileNode: Node): string | undefined {
    if (specifier.startsWith(".")) {
      const base = path.resolve(path.dirname(fileNode.properties.path as string), specifier);
      return this.resolveWithExtensions(base);
    }
    // bare imports (node_modules) — out of scope for MVP slice
    return undefined;
  }

  private resolveWithExtensions(p: string): string | undefined {
    const exts = [".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.js"];
    for (const ext of exts) {
      const candidate = p.endsWith(ext) ? p : p + ext;
      try {
        const fs = require("fs");
        if (fs.existsSync(candidate)) {
          return candidate;
        }
      } catch {
        // ignore
      }
    }
    return undefined;
  }

  private langFor(uri: vscode.Uri): string {
    const ext = path.extname(uri.fsPath).slice(1);
    return ext || "unknown";
  }

  private relPath(absPath: string): string {
    return path.relative(this.workspaceRoot, absPath) || absPath;
  }
}
