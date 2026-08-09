import * as vscode from "vscode";
import * as path from "path";
import { GraphStore } from "../graph/store";
import { QueryService } from "../bridge/queryService";
import { IdeSessionIngester, SessionState } from "../ingestion/ideSessionIngester";
import { Node } from "../graph/types";

/**
 * Session-aware sidebar. A TreeView that re-queries the graph anchored at the
 * active editor file and surfaces callers, callees, related docs, recent
 * commits, build events, and other open files in the current session.
 */
export class SessionSidebar implements vscode.Disposable {
  private tree: vscode.TreeView<SideNode>;
  private provider: SideTreeProvider;
  private subs: vscode.Disposable[] = [];

  constructor(
    private store: GraphStore,
    private query: QueryService,
    private session: IdeSessionIngester
  ) {
    this.provider = new SideTreeProvider(store, query, session);
    this.tree = vscode.window.createTreeView("codebaseKg.sessionSidebar", {
      treeDataProvider: this.provider,
      showCollapseAll: false,
    });

    this.subs.push(this.tree);
    this.subs.push(
      vscode.window.onDidChangeActiveTextEditor(() => this.provider.refresh()),
      vscode.workspace.onDidSaveTextDocument(() => this.provider.refresh()),
      vscode.languages.onDidChangeDiagnostics(() => this.provider.refresh())
    );
  }

  dispose(): void {
    for (const s of this.subs) s.dispose();
    this.subs = [];
  }
}

class SideTreeProvider implements vscode.TreeDataProvider<SideNode> {
  private emitter = new vscode.EventEmitter<SideNode | undefined | void>();
  readonly onDidChangeTreeData = this.emitter.event;

  constructor(
    private store: GraphStore,
    private query: QueryService,
    private session: IdeSessionIngester
  ) {}

  refresh(): void {
    this.emitter.fire();
  }

  getTreeItem(element: SideNode): vscode.TreeItem {
    return element;
  }

  getChildren(element?: SideNode): vscode.ProviderResult<SideNode[]> {
    if (!element) {
      return this.rootChildren();
    }
    return element.children ?? [];
  }

  private rootChildren(): SideNode[] {
    const state = this.session.getSession();
    const activePath = state.activeFilePath;
    const fileNode = activePath ? this.store.fileNodeForPath(activePath) : undefined;

    const out: SideNode[] = [];

    if (!fileNode) {
      out.push(
        new SideNode(
          "No graph node for active file",
          vscode.TreeItemCollapsibleState.None,
          "muted",
          "Save the file to ingest it."
        )
      );
      return out;
    }

    out.push(this.section("Active file", [this.node(fileNode)]));

    const callers = this.callers(fileNode);
    out.push(this.section(`Callers / dependents (${callers.length})`, callers));

    const callees = this.callees(fileNode);
    out.push(this.section(`Outbound dependencies (${callees.length})`, callees));

    const docs = this.relatedDocs(fileNode);
    out.push(this.section(`Related docs (${docs.length})`, docs));

    const commits = this.commits(fileNode);
    out.push(this.section(`Recent commits (${commits.length})`, commits));

    const builds = this.buildEvents(fileNode);
    out.push(this.section(`Build failures (${builds.length})`, builds));

    const apis = this.apiInterfaces(fileNode);
    out.push(this.section(`API interfaces (${apis.length})`, apis));

    const open = this.openSessionFiles(state);
    out.push(this.section(`Session open files (${open.length})`, open));

    return out;
  }

  private section(label: string, children: SideNode[]): SideNode {
    const state = children.length
      ? vscode.TreeItemCollapsibleState.Expanded
      : vscode.TreeItemCollapsibleState.None;
    const node = new SideNode(label, state, "section");
    node.children = children.length ? children : [this.muted("none")];
    return node;
  }

  private node(n: Node): SideNode {
    const rel = (n.properties.relPath as string) || (n.properties.path as string) || "";
    const item = new SideNode(`${n.type}: ${n.label}`, vscode.TreeItemCollapsibleState.None, "leaf", rel);
    if (n.properties.path) {
      item.resourceUri = vscode.Uri.file(n.properties.path as string);
      item.command = {
        command: "vscode.open",
        title: "Open",
        arguments: [vscode.Uri.file(n.properties.path as string)],
      };
    }
    return item;
  }

  private muted(text: string): SideNode {
    return new SideNode(text, vscode.TreeItemCollapsibleState.None, "muted");
  }

  private callers(fileNode: Node): SideNode[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    for (const e of this.store.inEdges(fileNode.id, "IMPORTS")) {
      if (seen.has(e.source)) continue;
      seen.add(e.source);
      const n = this.store.getNode(e.source);
      if (n) out.push(n);
    }
    return out.map((n) => this.node(n));
  }

  private callees(fileNode: Node): SideNode[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    for (const e of this.store.outEdges(fileNode.id, "IMPORTS")) {
      if (seen.has(e.target)) continue;
      seen.add(e.target);
      const n = this.store.getNode(e.target);
      if (n) out.push(n);
    }
    return out.map((n) => this.node(n));
  }

  private relatedDocs(fileNode: Node): SideNode[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    for (const e of this.store.inEdges(fileNode.id, "DOCUMENTS")) {
      if (seen.has(e.source)) continue;
      seen.add(e.source);
      const n = this.store.getNode(e.source);
      if (n) out.push(n);
    }
    return out.map((n) => this.node(n));
  }

  private commits(fileNode: Node): SideNode[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    for (const e of this.store.outEdges(fileNode.id, "MODIFIED_BY")) {
      const c = this.store.getNode(e.target);
      if (c && c.type === "Commit" && !seen.has(c.id)) {
        seen.add(c.id);
        out.push(c);
      }
    }
    out.sort((a, b) => ((a.properties.date as string) < (b.properties.date as string) ? 1 : -1));
    return out.slice(0, 10).map((c) => {
      const item = new SideNode(
        `${c.label} — ${(c.properties.message as string) || ""}`,
        vscode.TreeItemCollapsibleState.None,
        "leaf",
        `${c.properties.author} · ${c.properties.date}`
      );
      item.tooltip = `${c.properties.hash}\n${c.properties.message}\n${c.properties.author} · ${c.properties.date}`;
      return item;
    });
  }

  private buildEvents(fileNode: Node): SideNode[] {
    const out: Node[] = [];
    for (const e of this.store.inEdges(fileNode.id, "BROKE_IN")) {
      const n = this.store.getNode(e.source);
      if (n) out.push(n);
    }
    return out.map((b) =>
      new SideNode(
        `${b.label}: ${b.properties.message as string}`,
        vscode.TreeItemCollapsibleState.None,
        "leaf",
        `line ${(b.properties.line as number) + 1}`
      )
    );
  }

  private apiInterfaces(fileNode: Node): SideNode[] {
    const out: Node[] = [];
    const seen = new Set<string>();
    const collect = (edges: { target: string }[], verb: string) => {
      for (const e of edges) {
        if (seen.has(e.target)) continue;
        seen.add(e.target);
        const n = this.store.getNode(e.target);
        if (n) out.push({ ...n, label: `${verb} ${n.label}` } as Node);
      }
    };
    collect(this.store.outEdges(fileNode.id, "EXPOSES_API").map((e) => ({ target: e.target })), "exposes");
    // functions inside the file may carry CALLS_API/EXPOSES_API edges
    for (const e of this.store.outEdges(fileNode.id, "DEFINES")) {
      const fn = this.store.getNode(e.target);
      if (!fn) continue;
      collect(this.store.outEdges(fn.id, "EXPOSES_API").map((x) => ({ target: x.target })), "exposes");
      collect(this.store.outEdges(fn.id, "CALLS_API").map((x) => ({ target: x.target })), "calls");
    }
    return out.map((n) => this.node(n));
  }

  private openSessionFiles(state: SessionState): SideNode[] {
    return state.openFiles.map((f) => {
      const rel = path.basename(f.path);
      const item = new SideNode(
        rel + (f.active ? " (active)" : ""),
        vscode.TreeItemCollapsibleState.None,
        "leaf",
        f.cursorLine !== undefined ? `L${f.cursorLine + 1}` : ""
      );
      item.resourceUri = vscode.Uri.file(f.path);
      item.command = { command: "vscode.open", title: "Open", arguments: [vscode.Uri.file(f.path)] };
      return item;
    });
  }
}

class SideNode extends vscode.TreeItem {
  children?: SideNode[];

  constructor(
    label: string,
    collapsibleState: vscode.TreeItemCollapsibleState,
    context: string,
    description?: string
  ) {
    super(label, collapsibleState);
    this.contextValue = context;
    if (description) {
      this.description = description;
    }
  }
}
