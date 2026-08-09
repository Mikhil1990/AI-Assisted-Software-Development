import { GraphStore } from "../graph/store";
import { Node, nodeId } from "../graph/types";
import type { LLMClient } from "./llmClient";

/**
 * SDLC Context Pipeline.
 *
 * Each operation has a recipe that traverses a specific slice of the graph and
 * serializes it as a markdown context block optimized for that SDLC task. The
 * block is handed to a coding tool (Cursor/Copilot/Claude Code) — the plugin
 * supplies facts, the coding tool's LLM does the reasoning.
 *
 * Deterministic graph traversal. The only LLM use is optional query
 * preprocessing (a small model turns a free-text PBI/feature description into
 * normalized search terms + a candidate area), which feeds the deterministic
 * scorer. With `llm.provider: "none"` the preprocessor falls back to a simple
 * tokenizer, so the pipeline stays fully deterministic and zero-token.
 */

export type Operation = "feature-doc" | "pbi" | "tech-spec" | "plan-task" | "update-docs";

export interface ContextParams {
  /** Absolute file path (tech-spec, plan-task) or Feature ref like "ADO-123" (feature-doc, pbi). */
  anchor?: string;
  /** Line number within the anchor file (resolves to a Function for tech-spec/plan-task). */
  line?: number;
  /** Comma-separated absolute paths for update-docs; defaults to last-commit files. */
  files?: string;
  /** APIInterface label for API-anchored tech-spec/plan-task (e.g. "POST /orders"). */
  api?: string;
  /** Free-text query (e.g. the PBI description) used to infer the area/feature when no anchor is given. */
  query?: string;
}

export async function buildOperationContext(
  store: GraphStore,
  llm: LLMClient,
  op: Operation,
  params: ContextParams
): Promise<string> {
  switch (op) {
    case "feature-doc":
      return featureDoc(store, llm, params);
    case "pbi":
      return pbi(store, llm, params);
    case "tech-spec":
      return techSpec(store, params);
    case "plan-task":
      return planTask(store, params);
    case "update-docs":
      return updateDocs(store, params.files);
  }
}

// ---------------------------------------------------------------------------
// feature-doc
// ---------------------------------------------------------------------------

async function featureDoc(store: GraphStore, llm: LLMClient, params: ContextParams): Promise<string> {
  const pre = await preprocessQuery(llm, params.query);
  const feature = params.anchor
    ? resolveFeature(store, params.anchor)
    : resolveFeatureByQuery(store, pre.terms);
  const out: string[] = [];
  out.push("[CONTEXT: FEATURE DOCUMENT]");
  if (!feature) {
    out.push("- No feature resolved. Provide a work-item ref (e.g. ADO-123) or ingest git + sync Azure DevOps first.");
    out.push("[END CONTEXT]");
    return out.join("\n");
  }

  out.push(`- Feature: ${feature.label} [${feature.properties.ref}]`);
  out.push(`  - State: ${feature.properties.state ?? "unknown"}`);
  out.push(`  - Type: ${feature.properties.workItemType ?? "unknown"}`);
  out.push(`  - Area: ${feature.properties.areaPath ?? "unknown"}`);
  out.push(`  - URL: ${feature.properties.url ?? "n/a"}`);

  // implementing commits
  const commits = store.inEdges(feature.id, "IMPLEMENTED_BY").map((e) => store.getNode(e.target)).filter(isCommit);
  out.push(`  - Implementing commits (${commits.length}):`);
  for (const c of top(commits, 10)) {
    out.push(`    - ${c.label} "${c.properties.message}" (${c.properties.author}, ${c.properties.date}, ${c.properties.classification})`);
  }

  // files touched by those commits
  const files = uniqueFilesForCommits(store, commits.map((c) => c.id));
  out.push(`  - Touched files (${files.length}):`);
  for (const f of top(files, 25)) {
    out.push(`    - ${rel(f)} (${f.label})`);
  }

  // key symbols + APIs across those files
  appendSymbolsAndApis(store, files, out);

  // linked docs
  const docs = docsForFiles(store, files);
  out.push(`  - Linked docs (${docs.length}):`);
  for (const d of top(docs, 15)) out.push(`    - ${d.label} (${rel(d)})`);

  // related features in same area
  const related = relatedFeatures(store, feature);
  if (related.length) {
    out.push(`  - Related work items in area (${related.length}):`);
    for (const r of top(related, 10)) out.push(`    - ${r.label} [${r.properties.ref}] (${r.properties.state})`);
  }

  out.push("[END CONTEXT]");
  return out.join("\n");
}

// ---------------------------------------------------------------------------
// pbi
// ---------------------------------------------------------------------------

async function pbi(store: GraphStore, llm: LLMClient, params: ContextParams): Promise<string> {
  const pre = await preprocessQuery(llm, params.query);
  const anchor = params.anchor
    ? resolveFeature(store, params.anchor)
    : resolveFeatureByQuery(store, pre.terms);
  const area = (anchor?.properties.areaPath as string | undefined)
    ?? matchKnownArea(store, pre.area)
    ?? resolveAreaByQuery(store, pre.terms);
  const out: string[] = [];
  out.push("[CONTEXT: NEW PBI]");

  // landscape: existing work items, scoped to area if known
  const all = store.nodesByType("Feature");
  const inArea = area ? all.filter((f) => f.properties.areaPath === area) : all;
  out.push(`- Existing work items${area ? ` in area "${area}"` : ""} (${inArea.length}):`);
  for (const f of top(inArea, 15)) {
    out.push(`  - ${f.label} [${f.properties.ref}] — ${f.properties.workItemType} / ${f.properties.state}`);
  }

  // bug-fix hotspots (files with most bug-fix commits) — recent
  out.push(`- Bug-fix hotspots (last 30 days):`);
  const hotspots = bugHotspotFiles(store, 30, 10);
  if (hotspots.length) {
    for (const h of hotspots) out.push(`  - ${h.count} bug-fixes — ${h.path}`);
  } else {
    out.push("  - none (run Classify Commits first)");
  }

  // API surfaces in the area (files in area → their APIs)
  const areaFiles = area ? inArea.flatMap((f) => filesForFeature(store, f)) : [];
  const apis = uniqueApisForFiles(store, areaFiles);
  if (apis.length) {
    out.push(`- API surfaces in area (${apis.length}):`);
    for (const a of top(apis, 20)) out.push(`  - ${a.label} (${a.properties.kind})`);
  }

  // recent commits overall
  const recent = recentCommits(store, 10);
  out.push(`- Recent commits (${recent.length}):`);
  for (const c of recent) out.push(`  - ${c.label} "${c.properties.message}" (${c.properties.classification})`);

  out.push("[END CONTEXT]");
  return out.join("\n");
}

// ---------------------------------------------------------------------------
// tech-spec
// ---------------------------------------------------------------------------

function techSpec(store: GraphStore, params: ContextParams): string {
  const out: string[] = [];
  out.push("[CONTEXT: TECHNICAL SPECIFICATION]");

  const api = params.api ? resolveApiByLabel(store, params.api) : undefined;
  if (api) {
    return techSpecForApi(store, api);
  }

  const fileNode = resolveAnchorFile(store, params);
  if (!fileNode) {
    out.push("- No file anchor. Open a file or pass ?anchor=<absPath> / ?api=<label>.");
    out.push("[END CONTEXT]");
    return out.join("\n");
  }

  out.push(`- Anchor: ${fileNode.type} ${fileNode.label} (${rel(fileNode)})`);
  appendDependents(store, fileNode, out);
  appendDeps(store, fileNode, out);
  appendSymbolsAndApis(store, [fileNode], out);
  appendDocs(store, fileNode, out);
  appendCommits(store, fileNode, out);
  appendBuildFailures(store, fileNode, out);
  out.push("[END CONTEXT]");
  return out.join("\n");
}

function techSpecForApi(store: GraphStore, api: Node): string {
  const out: string[] = [];
  out.push("[CONTEXT: TECHNICAL SPECIFICATION]");
  out.push(`- API Interface: ${api.label} (${api.properties.kind})`);
  if (api.properties.specPath) out.push(`  - Spec: ${api.properties.specPath}`);
  if (api.properties.broker) out.push(`  - Broker: ${api.properties.broker}`);

  // cross-repo: who calls / who exposes
  const callers: Node[] = [];
  const exposers: Node[] = [];
  for (const e of store.inEdges(api.id, "CALLS_API")) {
    const n = store.getNode(e.source);
    if (n) callers.push(n);
  }
  for (const e of store.inEdges(api.id, "EXPOSES_API")) {
    const n = store.getNode(e.source);
    if (n) exposers.push(n);
  }
  out.push(`  - Exposed by (${exposers.length}):`);
  for (const f of exposers) out.push(`    - ${f.label} in ${repoOrPath(store, f)}`);
  out.push(`  - Called by (${callers.length}):`);
  for (const f of callers) out.push(`    - ${f.label} in ${repoOrPath(store, f)}`);

  // docs + commits for the exposing files
  const exposerFiles = uniqueOwningFiles(store, exposers);
  appendDocsForFiles(store, exposerFiles, out);
  out.push("[END CONTEXT]");
  return out.join("\n");
}

// ---------------------------------------------------------------------------
// plan-task
// ---------------------------------------------------------------------------

function planTask(store: GraphStore, params: ContextParams): string {
  const out: string[] = [];
  out.push("[CONTEXT: PLAN TASK]");

  const api = params.api ? resolveApiByLabel(store, params.api) : undefined;
  const fileNode = api ? undefined : resolveAnchorFile(store, params);
  if (!api && !fileNode) {
    out.push("- No anchor. Open a file or pass ?anchor=<absPath> / ?api=<label>.");
    out.push("[END CONTEXT]");
    return out.join("\n");
  }

  if (api) {
    out.push(`- Anchor API: ${api.label}`);
    const callers = store.inEdges(api.id, "CALLS_API").map((e) => store.getNode(e.source)).filter(Boolean) as Node[];
    const exposers = store.inEdges(api.id, "EXPOSES_API").map((e) => store.getNode(e.source)).filter(Boolean) as Node[];
    out.push(`  - Blast radius: ${callers.length} caller(s), ${exposers.length} exposer(s) across repos`);
    for (const f of callers) out.push(`    - caller: ${f.label} in ${repoOrPath(store, f)}`);
    for (const f of exposers) out.push(`    - exposes: ${f.label} in ${repoOrPath(store, f)}`);
    out.push("[END CONTEXT]");
    return out.join("\n");
  }

  const f = fileNode!;
  out.push(`- Anchor: ${f.label} (${rel(f)})`);

  // blast radius = importers
  const importers = store.inEdges(f.id, "IMPORTS").map((e) => store.getNode(e.source)).filter(Boolean) as Node[];
  out.push(`- Blast radius: ${importers.length} dependent file(s)`);
  for (const d of top(importers, 20)) out.push(`  - ${rel(d)}`);

  // change risk
  const commits = commitsForFile(store, f);
  const bugFixes = commits.filter((c) => c.properties.classification === "bug-fix");
  const risk = commits.length >= 8 && bugFixes.length / Math.max(commits.length, 1) >= 0.5
    ? "HIGH" : commits.length >= 4 ? "MEDIUM" : "LOW";
  out.push(`- Change risk: ${risk} (${commits.length} commits, ${bugFixes.length} bug-fix)`);

  // related work items
  const features = featuresForCommits(store, commits.map((c) => c.id));
  if (features.length) {
    out.push(`- Related work items (${features.length}):`);
    for (const ft of top(features, 10)) out.push(`  - ${ft.label} [${ft.properties.ref}] (${ft.properties.state})`);
  }

  // blocking build failures
  const builds = store.inEdges(f.id, "BROKE_IN").map((e) => store.getNode(e.source)).filter(Boolean) as Node[];
  if (builds.length) {
    out.push(`- Open build failures (${builds.length}):`);
    for (const b of builds) out.push(`  - line ${(b.properties.line as number) + 1}: ${b.properties.message}`);
  }

  // dependency chain (imports)
  const deps = store.outEdges(f.id, "IMPORTS").map((e) => store.getNode(e.target)).filter(Boolean) as Node[];
  if (deps.length) {
    out.push(`- Dependencies (${deps.length}):`);
    for (const d of top(deps, 15)) out.push(`  - ${rel(d)}`);
  }

  out.push("[END CONTEXT]");
  return out.join("\n");
}

// ---------------------------------------------------------------------------
// update-docs
// ---------------------------------------------------------------------------

function updateDocs(store: GraphStore, filesCsv?: string): string {
  const out: string[] = [];
  out.push("[CONTEXT: UPDATE DOCS AFTER IMPLEMENTATION]");

  const files = filesCsv
    ? filesCsv.split(",").map((s) => s.trim()).filter(Boolean).map((p) => store.fileNodeForPath(p)).filter(Boolean) as Node[]
    : lastCommitFiles(store);

  if (!files.length) {
    out.push("- No changed files found. Pass ?files=<absPaths> or commit changes first.");
    out.push("[END CONTEXT]");
    return out.join("\n");
  }

  out.push(`- Changed files (${files.length}):`);
  for (const f of files) out.push(`  - ${rel(f)}`);

  // docs that DOCUMENTS each file
  const docsToReview = new Map<string, Node>();
  for (const f of files) {
    for (const e of store.inEdges(f.id, "DOCUMENTS")) {
      const d = store.getNode(e.source);
      if (d) docsToReview.set(d.id, d);
    }
  }
  out.push(`- Docs to review (${docsToReview.size}):`);
  for (const d of docsToReview.values()) out.push(`  - ${d.label} (${rel(d)})`);

  // features implemented by commits touching these files
  const commits = files.flatMap((f) => commitsForFile(store, f));
  const features = featuresForCommits(store, unique(commits.map((c) => c.id)));
  if (features.length) {
    out.push(`- Work items to update (${features.length}):`);
    for (const ft of top(features, 10)) out.push(`  - ${ft.label} [${ft.properties.ref}] (${ft.properties.state})`);
  }

  // API interfaces possibly shifted
  const apis = uniqueApisForFiles(store, files);
  if (apis.length) {
    out.push(`- API interfaces possibly affected (${apis.length}):`);
    for (const a of top(apis, 20)) {
      const callers = store.inEdges(a.id, "CALLS_API").length;
      out.push(`  - ${a.label} (${a.properties.kind}) — ${callers} caller(s) across repos`);
    }
  }

  out.push("[END CONTEXT]");
  return out.join("\n");
}

// ---------------------------------------------------------------------------
// shared helpers
// ---------------------------------------------------------------------------

function resolveFeature(store: GraphStore, ref?: string): Node | undefined {
  if (ref) {
    const direct = store.getNode(nodeId("Feature", ref));
    if (direct) return direct;
    // try ADO-<n> normalization
    const num = ref.replace(/^ADO#?/, "").replace(/^#/, "");
    if (/^\d+$/.test(num)) {
      const ado = store.getNode(nodeId("Feature", `ADO-${num}`));
      if (ado) return ado;
    }
  }
  // default: most recently touched feature (by its commits' dates)
  const features = store.nodesByType("Feature");
  if (!features.length) return undefined;
  let best = features[0];
  let bestDate = "";
  for (const f of features) {
    const commits = store.inEdges(f.id, "IMPLEMENTED_BY").map((e) => store.getNode(e.target)).filter(isCommit);
    const latest = commits.map((c) => c.properties.date as string).sort().pop() || "";
    if (latest > bestDate) {
      bestDate = latest;
      best = f;
    }
  }
  return best;
}

/**
 * Pick the Feature whose title/area best matches a set of search terms.
 * Deterministic keyword scoring over each feature's haystack (title + areaPath
 * + related file/api labels). Returns undefined when there are no features or
 * no terms.
 */
function resolveFeatureByQuery(store: GraphStore, terms: string[]): Node | undefined {
  const features = store.nodesByType("Feature");
  if (!features.length || !terms.length) return undefined;

  let best: Node | undefined;
  let bestScore = 0;
  for (const f of features) {
    const haystack = featureHaystack(store, f);
    const score = scoreTokens(terms, haystack);
    if (score > bestScore) {
      bestScore = score;
      best = f;
    }
  }
  return bestScore > 0 ? best : undefined;
}

/**
 * Pick the best-matching area path for a set of search terms, across all
 * Feature nodes' areaPath values plus their related file/api labels. Returns
 * the area string (e.g. "Auth") or undefined.
 */
function resolveAreaByQuery(store: GraphStore, terms: string[]): string | undefined {
  if (!terms.length) return undefined;

  const areas = new Map<string, string[]>(); // area -> haystack tokens
  for (const f of store.nodesByType("Feature")) {
    const area = f.properties.areaPath as string | undefined;
    if (!area) continue;
    const labels = areas.get(area) ?? [];
    labels.push(...tokenize(featureHaystack(store, f)));
    areas.set(area, labels);
  }
  let bestArea: string | undefined;
  let bestScore = 0;
  for (const [area, labels] of areas) {
    const score = scoreTokens(terms, labels.join(" "));
    if (score > bestScore) {
      bestScore = score;
      bestArea = area;
    }
  }
  return bestScore > 0 ? bestArea : undefined;
}

/**
 * If the LLM suggested an area, confirm it exists among real areaPath values
 * (case-insensitive contains). Returns the matching real areaPath or undefined.
 */
function matchKnownArea(store: GraphStore, area?: string): string | undefined {
  if (!area) return undefined;
  const lower = area.toLowerCase();
  const known = new Set<string>();
  for (const f of store.nodesByType("Feature")) {
    const a = f.properties.areaPath as string | undefined;
    if (a) known.add(a);
  }
  for (const a of known) {
    if (a.toLowerCase() === lower || a.toLowerCase().includes(lower) || lower.includes(a.toLowerCase())) {
      return a;
    }
  }
  return undefined;
}

/**
 * LLM-assisted query preprocessor. A small model turns a free-text description
 * (e.g. a PBI) into normalized lowercase search terms + an optional candidate
 * area. Falls back to a simple tokenizer when the LLM is unavailable
 * (`provider: "none"`) or returns nothing — so the pipeline stays deterministic
 * and zero-token in none mode.
 */
async function preprocessQuery(llm: LLMClient, query?: string): Promise<{ area?: string; terms: string[] }> {
  const fallback = { terms: tokenize(query || "") };
  if (!query?.trim() || llm.provider === "none") {
    return fallback;
  }
  const prompt =
    "Extract search terms for a software knowledge graph from this task description.\n" +
    "Return ONLY a JSON object: {\"area\": \"<short area name or null>\", \"terms\": [\"...\"]}\n" +
    "Terms must be lowercase words likely to match feature titles, area paths, file names, or API paths.\n" +
    "Include synonyms and root forms (e.g. 'authentication' -> 'auth', 'credential recovery' -> 'auth', 'password').\n" +
    `Description: """${query}"""`;
  try {
    const raw = await llm.complete(prompt);
    if (!raw) return fallback;
    const start = raw.indexOf("{");
    const end = raw.lastIndexOf("}");
    if (start < 0 || end < 0) return fallback;
    const obj = JSON.parse(raw.slice(start, end + 1)) as { area?: string | null; terms?: string[] };
    const terms = (obj.terms ?? [])
      .map((t) => String(t).toLowerCase())
      .filter((t) => t.length > 1);
    const area = obj.area && String(obj.area).trim() ? String(obj.area).trim() : undefined;
    return { area, terms: terms.length ? terms : fallback.terms };
  } catch {
    return fallback;
  }
}

function featureHaystack(store: GraphStore, f: Node): string {
  const parts: string[] = [f.label, String(f.properties.title ?? ""), String(f.properties.areaPath ?? "")];
  for (const file of filesForFeature(store, f)) {
    parts.push(file.label, String(file.properties.relPath ?? ""));
  }
  for (const api of uniqueApisForFiles(store, filesForFeature(store, f))) {
    parts.push(api.label);
  }
  return parts.join(" ");
}

function tokenize(s: string): string[] {
  return s.toLowerCase().split(/[^a-z0-9]+/).filter((t) => t.length > 2);
}

function scoreTokens(queryTokens: string[], haystack: string): number {
  const hay = haystack.toLowerCase();
  let score = 0;
  for (const t of queryTokens) {
    if (hay.includes(t)) score += 1;
  }
  return score;
}

function resolveAnchorFile(store: GraphStore, params: ContextParams): Node | undefined {
  if (!params.anchor) return undefined;
  const file = store.fileNodeForPath(params.anchor);
  if (!file) return undefined;
  if (params.line !== undefined) {
    const sym = symbolAtLine(store, file, params.line);
    if (sym) return sym;
  }
  return file;
}

function symbolAtLine(store: GraphStore, fileNode: Node, line: number): Node | undefined {
  for (const e of store.outEdges(fileNode.id, "DEFINES")) {
    const s = store.getNode(e.target);
    if (!s) continue;
    const start = s.properties.startLine as number | undefined;
    const end = s.properties.endLine as number | undefined;
    if (start !== undefined && end !== undefined && line >= start && line <= end) return s;
  }
  return undefined;
}

function resolveApiByLabel(store: GraphStore, label: string): Node | undefined {
  const lower = label.toLowerCase();
  return store.nodesByType("APIInterface").find((a) => a.label.toLowerCase() === lower);
}

function isCommit(n: Node | undefined): n is Node {
  return !!n && n.type === "Commit";
}

function top<T>(arr: T[], n: number): T[] {
  return arr.slice(0, n);
}

function unique<T>(arr: T[]): T[] {
  return Array.from(new Set(arr));
}

function rel(n: Node): string {
  return (n.properties.relPath as string) || (n.properties.path as string) || n.label;
}

function repoOrPath(store: GraphStore, fn: Node): string {
  const fileId = owningFileId(store, fn);
  if (!fileId) return rel(fn);
  const repoEdge = store.outEdges(fileId, "BELONGS_TO")[0];
  const repo = repoEdge ? store.getNode(repoEdge.target) : undefined;
  return repo ? `repo:${repo.label}` : rel(fn);
}

function owningFileId(store: GraphStore, n: Node): string | undefined {
  if (n.type === "File") return n.id;
  const d = store.inEdges(n.id, "DEFINES")[0];
  return d?.source;
}

function owningFile(store: GraphStore, n: Node): Node | undefined {
  const id = owningFileId(store, n);
  return id ? store.getNode(id) : undefined;
}

function uniqueOwningFiles(store: GraphStore, nodes: Node[]): Node[] {
  const ids = new Set<string>();
  const out: Node[] = [];
  for (const n of nodes) {
    const f = owningFile(store, n);
    if (f && !ids.has(f.id)) {
      ids.add(f.id);
      out.push(f);
    }
  }
  return out;
}

function commitsForFile(store: GraphStore, file: Node): Node[] {
  return store
    .outEdges(file.id, "MODIFIED_BY")
    .map((e) => store.getNode(e.target))
    .filter(isCommit)
    .sort((a, b) => ((a.properties.date as string) < (b.properties.date as string) ? 1 : -1));
}

function recentCommits(store: GraphStore, n: number): Node[] {
  return store
    .nodesByType("Commit")
    .sort((a, b) => ((a.properties.date as string) < (b.properties.date as string) ? 1 : -1))
    .slice(0, n);
}

function uniqueFilesForCommits(store: GraphStore, commitIds: string[]): Node[] {
  const ids = new Set<string>();
  const out: Node[] = [];
  for (const cid of commitIds) {
    for (const e of store.inEdges(cid, "MODIFIED_BY")) {
      if (ids.has(e.source)) continue;
      ids.add(e.source);
      const f = store.getNode(e.source);
      if (f) out.push(f);
    }
  }
  return out;
}

function filesForFeature(store: GraphStore, feature: Node): Node[] {
  const commits = store.inEdges(feature.id, "IMPLEMENTED_BY").map((e) => e.target);
  return uniqueFilesForCommits(store, commits);
}

function featuresForCommits(store: GraphStore, commitIds: string[]): Node[] {
  const ids = new Set<string>();
  const out: Node[] = [];
  for (const cid of commitIds) {
    for (const e of store.inEdges(cid, "IMPLEMENTED_BY")) {
      if (ids.has(e.source)) continue;
      ids.add(e.source);
      const f = store.getNode(e.source);
      if (f && f.type === "Feature") out.push(f);
    }
  }
  return out;
}

function relatedFeatures(store: GraphStore, feature: Node): Node[] {
  const area = feature.properties.areaPath as string | undefined;
  if (!area) return [];
  return store.nodesByType("Feature").filter((f) => f.id !== feature.id && f.properties.areaPath === area);
}

function docsForFiles(store: GraphStore, files: Node[]): Node[] {
  const ids = new Set<string>();
  const out: Node[] = [];
  for (const f of files) {
    for (const e of store.inEdges(f.id, "DOCUMENTS")) {
      if (ids.has(e.source)) continue;
      ids.add(e.source);
      const d = store.getNode(e.source);
      if (d) out.push(d);
    }
  }
  return out;
}

function uniqueApisForFiles(store: GraphStore, files: Node[]): Node[] {
  const ids = new Set<string>();
  const out: Node[] = [];
  for (const f of files) {
    for (const d of store.outEdges(f.id, "DEFINES")) {
      for (const et of ["EXPOSES_API", "CALLS_API"] as const) {
        for (const e of store.outEdges(d.target, et)) {
          if (ids.has(e.target)) continue;
          ids.add(e.target);
          const a = store.getNode(e.target);
          if (a) out.push(a);
        }
      }
    }
  }
  return out;
}

function bugHotspotFiles(store: GraphStore, days: number, limit: number): { count: number; path: string }[] {
  const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
  const counts = new Map<string, number>();
  for (const c of store.nodesByType("Commit")) {
    const d = Date.parse(c.properties.date as string);
    if (isNaN(d) || d < cutoff) continue;
    if (c.properties.classification !== "bug-fix") continue;
    for (const e of store.inEdges(c.id, "MODIFIED_BY")) {
      counts.set(e.source, (counts.get(e.source) || 0) + 1);
    }
  }
  return Array.from(counts.entries())
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([id, count]) => ({ count, path: rel(store.getNode(id)!) }));
}

function lastCommitFiles(store: GraphStore): Node[] {
  const latest = recentCommits(store, 1)[0];
  if (!latest) return [];
  return uniqueFilesForCommits(store, [latest.id]);
}

// shared appenders for tech-spec
function appendDependents(store: GraphStore, f: Node, out: string[]): void {
  const importers = store.inEdges(f.id, "IMPORTS").map((e) => store.getNode(e.source)).filter(Boolean) as Node[];
  out.push(`  - Dependent files (${importers.length}):`);
  for (const d of top(importers, 20)) out.push(`    - ${rel(d)}`);
}

function appendDeps(store: GraphStore, f: Node, out: string[]): void {
  const deps = store.outEdges(f.id, "IMPORTS").map((e) => store.getNode(e.target)).filter(Boolean) as Node[];
  out.push(`  - Dependencies (${deps.length}):`);
  for (const d of top(deps, 20)) out.push(`    - ${rel(d)}`);
}

function appendSymbolsAndApis(store: GraphStore, files: Node[], out: string[]): void {
  const symbols: Node[] = [];
  for (const f of files) {
    for (const e of store.outEdges(f.id, "DEFINES")) {
      const s = store.getNode(e.target);
      if (s && (s.type === "Function" || s.type === "Class")) symbols.push(s);
    }
  }
  if (symbols.length) {
    out.push(`  - Key symbols (${symbols.length}): ${top(symbols, 30).map((s) => s.label).join(", ")}`);
  }
  const apis = uniqueApisForFiles(store, files);
  if (apis.length) {
    out.push(`  - API interfaces (${apis.length}):`);
    for (const a of top(apis, 20)) {
      const callers = store.inEdges(a.id, "CALLS_API").length;
      out.push(`    - ${a.label} (${a.properties.kind}) — ${callers} cross-repo caller(s)`);
    }
  }
}

function appendDocs(store: GraphStore, f: Node, out: string[]): void {
  appendDocsForFiles(store, [f], out);
}

function appendDocsForFiles(store: GraphStore, files: Node[], out: string[]): void {
  const docs = docsForFiles(store, files);
  out.push(`  - Related docs (${docs.length}):`);
  for (const d of top(docs, 15)) out.push(`    - ${d.label} (${rel(d)})`);
}

function appendCommits(store: GraphStore, f: Node, out: string[]): void {
  const commits = commitsForFile(store, f);
  out.push(`  - Recent commits (${commits.length}):`);
  for (const c of top(commits, 10)) {
    out.push(`    - ${c.label} "${c.properties.message}" (${c.properties.classification})`);
  }
}

function appendBuildFailures(store: GraphStore, f: Node, out: string[]): void {
  const builds = store.inEdges(f.id, "BROKE_IN").map((e) => store.getNode(e.source)).filter(Boolean) as Node[];
  out.push(`  - Build failures (${builds.length}):`);
  for (const b of builds) out.push(`    - line ${(b.properties.line as number) + 1}: ${b.properties.message}`);
}
