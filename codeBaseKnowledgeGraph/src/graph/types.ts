export type NodeType =
  | "File"
  | "Class"
  | "Function"
  | "Variable"
  | "ImportStatement"
  // Phase 1
  | "Commit"
  | "CommitFile"
  | "Author"
  | "BuildEvent"
  | "IDESession"
  | "Document"
  // Phase 2
  | "WorkspaceRoot"
  | "Repository"
  | "APIInterface"
  // Phase 3/4
  | "Feature";

export type EdgeType =
  | "CONTAINS"
  | "DEFINES"
  | "IMPORTS"
  // Phase 1
  | "MODIFIED_BY"
  | "AUTHORED_BY"
  | "INTRODUCED"
  | "BROKE_IN"
  | "ACTIVE_IN"
  | "DOCUMENTS"
  | "REFERENCES"
  // Phase 2
  | "BELONGS_TO"
  | "CALLS_API"
  | "EXPOSES_API"
  // Phase 3/4
  | "FIXED_IN"
  | "IMPLEMENTED_BY";

export interface Node {
  id: string;
  type: NodeType;
  label: string;
  properties: Record<string, unknown>;
}

export interface Edge {
  id: string;
  type: EdgeType;
  source: string;
  target: string;
}

export interface GraphData {
  nodes: Node[];
  edges: Edge[];
}

export function nodeId(type: NodeType, key: string): string {
  return `${type}:${key}`;
}
