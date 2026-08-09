import { GraphStore } from "../graph/store";
import { Node } from "../graph/types";

/**
 * Serializes a graph subgraph anchored at a file/symbol into a compact
 * markdown context block that LLM agents can inject into their prompts.
 *
 * Used by the REST server (port 9998) and the VS Code extension exports API.
 */
export function buildContextMarkdown(store: GraphStore, anchorPath: string, depth = 2): string {
  const fileNode = store.fileNodeForPath(anchorPath);
  if (!fileNode) {
    return `[KNOWLEDGE GRAPH CONTEXT]\n- No graph node for ${anchorPath}. Save the file to ingest it.\n[END KNOWLEDGE GRAPH CONTEXT]`;
  }

  const lines: string[] = [];
  lines.push("[KNOWLEDGE GRAPH CONTEXT]");
  lines.push(`- File: ${fileNode.properties.relPath || fileNode.label}`);

  // repository
  const repoEdge = store.outEdges(fileNode.id, "BELONGS_TO")[0];
  if (repoEdge) {
    const repo = store.getNode(repoEdge.target);
    if (repo) {
      lines.push(`  - Repository: ${repo.label}`);
    }
  }

  // defined symbols
  const defines = store.outEdges(fileNode.id, "DEFINES");
  const fns = defines
    .map((e) => store.getNode(e.target))
    .filter((n): n is Node => !!n && (n.type === "Function" || n.type === "Class"));
  if (fns.length) {
    lines.push(`  - Symbols: ${fns.map((f) => f.label).join(", ")}`);
  }

  // inbound: importers
  const importers = store.inEdges(fileNode.id, "IMPORTS").map((e) => store.getNode(e.source)).filter(Boolean);
  if (importers.length) {
    lines.push(`  - Imported by: ${importers.map((n) => rel(n!)).join(", ")}`);
  }

  // outbound: imports
  const imports = store.outEdges(fileNode.id, "IMPORTS").map((e) => store.getNode(e.target)).filter(Boolean);
  if (imports.length) {
    lines.push(`  - Imports: ${imports.map((n) => rel(n!)).join(", ")}`);
  }

  // docs
  const docs = store.inEdges(fileNode.id, "DOCUMENTS").map((e) => store.getNode(e.source)).filter(Boolean);
  if (docs.length) {
    lines.push(`  - Documented by: ${docs.map((n) => n!.label).join(", ")}`);
  }

  // recent commits (up to depth)
  const commits = store
    .outEdges(fileNode.id, "MODIFIED_BY")
    .map((e) => store.getNode(e.target))
    .filter((n): n is Node => !!n && n.type === "Commit")
    .sort((a, b) => ((a.properties.date as string) < (b.properties.date as string) ? 1 : -1))
    .slice(0, depth * 3);
  if (commits.length) {
    lines.push(`  - Recent commits:`);
    for (const c of commits) {
      lines.push(`    - ${c.label} "${c.properties.message}" (${c.properties.author}, ${c.properties.date}, ${c.properties.classification})`);
    }
  }

  // build failures
  const builds = store.inEdges(fileNode.id, "BROKE_IN").map((e) => store.getNode(e.source)).filter(Boolean);
  if (builds.length) {
    lines.push(`  - Build failures: ${builds.length} (last: ${builds[0]!.properties.message})`);
  }

  // API interfaces exposed/called by symbols in this file
  const apis = new Set<string>();
  for (const d of defines) {
    for (const e of store.outEdges(d.target, "EXPOSES_API")) {
      const n = store.getNode(e.target);
      if (n) apis.add(`exposes ${n.label}`);
    }
    for (const e of store.outEdges(d.target, "CALLS_API")) {
      const n = store.getNode(e.target);
      if (n) apis.add(`calls ${n.label}`);
    }
  }
  if (apis.size) {
    lines.push(`  - API interfaces: ${Array.from(apis).join(", ")}`);
  }

  // features (work items) implemented by commits touching this file
  const features = new Set<string>();
  for (const c of commits) {
    for (const e of store.inEdges(c.id, "IMPLEMENTED_BY")) {
      const f = store.getNode(e.source);
      if (f && f.type === "Feature") {
        features.add(f.properties.title ? `${f.properties.title} [${f.label}]` : f.label);
      }
    }
  }
  if (features.size) {
    lines.push(`  - Work items: ${Array.from(features).join(", ")}`);
  }

  lines.push("[END KNOWLEDGE GRAPH CONTEXT]");
  return lines.join("\n");
}

function rel(n: Node): string {
  return (n.properties.relPath as string) || n.label;
}

/** Files modified by bug-fix commits within the last `days` days. */
export function bugHotspots(store: GraphStore, days = 14): string {
  const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
  const fileCounts = new Map<string, number>();
  for (const c of store.nodesByType("Commit")) {
    const date = Date.parse(c.properties.date as string);
    if (isNaN(date) || date < cutoff) continue;
    if (c.properties.classification !== "bug-fix") continue;
    for (const e of store.inEdges(c.id, "MODIFIED_BY")) {
      fileCounts.set(e.source, (fileCounts.get(e.source) || 0) + 1);
    }
  }
  const rows = Array.from(fileCounts.entries())
    .sort((a, b) => b[1] - a[1])
    .slice(0, 50)
    .map(([fileId, count]) => {
      const f = store.getNode(fileId);
      const p = f?.properties.path as string;
      return `${count}\t${p || fileId}`;
    });
  return rows.length ? `bug_fixes\tpath\n${rows.join("\n")}` : `No bug-fix commits in the last ${days} days.`;
}
