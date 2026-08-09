import * as vscode from "vscode";

/**
 * IDE context ingester. Tracks the active editor, open files, and cursor
 * position IN MEMORY ONLY — never written to graph.json (keeps the persistent
 * graph clean of ephemeral state). Consumers (sidebar in Phase 2) read via
 * `getSession()`.
 */
export interface SessionFileEntry {
  path: string;
  active: boolean;
  cursorLine?: number;
  cursorColumn?: number;
}

export interface SessionState {
  activeFilePath?: string;
  openFiles: SessionFileEntry[];
  lastEditPath?: string;
  lastEditAt?: number;
}

export class IdeSessionIngester {
  private state: SessionState = { openFiles: [] };
  private subs: vscode.Disposable[] = [];

  start(): void {
    this.subs.push(
      vscode.window.onDidChangeActiveTextEditor((e) => this.onActiveEditor(e)),
      vscode.workspace.onDidOpenTextDocument((d) => this.onOpenDoc(d)),
      vscode.workspace.onDidCloseTextDocument((d) => this.onCloseDoc(d)),
      vscode.window.onDidChangeTextEditorSelection((e) => this.onSelection(e)),
      vscode.workspace.onDidChangeTextDocument((e) => this.onEdit(e))
    );
    this.onActiveEditor(vscode.window.activeTextEditor);
    for (const doc of vscode.workspace.textDocuments) {
      this.onOpenDoc(doc);
    }
  }

  getSession(): SessionState {
    return this.state;
  }

  private onActiveEditor(editor: vscode.TextEditor | undefined): void {
    this.state.openFiles = this.state.openFiles.map((f) => ({ ...f, active: false }));
    if (editor && editor.document.uri.scheme === "file") {
      const path = editor.document.uri.fsPath;
      this.state.activeFilePath = path;
      const existing = this.state.openFiles.find((f) => f.path === path);
      if (existing) {
        existing.active = true;
        existing.cursorLine = editor.selection.active.line;
        existing.cursorColumn = editor.selection.active.character;
      } else {
        this.state.openFiles.push({
          path,
          active: true,
          cursorLine: editor.selection.active.line,
          cursorColumn: editor.selection.active.character,
        });
      }
    } else {
      this.state.activeFilePath = undefined;
    }
  }

  private onOpenDoc(doc: vscode.TextDocument): void {
    if (doc.uri.scheme !== "file") {
      return;
    }
    const path = doc.uri.fsPath;
    if (!this.state.openFiles.find((f) => f.path === path)) {
      this.state.openFiles.push({ path, active: false });
    }
  }

  private onCloseDoc(doc: vscode.TextDocument): void {
    if (doc.uri.scheme !== "file") {
      return;
    }
    const path = doc.uri.fsPath;
    this.state.openFiles = this.state.openFiles.filter((f) => f.path !== path);
    if (this.state.activeFilePath === path) {
      this.state.activeFilePath = undefined;
    }
  }

  private onSelection(e: vscode.TextEditorSelectionChangeEvent): void {
    if (e.textEditor.document.uri.scheme !== "file") {
      return;
    }
    const path = e.textEditor.document.uri.fsPath;
    const entry = this.state.openFiles.find((f) => f.path === path);
    if (entry) {
      entry.cursorLine = e.selections[0]?.active.line;
      entry.cursorColumn = e.selections[0]?.active.character;
    }
  }

  private onEdit(e: vscode.TextDocumentChangeEvent): void {
    if (e.document.uri.scheme !== "file") {
      return;
    }
    this.state.lastEditPath = e.document.uri.fsPath;
    this.state.lastEditAt = Date.now();
  }

  dispose(): void {
    for (const s of this.subs) {
      s.dispose();
    }
    this.subs = [];
  }
}
