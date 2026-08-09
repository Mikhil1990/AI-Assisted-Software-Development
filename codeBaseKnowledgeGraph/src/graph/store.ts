import * as fs from "fs";
import * as path from "path";
import { Edge, EdgeType, GraphData, Node, NodeType, nodeId } from "./types";

/**
 * JSON-backed graph store. One file: .vscode/kg/graph.json.
 * In-memory maps with simple indexes for fast lookup by path and type.
 */
export class GraphStore {
  private nodes = new Map<string, Node>();
  private edges = new Map<string, Edge>();
  private byType = new Map<NodeType, Set<string>>();
  private byPath = new Map<string, string>(); // file path -> File node id
  private outByType = new Map<string, Map<EdgeType, Set<string>>>(); // nodeId -> (edgeType -> edge ids)
  private inByType = new Map<string, Map<EdgeType, Set<string>>>();  // nodeId -> (edgeType -> edge ids)

  private storePath: string;
  private saveTimer: NodeJS.Timeout | undefined;
  private folderList: string[];

  constructor(private workspaceRoot: string, folders?: string[]) {
    this.storePath = path.join(workspaceRoot, ".vscode", "kg", "graph.json");
    this.folderList = folders ?? [workspaceRoot];
  }

  /** Workspace folders known to the store (for Repository linking). */
  get folders(): string[] {
    return this.folderList;
  }

  load(): void {
    if (!fs.existsSync(this.storePath)) {
      return;
    }
    const raw = fs.readFileSync(this.storePath, "utf8");
    if (!raw.trim()) {
      return;
    }
    const data = JSON.parse(raw) as GraphData;
    this.nodes.clear();
    this.edges.clear();
    this.byType.clear();
    this.byPath.clear();
    this.outByType.clear();
    this.inByType.clear();
    for (const n of data.nodes) {
      this.indexNode(n);
    }
    for (const e of data.edges) {
      this.indexEdge(e);
    }
  }

  save(): void {
    if (this.saveTimer) {
      clearTimeout(this.saveTimer);
    }
    this.saveTimer = setTimeout(() => this.flush(), 200);
  }

  private flush(): void {
    const dir = path.dirname(this.storePath);
    if (!fs.existsSync(dir)) {
      fs.mkdirSync(dir, { recursive: true });
    }
    const data: GraphData = {
      nodes: Array.from(this.nodes.values()),
      edges: Array.from(this.edges.values()),
    };
    fs.writeFileSync(this.storePath, JSON.stringify(data, null, 2), "utf8");
  }

  upsertNode(n: Node): void {
    this.nodes.set(n.id, n);
    this.indexNode(n);
  }

  upsertEdge(e: Edge): void {
    this.edges.set(e.id, e);
    this.indexEdge(e);
  }

  getNode(id: string): Node | undefined {
    return this.nodes.get(id);
  }

  fileNodeForPath(absPath: string): Node | undefined {
    const id = this.byPath.get(absPath);
    return id ? this.nodes.get(id) : undefined;
  }

  nodesByType(type: NodeType): Node[] {
    const ids = this.byType.get(type);
    if (!ids) {
      return [];
    }
    const out: Node[] = [];
    for (const id of ids) {
      const n = this.nodes.get(id);
      if (n) {
        out.push(n);
      }
    }
    return out;
  }

  outEdges(nodeId: string, type?: EdgeType): Edge[] {
    return this.edgesFor(nodeId, type, this.outByType);
  }

  inEdges(nodeId: string, type?: EdgeType): Edge[] {
    return this.edgesFor(nodeId, type, this.inByType);
  }

  /** Remove all nodes and edges tied to a File path (the file and its symbols). */
  removeFile(absPath: string): void {
    const fileId = this.byPath.get(absPath);
    if (!fileId) {
      return;
    }
    // collect file node + all nodes it DEFINES or CONTAINS
    const toRemove = new Set<string>([fileId]);
    const queue = [fileId];
    while (queue.length) {
      const cur = queue.pop()!;
      for (const e of this.outEdges(cur)) {
        if ((e.type === "DEFINES" || e.type === "CONTAINS") && !toRemove.has(e.target)) {
          toRemove.add(e.target);
          queue.push(e.target);
        }
      }
    }
    for (const id of toRemove) {
      this.removeNodeAndItsEdges(id);
    }
    this.save();
  }

  /** Remove a single node and all edges referencing it. */
  removeNode(id: string): void {
    if (!this.nodes.has(id)) {
      return;
    }
    this.removeNodeAndItsEdges(id);
  }

  /** Remove all edges of a given type from a source node. */
  removeEdgesBySource(sourceId: string, type?: EdgeType): void {
    const list = this.outEdges(sourceId, type);
    for (const e of list) {
      this.edges.delete(e.id);
    }
  }

  /** Remove all edges of a given type pointing at a target node. */
  removeEdgesByTarget(targetId: string, type?: EdgeType): void {
    const list = this.inEdges(targetId, type);
    for (const e of list) {
      this.edges.delete(e.id);
    }
  }

  /** Find the workspace folder that contains a given absolute path. */
  folderForPath(absPath: string): string | undefined {
    let best: string | undefined;
    for (const f of this.folderList) {
      if (absPath === f || absPath.startsWith(f + path.sep)) {
        if (!best || f.length > best.length) {
          best = f;
        }
      }
    }
    return best;
  }

  /** Link a File node to its Repository via BELONGS_TO (idempotent). */
  linkFileToRepository(fileNodeId: string): void {
    const fileNode = this.nodes.get(fileNodeId);
    if (!fileNode || fileNode.type !== "File") {
      return;
    }
    const absPath = fileNode.properties.path as string;
    const folder = this.folderForPath(absPath);
    if (!folder) {
      return;
    }
    const repoId = nodeId("Repository", folder);
    if (!this.nodes.has(repoId)) {
      this.upsertNode({
        id: repoId,
        type: "Repository",
        label: path.basename(folder),
        properties: { path: folder },
      });
      this.upsertEdge({
        id: `BELONGS_TO:${repoId}->${nodeId("WorkspaceRoot", "workspace")}`,
        type: "BELONGS_TO",
        source: repoId,
        target: nodeId("WorkspaceRoot", "workspace"),
      });
    }
    this.upsertEdge({
      id: `BELONGS_TO:${fileNodeId}->${repoId}`,
      type: "BELONGS_TO",
      source: fileNodeId,
      target: repoId,
    });
  }

  private removeNodeAndItsEdges(id: string): void {
    // drop all edges referencing this node
    for (const e of this.edges.values()) {
      if (e.source === id || e.target === id) {
        this.edges.delete(e.id);
      }
    }
    this.nodes.delete(id);
    // rebuild indexes lazily: clear and reindex is simplest for small MVP
    this.rebuildIndexes();
  }

  private rebuildIndexes(): void {
    this.byType.clear();
    this.byPath.clear();
    this.outByType.clear();
    this.inByType.clear();
    for (const n of this.nodes.values()) {
      this.indexNode(n);
    }
    for (const e of this.edges.values()) {
      this.indexEdge(e);
    }
  }

  private indexNode(n: Node): void {
    this.nodes.set(n.id, n);
    let set = this.byType.get(n.type);
    if (!set) {
      set = new Set();
      this.byType.set(n.type, set);
    }
    set.add(n.id);
    if (n.type === "File" && typeof n.properties.path === "string") {
      this.byPath.set(n.properties.path, n.id);
    }
  }

  private indexEdge(e: Edge): void {
    this.edges.set(e.id, e);
    this.dirIndex(this.outByType, e.source, e);
    this.dirIndex(this.inByType, e.target, e);
  }

  private dirIndex(
    index: Map<string, Map<EdgeType, Set<string>>>,
    nodeId: string,
    e: Edge
  ): void {
    let byType = index.get(nodeId);
    if (!byType) {
      byType = new Map();
      index.set(nodeId, byType);
    }
    let set = byType.get(e.type);
    if (!set) {
      set = new Set();
      byType.set(e.type, set);
    }
    set.add(e.id);
  }

  private edgesFor(
    nodeId: string,
    type: EdgeType | undefined,
    index: Map<string, Map<EdgeType, Set<string>>>
  ): Edge[] {
    const byType = index.get(nodeId);
    if (!byType) {
      return [];
    }
    const out: Edge[] = [];
    const collect = (ids: Set<string>) => {
      for (const id of ids) {
        const e = this.edges.get(id);
        if (e) {
          out.push(e);
        }
      }
    };
    if (type) {
      const ids = byType.get(type);
      if (ids) {
        collect(ids);
      }
    } else {
      for (const ids of byType.values()) {
        collect(ids);
      }
    }
    return out;
  }

  stats(): { nodes: number; edges: number } {
    return { nodes: this.nodes.size, edges: this.edges.size };
  }
}

export { nodeId };
