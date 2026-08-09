import { Edge, EdgeType, Node } from "../graph/types";
import { GraphStore } from "../graph/store";

export interface TraversalResult {
  start: Node;
  edges: Edge[];
  nodes: Node[];
}

/**
 * Composable traversal API for the graph store.
 * Used by the UI (hover, sidebar) and the AI bridge.
 */
export class QueryService {
  constructor(private store: GraphStore) {}

  nodeByPath(absPath: string): Node | undefined {
    return this.store.fileNodeForPath(absPath);
  }

  symbolAt(absPath: string, line: number): Node | undefined {
    const fileNode = this.store.fileNodeForPath(absPath);
    if (!fileNode) {
      return undefined;
    }
    // find a DEFINES target whose range includes this line
    const defines = this.store.outEdges(fileNode.id, "DEFINES");
    for (const e of defines) {
      const sym = this.store.getNode(e.target);
      if (!sym) {
        continue;
      }
      const start = sym.properties.startLine as number | undefined;
      const end = sym.properties.endLine as number | undefined;
      if (start !== undefined && end !== undefined && line >= start && line <= end) {
        return sym;
      }
    }
    return fileNode;
  }

  /**
   * Walk outbound edges of the given type up to `depth` hops.
   * Returns all edges and nodes touched.
   */
  traverse(
    startId: string,
    edgeType: EdgeType,
    depth: number,
    direction: "out" | "in" = "out"
  ): TraversalResult | undefined {
    const start = this.store.getNode(startId);
    if (!start) {
      return undefined;
    }
    const edges: Edge[] = [];
    const nodes: Node[] = [];
    const visited = new Set<string>([startId]);

    let frontier: string[] = [startId];
    for (let hop = 0; hop < depth && frontier.length; hop++) {
      const next: string[] = [];
      for (const id of frontier) {
        const list = direction === "out"
          ? this.store.outEdges(id, edgeType)
          : this.store.inEdges(id, edgeType);
        for (const e of list) {
          edges.push(e);
          const otherId = direction === "out" ? e.target : e.source;
          if (!visited.has(otherId)) {
            visited.add(otherId);
            const other = this.store.getNode(otherId);
            if (other) {
              nodes.push(other);
              next.push(otherId);
            }
          }
        }
      }
      frontier = next;
    }
    return { start, edges, nodes };
  }

  /** Who defines/imports this node — the "callers/owners" view for hover. */
  inbound(nodeId: string): Edge[] {
    return this.store.inEdges(nodeId);
  }

  /** What this node defines/imports/contains — outbound view for hover. */
  outbound(nodeId: string): Edge[] {
    return this.store.outEdges(nodeId);
  }
}
