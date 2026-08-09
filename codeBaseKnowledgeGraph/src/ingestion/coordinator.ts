import * as vscode from "vscode";
import { SymbolIngester } from "./symbolIngester";
import { DocumentIngester } from "./documentIngester";
import { ContractIngester } from "./contractIngester";

/**
 * Coordinates ingestion on save. Routes TS/JS files to the SymbolIngester,
 * markdown files to the DocumentIngester, and contract spec files + (after
 * symbol ingestion) code files to the ContractIngester.
 */
export class IngestionCoordinator {
  private symbolIngester: SymbolIngester;
  private documentIngester: DocumentIngester;
  private contractIngester: ContractIngester;
  private saveSub: vscode.Disposable | undefined;

  constructor(
    symbolIngester: SymbolIngester,
    documentIngester: DocumentIngester,
    contractIngester: ContractIngester
  ) {
    this.symbolIngester = symbolIngester;
    this.documentIngester = documentIngester;
    this.contractIngester = contractIngester;
  }

  start(): void {
    this.saveSub = vscode.workspace.onDidSaveTextDocument((doc) => {
      if (this.isCode(doc)) {
        this.symbolIngester.ingestFile(doc.uri).then(
          () => this.contractIngester.scanCodeFile(doc.uri).then(() => {}, () => {}),
          (err) => vscode.window.showErrorMessage(`KG ingest failed: ${err}`)
        );
      } else if (this.isMarkdown(doc)) {
        this.documentIngester.ingestFile(doc.uri).then(
          () => {},
          (err) => vscode.window.showErrorMessage(`KG doc ingest failed: ${err}`)
        );
      } else if (this.isSpec(doc)) {
        this.contractIngester.ingestSpecFile(doc.uri.fsPath);
      }
    });
  }

  async ingestActiveEditor(): Promise<void> {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
      vscode.window.showWarningMessage("No file open.");
      return;
    }
    if (this.isCode(editor.document)) {
      await this.symbolIngester.ingestFile(editor.document.uri);
      await this.contractIngester.scanCodeFile(editor.document.uri);
    } else if (this.isMarkdown(editor.document)) {
      await this.documentIngester.ingestFile(editor.document.uri);
    } else if (this.isSpec(editor.document)) {
      this.contractIngester.ingestSpecFile(editor.document.uri.fsPath);
    } else {
      vscode.window.showWarningMessage("No supported TS/JS/MD/spec file open.");
    }
  }

  private isCode(doc: vscode.TextDocument): boolean {
    return (
      doc.languageId === "typescript" ||
      doc.languageId === "javascript" ||
      doc.languageId === "typescriptreact" ||
      doc.languageId === "javascriptreact"
    );
  }

  private isMarkdown(doc: vscode.TextDocument): boolean {
    return doc.languageId === "markdown";
  }

  private isSpec(doc: vscode.TextDocument): boolean {
    const p = doc.uri.fsPath.toLowerCase();
    return (
      p.endsWith(".proto") ||
      /openapi.*\.(json|ya?ml)$/.test(p) ||
      /swagger.*\.(json|ya?ml)$/.test(p) ||
      p.endsWith(".openapi.json") ||
      p.endsWith(".openapi.yaml") ||
      p.endsWith(".openapi.yml") ||
      p.endsWith(".swagger.json") ||
      p.endsWith(".swagger.yaml") ||
      p.endsWith(".swagger.yml")
    );
  }

  dispose(): void {
    this.saveSub?.dispose();
  }
}
