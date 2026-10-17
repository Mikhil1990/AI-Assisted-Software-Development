// The repo docs reader (unit U41, ADR 0232 §4, phase-b/84 VD13): what each part of one
// repository's code does, every line linked to the file it came from. Read-only — the pages are
// written by the read itself; only the Profile is editable, through its own editor. A `name` link
// means the name was found in the linked file's text, so a chip says "linked", never "verified".
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AlertTriangle, ChevronDown, ChevronRight, ExternalLink, FileText } from "lucide-react";
import { type NodeRendererProps, type RowRendererProps, Tree, type TreeApi } from "react-arborist";
import { fetchOnboarding, getRepoDocs, getRepoDocsPage } from "../../api";
import { INPUT } from "../../components/card-parts";
import ErrorState from "../../components/ErrorState";
import Markdown from "../../components/Markdown";
import { Badge } from "@/components/ui/badge";
import { relativeTime } from "../../format";
import type { OnboardingChecklist, RepoConnection, RepoDocsIndex, RepoDocsLink, RepoDocsPage, RepoDocsPageSummary } from "../../types";
import { RepoProfileEditor } from "./onboarding";
import { repoLabel } from "./repos";
import { LINE, WARN } from "./ui";

const PROFILE_KEY = "profile";
const CROSS_REPO_PREFIX = "repo-docs:";
// A `[path]` / `[path#Name]` source marker in a line — the chips below the line replace it.
const MARKER = /\s*\[[^\[\]\s#()]+(?:#[^\[\]\s()]+)?\](?!\()/g;

// Only a GitHub connection has a file URL we can build; every other provider shows the path.
function fileHref(index: RepoDocsIndex, commitSha: string | null, path: string): string | null {
  const url = (index.remote_url ?? "").trim().replace(/\.git$/, "").replace(/\/+$/, "");
  if (index.provider !== "github" || !/^https:\/\/github\.com\/[^/]+\/[^/]+$/.test(url) || !commitSha) return null;
  return `${url}/blob/${commitSha}/${path.split("/").map(encodeURIComponent).join("/")}`;
}

function LinkChip({ link, href }: { link: RepoDocsLink; href: string | null }) {
  const crossRepo = link.target_path.startsWith(CROSS_REPO_PREFIX);
  const base = link.target_kind === "route" ? link.target_path : link.target_path.split("/").pop() || link.target_path;
  const label = crossRepo ? "another repository's docs" : link.target_name ? `${base} · ${link.target_name}` : base;
  const title = crossRepo
    ? "Documented in another repository's repo docs"
    : link.target_kind === "file"
      ? link.target_path
      : `${link.target_path} — this name was found in the linked file's text`;
  const chip = "inline-flex items-center gap-1 rounded-sm border border-border bg-surface-sunken px-1.5 py-px font-mono text-xs";
  return (
    <span className="inline-flex items-center gap-1">
      {href ? (
        <a className={`${chip} text-accent hover:underline`} href={href} target="_blank" rel="noopener noreferrer" title={title}>
          <FileText className="size-3" aria-hidden />
          {label}
          <ExternalLink className="size-3" aria-hidden />
        </a>
      ) : (
        <span className={`${chip} text-fg`} title={title}>
          <FileText className="size-3" aria-hidden />
          {label}
        </span>
      )}
      {link.status === "stale" && <Badge tone="warning">Out of date</Badge>}
      {link.status === "unverified" && <Badge tone="neutral">Not linked to a file</Badge>}
    </span>
  );
}

function cells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split(/(?<!\\)\|/).map((c) => c.replace(MARKER, "").trim());
}

function chipsFor(index: RepoDocsIndex, page: RepoDocsPage, links: RepoDocsLink[]) {
  return links.map((l, j) => (
    <LinkChip key={j} link={l} href={l.target_path.startsWith(CROSS_REPO_PREFIX) ? null : fileHref(index, page.commit_sha, l.target_path)} />
  ));
}

// A markdown table is rendered row by row so each row keeps its own source chips.
function TableBlock({ rows, start, index, page, byLine }: { rows: string[]; start: number; index: RepoDocsIndex; page: RepoDocsPage; byLine: Map<number, RepoDocsLink[]> }) {
  const head = cells(rows[0]);
  const body = rows.slice(2);
  return (
    <div className="my-1 overflow-x-auto">
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr>
            {head.map((h, i) => (
              <th key={i} className="border-b border-border px-2 py-1 text-xs font-semibold text-muted">{h}</th>
            ))}
            <th className="border-b border-border px-2 py-1 text-xs font-semibold text-muted">Source</th>
          </tr>
        </thead>
        <tbody>
          {body.map((r, i) => (
            <tr key={i} className="align-top">
              {cells(r).map((c, k) => (
                <td key={k} className="border-b border-border px-2 py-1"><Markdown>{c}</Markdown></td>
              ))}
              <td className="border-b border-border px-2 py-1">
                <div className="flex flex-wrap gap-1">{chipsFor(index, page, byLine.get(start + 3 + i) ?? [])}</div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PageBody({ index, page }: { index: RepoDocsIndex; page: RepoDocsPage }) {
  const byLine = useMemo(() => {
    const m = new Map<number, RepoDocsLink[]>();
    for (const l of page.links) m.set(l.line_no, [...(m.get(l.line_no) ?? []), l]);
    return m;
  }, [page.links]);
  const lines = page.body_md.split("\n");
  const out: JSX.Element[] = [];
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    if (raw.trim().startsWith("|")) {
      let j = i;
      while (j < lines.length && lines[j].trim().startsWith("|")) j++;
      const rows = lines.slice(i, j);
      if (rows.length >= 2) {
        out.push(<TableBlock key={i} rows={rows} start={i} index={index} page={page} byLine={byLine} />);
        i = j - 1;
        continue;
      }
    }
    const links = byLine.get(i + 1) ?? [];
    const text = raw.replace(MARKER, "").trimEnd();
    // A line that is only its file's path ("- `backend/app/main.py`") is shown as its chip.
    const bare = text.replace(/^[-*]\s*/, "").replace(/`/g, "").trim();
    const onlyPath = links.length === 1 && bare === links[0].target_path;
    if (!text.trim() && links.length === 0) {
      out.push(<div key={i} className="h-2" />);
      continue;
    }
    out.push(
      <div key={i} className="min-w-0 text-sm">
        {!onlyPath && text.trim() && <Markdown>{text}</Markdown>}
        {links.length > 0 && (
          <div className={`flex flex-wrap gap-x-3 gap-y-1 ${onlyPath ? "pl-1" : "pb-1 pl-5"}`}>{chipsFor(index, page, links)}</div>
        )}
      </div>,
    );
  }
  return <div className="flex flex-col">{out}</div>;
}

type FolderRead = { page: RepoDocsPage } | { error: unknown };

// `known` (VD6): a folder page's read from the tab's map — `undefined` when the page is not a
// folder page (read it here), `null` while that read is still in flight (wait, never read twice).
function PageView({ orgId, repoId, index, pageKey, known }: { orgId: string; repoId: string; index: RepoDocsIndex; pageKey: string; known?: FolderRead | null }) {
  const [page, setPage] = useState<RepoDocsPage | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    setPage(null);
    setError(null);
    if (pageKey === PROFILE_KEY || known === null) return;
    if (known) {
      if ("page" in known) setPage(known.page);
      else setError(known.error);
      return;
    }
    let live = true;
    getRepoDocsPage(orgId, repoId, pageKey)
      .then((p) => live && setPage(p))
      .catch((e) => live && setError(e));
    return () => {
      live = false;
    };
  }, [orgId, repoId, pageKey, known]);

  if (pageKey === PROFILE_KEY) {
    return (
      <div className="flex flex-col gap-2">
        <p className={LINE}>Your project notes — your own document, nobody reviews it.</p>
        <RepoProfileEditor orgId={orgId} repoId={repoId} />
      </div>
    );
  }
  if (error) return <ErrorState error={error} />;
  if (!page) return <p className={LINE}>Loading…</p>;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        {page.status === "stale" && <Badge tone="warning">Out of date — the code changed since this was written</Badge>}
        {page.status === "failed" && <Badge tone="danger">Failed{page.error ? `: ${page.error}` : ""}</Badge>}
        {/* A page the close writes (`origin` close, e.g. decisions) is stored with no commit. */}
        {page.commit_sha && (
          <span className="text-xs text-muted">
            Written from commit <code>{page.commit_sha.slice(0, 7)}</code>
          </span>
        )}
      </div>
      <PageBody index={index} page={page} />
    </div>
  );
}

// ADR 0270 §3 (VD7–VD9, VD11): the tree is derived from the page list and the folder pages read so
// far. Rows exist only for pages, the one Workflows group, and the files a folder page links — a
// folder with no page never gets a row (Review Note 2), and a file sits under the page that links it,
// not under its own path (Review Note 3). Every page lands exactly once (Review Note 1).
export interface DocsNode {
  id: string;
  kind: "page" | "group" | "file";
  name: string;
  pageKey?: string;
  path?: string;
  commitSha?: string | null;
  mark?: "stale" | "failed" | "unverified";
  children?: DocsNode[];
}

const WORKFLOWS_GROUP = "group:workflows";
const LINK_RANK = { verified: 0, unverified: 1, stale: 2 } as const;
const byName = (a: DocsNode, b: DocsNode) => a.name.localeCompare(b.name);

function folderPath(p: RepoDocsPageSummary): string {
  return p.folder_path ?? p.page_key.replace(/^folders\//, "");
}

export function buildDocsTree(index: RepoDocsIndex, folderReads: Map<string, FolderRead>): DocsNode[] {
  const placed = new Set<string>();
  const pageNode = (p: RepoDocsPageSummary, name: string): DocsNode => {
    placed.add(p.page_key);
    return {
      id: p.page_key,
      kind: "page",
      name,
      pageKey: p.page_key,
      mark: p.status === "stale" ? "stale" : p.status === "failed" ? "failed" : undefined,
    };
  };
  const titled = (p: RepoDocsPageSummary) => pageNode(p, p.title.replace(/`/g, ""));
  const named = (key: string, name: string, childPrefix?: string): DocsNode | null => {
    const page = index.pages.find((p) => p.page_key === key);
    if (!page) return null;
    const node = pageNode(page, name);
    if (childPrefix) {
      const kids = index.pages.filter((p) => p.page_key.startsWith(childPrefix)).map(titled).sort(byName);
      if (kids.length > 0) node.children = kids;
    }
    return node;
  };

  const top: DocsNode[] = [];
  if (index.profile) top.push({ id: PROFILE_KEY, kind: "page", name: "Profile", pageKey: PROFILE_KEY });
  for (const node of [named("overview", "Overview"), named("entry-points", "Entry points"), named("contracts", "Contracts", "contracts/")]) {
    if (node) top.push(node);
  }
  const workflows = index.pages.filter((p) => p.kind === "workflow" && !placed.has(p.page_key)).map(titled).sort(byName);
  if (workflows.length > 0) top.push({ id: WORKFLOWS_GROUP, kind: "group", name: "Workflows", children: workflows });
  const decisions = named("decisions", "Decisions", "decisions/");
  if (decisions) top.push(decisions);

  // VD8: a folder page's parent is the folder page with the longest path that prefixes it.
  const folders = index.pages.filter((p) => p.kind === "folder" && !placed.has(p.page_key));
  const paths = folders.map(folderPath);
  const nodes = new Map<string, { node: DocsNode; subfolders: DocsNode[] }>();
  for (const p of folders) nodes.set(p.page_key, { node: titled(p), subfolders: [] });
  const roots: DocsNode[] = [];
  folders.forEach((p, i) => {
    const path = paths[i];
    let parent = -1;
    paths.forEach((q, j) => {
      if (j !== i && path.startsWith(q + "/") && (parent === -1 || q.length > paths[parent].length)) parent = j;
    });
    const entry = nodes.get(p.page_key)!;
    if (parent === -1) {
      entry.node.name = path;
      roots.push(entry.node);
    } else {
      entry.node.name = path.slice(paths[parent].length + 1);
      nodes.get(folders[parent].page_key)!.subfolders.push(entry.node);
    }
  });
  for (const p of folders) {
    const { node, subfolders } = nodes.get(p.page_key)!;
    // VD9: one row per distinct linked file; the worst link status wins (VD11).
    const read = folderReads.get(p.page_key);
    const files = new Map<string, DocsNode>();
    if (read && "page" in read) {
      for (const l of read.page.links) {
        if (l.target_kind !== "file" || l.target_path.startsWith(CROSS_REPO_PREFIX)) continue;
        const cur = files.get(l.target_path);
        if (cur && LINK_RANK[l.status] <= LINK_RANK[(cur.mark ?? "verified") as keyof typeof LINK_RANK]) continue;
        files.set(l.target_path, {
          id: `${p.page_key}::${l.target_path}`,
          kind: "file",
          name: l.target_path.split("/").pop() || l.target_path,
          path: l.target_path,
          commitSha: read.page.commit_sha,
          mark: l.status === "verified" ? undefined : l.status,
        });
      }
    }
    const kids = [...subfolders.sort(byName), ...[...files.values()].sort(byName)];
    if (kids.length > 0) node.children = kids;
  }
  top.push(...roots.sort(byName));

  const rest = index.pages.filter((p) => !placed.has(p.page_key)).map(titled).sort(byName);
  return [...top, ...rest];
}

function firstPageKey(nodes: DocsNode[]): string | null {
  for (const n of nodes) {
    if (n.pageKey) return n.pageKey;
    const inner = firstPageKey(n.children ?? []);
    if (inner) return inner;
  }
  return null;
}

// The ids of the rows above `key`, so the path to the selected page starts open (VD8).
function ancestorsOf(nodes: DocsNode[], key: string, trail: string[] = []): string[] | null {
  for (const n of nodes) {
    if (n.pageKey === key) return trail;
    const found = ancestorsOf(n.children ?? [], key, [...trail, n.id]);
    if (found) return found;
  }
  return null;
}

// One fixed-height slot, as in PartsTree: the row stays on one line and the name truncates.
const ROW = "flex h-full min-w-0 flex-nowrap items-center gap-1.5 rounded-sm px-1 text-sm";
const CHEVRON_SLOT = "inline-flex size-5 shrink-0 items-center justify-center";

function DocsRow({ node, style, index }: NodeRendererProps<DocsNode> & { index: RepoDocsIndex }) {
  const d = node.data;
  const href = d.kind === "file" && d.path ? fileHref(index, d.commitSha ?? "", d.path) : null;
  const active = d.kind === "page" && node.isSelected;
  return (
    <div style={style} className={`${ROW} ${active ? "bg-accent-soft text-accent-fg" : d.kind === "file" ? "" : "hover:bg-surface-sunken"}`}>
      {node.isInternal ? (
        <button
          type="button"
          className={`${CHEVRON_SLOT} cursor-pointer border-0 bg-transparent p-0 text-muted`}
          aria-label={node.isOpen ? `Collapse ${d.name}` : `Expand ${d.name}`}
          onClick={(e) => {
            e.stopPropagation();
            node.toggle();
          }}
        >
          {node.isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
      ) : (
        <span className={CHEVRON_SLOT} />
      )}
      {d.kind === "file" ? (
        href ? (
          <a className="min-w-0 truncate font-mono text-xs text-accent hover:underline" href={href} target="_blank" rel="noopener noreferrer" title={d.path}>
            {d.name}
          </a>
        ) : (
          <span className="min-w-0 truncate font-mono text-xs text-fg" title={d.path}>
            {d.name}
          </span>
        )
      ) : (
        <span className={`min-w-0 truncate ${d.kind === "group" ? "font-medium" : ""}`} title={d.name}>
          {d.name}
        </span>
      )}
      {d.mark && (
        <span className="ml-auto shrink-0">
          {d.mark === "stale" && <Badge tone="warning">Out of date</Badge>}
          {d.mark === "failed" && <Badge tone="danger">Failed</Badge>}
          {d.mark === "unverified" && <Badge tone="neutral">Not linked to a file</Badge>}
        </span>
      )}
    </div>
  );
}

// A file row is a link (or plain text), never a selection — only page and group rows react to a click.
function DocsRowWrapper({ node, innerRef, attrs, children }: RowRendererProps<DocsNode>) {
  return (
    <div {...attrs} ref={innerRef} onClick={node.data.kind === "file" ? undefined : node.handleClick}>
      {children}
    </div>
  );
}

const ROW_HEIGHT = 30;

function DocsTree({ index, nodes, selected, onPick }: { index: RepoDocsIndex; nodes: DocsNode[]; selected: string | null; onPick: (key: string) => void }) {
  const treeRef = useRef<TreeApi<DocsNode> | undefined>(undefined);
  const [initialOpen] = useState(() => Object.fromEntries((selected ? ancestorsOf(nodes, selected) ?? [] : []).map((id) => [id, true])));
  // The box is as tall as the rows on show, so a closed tree leaves no empty space under it.
  const [visible, setVisible] = useState(nodes.length);
  const measure = () => {
    requestAnimationFrame(() => setVisible(treeRef.current?.visibleNodes.length ?? nodes.length));
  };
  useEffect(measure, [nodes]);
  // Keyboard: Enter or Space opens a page (also one with children, where the library's Space only
  // toggles) and Enter on a file row opens its link; arrows still move and expand.
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const focused = treeRef.current?.focusedNode;
    const d = focused?.data;
    if (!focused || !d) return;
    if (d.kind === "file") {
      const href = e.key === "Enter" && d.path ? fileHref(index, d.commitSha ?? null, d.path) : null;
      if (href) window.open(href, "_blank", "noopener,noreferrer");
    } else if (d.kind === "group") {
      focused.toggle();
    } else if (d.pageKey) {
      onPick(d.pageKey);
    }
    e.preventDefault();
    e.stopPropagation();
  };
  return (
    <div onKeyDownCapture={onKey}>
    <Tree<DocsNode>
      ref={treeRef}
      data={nodes}
      openByDefault={false}
      initialOpenState={initialOpen}
      selection={selected ?? undefined}
      width="100%"
      height={Math.min(720, Math.max(ROW_HEIGHT, visible * ROW_HEIGHT))}
      rowHeight={ROW_HEIGHT}
      indent={16}
      renderRow={DocsRowWrapper}
      disableDrag
      disableDrop
      disableMultiSelection
      disableDeselectOnClick
      aria-label="Repo docs pages"
      onToggle={measure}
      onActivate={(node) => {
        if (node.data.kind === "group") node.toggle();
        else if (node.data.pageKey) onPick(node.data.pageKey);
      }}
    >
      {(props) => <DocsRow {...props} index={index} />}
    </Tree>
    </div>
  );
}

type IndexRead = RepoDocsIndex | { error: unknown };

// VD3: a repo with nothing to show says why in its option text.
function optionSuffix(read: IndexRead | undefined): string {
  if (!read || "error" in read || read.pages.length > 0 || read.profile) return "";
  if (read.status === "queued" || read.status === "running") return " — reading";
  if (read.step?.status === "error") return " — read failed";
  if (!read.read) return " — not read yet";
  return " — no repo docs yet";
}

// VD5: the page shown when the address names none, or names one this repo does not have.
function defaultPage(index: RepoDocsIndex, nodes: DocsNode[]): string | null {
  return index.pages.find((p) => p.page_key === "overview")?.page_key ?? (index.profile ? PROFILE_KEY : firstPageKey(nodes));
}

function hasPage(index: RepoDocsIndex, key: string | null): key is string {
  return key === PROFILE_KEY ? !!index.profile : index.pages.some((p) => p.page_key === key);
}

// ADR 0270: Product → Repo docs. One reader for every repository, chosen in a dropdown; the repo
// and the page live in the address (VD4). Defaults are derived, never written back — writing one
// before the repo's index arrives would turn a shared link into Overview (Review Note 5).
export function RepoDocsTab({ orgId, repos }: { orgId: string; repos: RepoConnection[] }) {
  const [params, setParams] = useSearchParams();
  const [indexes, setIndexes] = useState<Record<string, IndexRead>>({});
  const [checklist, setChecklist] = useState<{ repoId: string; value: OnboardingChecklist } | null>(null);
  // VD6: every folder page of a picked repo, read once per visit, by repo id then page key.
  const [folderReads, setFolderReads] = useState<Record<string, Map<string, FolderRead>>>({});
  const folderReadsStarted = useRef(new Set<string>());
  const repoIds = repos.map((r) => r.id).join(",");

  // VD6: every repo's page list, in parallel, once per visit.
  useEffect(() => {
    let live = true;
    for (const id of repoIds ? repoIds.split(",") : []) {
      getRepoDocs(orgId, id)
        .then((d) => live && setIndexes((m) => ({ ...m, [id]: d })))
        .catch((e) => live && setIndexes((m) => ({ ...m, [id]: { error: e } })));
    }
    return () => {
      live = false;
    };
  }, [orgId, repoIds]);

  const repo = repos.find((r) => r.id === params.get("repo")) ?? repos[0];
  const repoId = repo?.id;

  // VD11: the "Read <time>" line uses the card's source — the onboarding checklist.
  useEffect(() => {
    if (!repoId) return;
    let live = true;
    fetchOnboarding(orgId, repoId)
      .then((c) => live && setChecklist({ repoId, value: c }))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [orgId, repoId]);

  const repoIndex = repoId ? indexes[repoId] : undefined;
  useEffect(() => {
    if (!repoId || !repoIndex || "error" in repoIndex || folderReadsStarted.current.has(repoId)) return;
    folderReadsStarted.current.add(repoId);
    for (const p of repoIndex.pages.filter((x) => x.kind === "folder")) {
      const done = (r: FolderRead) =>
        setFolderReads((m) => ({ ...m, [repoId]: new Map(m[repoId] ?? []).set(p.page_key, r) }));
      getRepoDocsPage(orgId, repoId, p.page_key).then((page) => done({ page }), (error) => done({ error }));
    }
  }, [orgId, repoId, repoIndex]);

  const write = (change: (next: URLSearchParams) => void) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        change(next);
        return next;
      },
      { replace: true },
    );

  if (!repo) return <p className={LINE}>Connect a repository on the Repositories tab to see its repo docs.</p>;

  const read = indexes[repo.id];
  const shown = checklist?.repoId === repo.id ? checklist.value : null;
  const readAt = shown?.status === "succeeded" ? shown.last_reindexed_at : null;
  return (
    <div className="flex flex-col gap-3" aria-label="Repo docs">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <label className="flex min-w-0 items-center gap-2 text-sm font-medium text-fg">
          Repository
          <select
            className={`${INPUT} min-w-0 max-w-full`}
            value={repo.id}
            onChange={(e) =>
              write((next) => {
                next.set("repo", e.target.value);
                next.delete("page");
              })
            }
          >
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {repoLabel(r.remote_url)}
                {optionSuffix(indexes[r.id])}
              </option>
            ))}
          </select>
        </label>
        {readAt && <span className="text-xs text-muted">Read {relativeTime(readAt)}</span>}
      </div>
      {!read ? (
        <p className={LINE}>Loading repo docs…</p>
      ) : "error" in read ? (
        <ErrorState error={read.error} />
      ) : (
        <RepoDocsReader
          key={repo.id}
          orgId={orgId}
          repoId={repo.id}
          index={read}
          folderReads={folderReads[repo.id]}
          pageParam={params.get("page")}
          onPick={(key) => write((next) => next.set("page", key))}
        />
      )}
    </div>
  );
}

function RepoDocsReader({
  orgId,
  repoId,
  index,
  folderReads,
  pageParam,
  onPick,
}: {
  orgId: string;
  repoId: string;
  index: RepoDocsIndex;
  folderReads: Map<string, FolderRead> | undefined;
  pageParam: string | null;
  onPick: (key: string) => void;
}) {
  const reads = useMemo(() => folderReads ?? new Map<string, FolderRead>(), [folderReads]);
  const nodes = useMemo(() => buildDocsTree(index, reads), [index, reads]);
  const selected = hasPage(index, pageParam) ? pageParam : defaultPage(index, nodes);
  const selectedIsFolder = index.pages.some((p) => p.page_key === selected && p.kind === "folder");
  const failed = index.step?.status === "error";
  const reading = index.status === "queued" || index.status === "running";
  const empty = index.pages.length === 0 && !index.profile;
  return (
    <div className="flex flex-col gap-3">
      {failed && (
        <p className={WARN}>
          <AlertTriangle className="size-4 text-warning" aria-hidden />
          Repo docs couldn't be written: {index.step?.error ?? "unknown error"}
        </p>
      )}
      {empty ? (
        <p className={LINE}>
          {!index.read
            ? reading
              ? "This repository is being read — repo docs appear when it finishes."
              : "Repo docs appear after this repository is read"
            : failed
              ? "The previous docs, if any, are kept — re-read to try again."
              : "This repository was read before repo docs existed — re-read it to write them."}
        </p>
      ) : (
        <div className="grid gap-4 md:grid-cols-[18rem_minmax(0,1fr)]">
          <nav aria-label="Repo docs tree" className="min-w-0">
            <DocsTree index={index} nodes={nodes} selected={selected} onPick={onPick} />
          </nav>
          <div className="min-w-0">
            {selected && (
              <PageView
                orgId={orgId}
                repoId={repoId}
                index={index}
                pageKey={selected}
                known={selectedIsFolder ? reads.get(selected) ?? null : undefined}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
