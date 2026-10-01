import { useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronRight } from "lucide-react";
import { type NodeRendererProps, type RowRendererProps, Tree, type TreeApi } from "react-arborist";
import type { OnboardingChecklist, PartItem, ProductFolder, ProfileAnswer, RepoConnection } from "../../types";
import { repoLabel } from "./repos";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { INPUT, SubHeading } from "../../components/card-parts";
import ErrorState from "../../components/ErrorState";
import { LINE } from "./ui";

// One fixed-height virtualised slot (react-arborist positions rows by `rowHeight`): the row
// must stay on one line and the name truncates, or it overlaps the row beneath (D7).
const ROW = "flex h-full min-w-0 flex-nowrap items-center gap-1.5 border-b border-border";
const CHEVRON_SLOT = "inline-flex size-5 shrink-0 items-center justify-center";
// Grey helper text kept inside a fixed-height row (no bottom margin, unlike a paragraph).
const HINT = "text-sm text-muted";

// ADR 0141 §1's eight roles (widened from four by the 2026-09-18 amendment), plus the
// absence of one. "no label" is stored as the item simply not being there — there is no
// ninth role, and an unlabelled node is not an answer about that node.
export const PART_ROLES = [
  "backend",
  "frontend",
  "database",
  "deploy",
  "docs",
  "tests",
  "config",
  "other",
] as const;

export function nodeKey(repoUrl: string, path: string): string {
  return `${repoLabel(repoUrl)}::${path}`;
}

// unit U4 (ADR 0142 §2, VD5): whether one item counts as still a suggestion. Absent
// `produced_by` reads as `auto` — pre-U4 items and the AI's own proposals never set it.
export function isAutoItem(item: PartItem | undefined): boolean {
  return !!item && item.produced_by !== "human";
}

// A stored `remote_url` may still carry a credential in its userinfo (unit X3). The
// label never shows one, and neither does anything we write back into `parts`.
export function cleanRemoteUrl(url: string): string {
  return url.replace(/^([a-zA-Z][\w+.-]*:\/\/)[^/@]*@/, "$1");
}

// ADR 0157 §3: one stored answer's value, as stored — JSON-encoded (ADR 0071 §5). Same
// never-throw-out-of-a-render rule as `parsePartItems` below; a value we cannot parse falls
// back to the raw string rather than hiding the proposal that is blocking the step.
export function parseAnswerValue(answer: ProfileAnswer | undefined): unknown {
  if (!answer?.value_json) return null;
  try {
    return JSON.parse(answer.value_json);
  } catch {
    return answer.value_json;
  }
}

export function parsePartItems(answer: ProfileAnswer | undefined): PartItem[] {
  if (!answer?.value_json) return [];
  try {
    const parsed = JSON.parse(answer.value_json);
    if (!Array.isArray(parsed)) return [];
    return (parsed as PartItem[]).filter((i) => i && typeof i.repo_url === "string");
  } catch {
    // An "I don't know" answer stores a sentinel, not a list — never throw out of a
    // render because of what is in one stored value.
    return [];
  }
}

export function parseJsonList(raw: string | null | undefined): string[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

// One node's label: the chip that says what it is, the select that changes it, and
// (unit U4, VD5) its own Confirm when the item is still `auto` — confirming one node no
// longer confirms the whole tree (Review Note 2 is now about the POST shape, not the
// confirm granularity).
export function PartLabel({
  nodeName,
  role,
  auto,
  busy,
  onChange,
  onConfirm,
}: {
  nodeName: string;
  role: string | null;
  auto: boolean;
  busy: boolean;
  onChange: (role: string) => void;
  onConfirm: () => void;
}) {
  return (
    <span className="ml-auto inline-flex shrink-0 flex-nowrap items-center gap-1.5">
      {/* P1: the select already carries the value — the chip would just repeat it, so it
          shows only for `auto`, where "suggested" is information the select doesn't carry. */}
      {role && auto && (
        <Badge className="gap-1.5 px-[9px] py-0.5">
          <span className="size-1.5 shrink-0 rounded-full bg-current" aria-hidden />
          {role} · suggested
        </Badge>
      )}
      <select
        className={`${INPUT} h-7 max-w-40 py-0`}
        aria-label={`Label for ${nodeName}`}
        value={role ?? ""}
        disabled={busy}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">{role ? "Remove label" : "no label"}</option>
        {PART_ROLES.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>
      {role && auto && (
        <Button size="sm" aria-label={`Confirm ${nodeName}`} disabled={busy} onClick={onConfirm}>
          Confirm
        </Button>
      )}
    </span>
  );
}

// unit U4 (ADR 0142 §5, VD8/VD9): the node shape `react-arborist` renders. One
// top-level entry per connected repo (the product itself stays a static label above
// the tree, as it always rendered — an inert header, not something to expand or
// collapse). Folders nest by splitting `path` on "/" — never by `depth === 1` /
// `depth === 2` (Review Note 4's sibling defect: the report is three levels deep now,
// and this component must not re-impose a cap of its own). A repo with nothing to show
// (not read / folders absent / folders `[]`) gets one synthesized "message" leaf
// instead of a folder subtree — VD6's three states, told apart from the *raw* checklist,
// never from a `?? []` that would erase the absent/empty distinction (Review Note 5).
export type PartsNodeKind = "repo" | "folder" | "message";

export interface PartsTreeNode {
  id: string;
  kind: PartsNodeKind;
  name: string;
  repoUrl: string;
  path: string;
  folderCount?: number;
  levelCount?: number;
  truncated?: boolean;
  totalFolders?: number;
  message?: string;
  reReadLink?: boolean;
  children?: PartsTreeNode[];
}

export function buildFolderNodes(repoUrl: string, folders: ProductFolder[]): PartsTreeNode[] {
  const byPath = new Map<string, PartsTreeNode>();
  for (const folder of folders) {
    if (byPath.has(folder.path)) continue;
    byPath.set(folder.path, {
      id: nodeKey(repoUrl, folder.path),
      kind: "folder",
      name: folder.path.split("/").pop() ?? folder.path,
      repoUrl,
      path: folder.path,
    });
  }
  const roots: PartsTreeNode[] = [];
  for (const folder of folders) {
    const node = byPath.get(folder.path);
    if (!node) continue;
    const slash = folder.path.lastIndexOf("/");
    const parent = slash === -1 ? null : byPath.get(folder.path.slice(0, slash));
    if (parent) (parent.children ??= []).push(node);
    else roots.push(node);
  }
  return roots;
}

// D6: the tree's filter rule, named once — the zero-result message and react-arborist's
// own `searchMatch` have to agree, or the tree can be empty while the page says it isn't.
export function folderMatches(node: PartsTreeNode, term: string): boolean {
  return node.kind === "folder" && node.path.toLowerCase().includes(term.toLowerCase());
}

export function countMatches(nodes: PartsTreeNode[] | undefined, term: string): number {
  if (!nodes) return 0;
  return nodes.reduce((n, node) => n + (folderMatches(node, term) ? 1 : 0) + countMatches(node.children, term), 0);
}

export function countTreeNodes(nodes: PartsTreeNode[] | undefined): number {
  if (!nodes) return 0;
  return nodes.reduce((sum, n) => sum + 1 + countTreeNodes(n.children), 0);
}

// P3: the user's exact confusion — a labelled folder gives no sign that a folder below
// it can carry its own (narrower) label. This only checks presence, never picks a
// winner between an ancestor and a descendant label — that precedence is a product
// decision nobody has made (Step 0 of the review), not something to invent here.
export function hasLabelledDescendant(node: PartsTreeNode, byNode: Map<string, PartItem>): boolean {
  if (!node.children) return false;
  return node.children.some(
    (child) =>
      (child.kind === "folder" && !!byNode.get(nodeKey(child.repoUrl, child.path))?.role) ||
      hasLabelledDescendant(child, byNode),
  );
}

// Spec phase-b/91 VD5 (ADR 0244 §4): the same walk the other way. A labelled folder with a labelled
// ancestor in the same repository folds into the outermost one — it gets no block of its own. The
// repository root ("") counts as an ancestor of everything, as it does on the server.
export function foldsInto(node: PartsTreeNode, byNode: Map<string, PartItem>): string | null {
  if (node.kind !== "folder" || !byNode.get(nodeKey(node.repoUrl, node.path))?.role) return null;
  const segments = node.path.split("/").filter(Boolean);
  for (let i = 0; i < segments.length; i += 1) {
    const prefix = segments.slice(0, i).join("/");
    if (byNode.get(nodeKey(node.repoUrl, prefix))?.role) return prefix === "" ? repoLabel(node.repoUrl) : prefix;
  }
  return null;
}

// One row: the chevron (internal nodes only), the name, the per-repo "N folders · D
// levels" header and truncation note (repo nodes only), and the label + per-node
// Confirm (repo and folder nodes — a message leaf carries neither).
export function PartsTreeRow({
  node,
  style,
  orgId,
  byNode,
  savingKey,
  onLabelChange,
  onConfirm,
}: NodeRendererProps<PartsTreeNode> & {
  orgId: string;
  byNode: Map<string, PartItem>;
  // D8: the node currently being saved, not a tree-wide flag — saving one label used to
  // disable every control on every row.
  savingKey: string | null;
  onLabelChange: (repoUrl: string, path: string, role: string) => void;
  onConfirm: (repoUrl: string, path: string) => void;
}) {
  const data = node.data;

  if (data.kind === "message") {
    return (
      <div style={style} className={ROW}>
        <span className={CHEVRON_SLOT} />
        <span className={`${HINT} m-0`}>
          {data.message}
          {data.reReadLink && (
            <>
              {" "}
              <Link to={`/orgs/${orgId}/product?tab=repos`}>Re-read this repository</Link>
            </>
          )}
        </span>
      </div>
    );
  }

  const key = nodeKey(data.repoUrl, data.path);
  const item = byNode.get(key);
  const busy = savingKey === key;
  const nodeName = data.kind === "repo" ? data.name : `${repoLabel(data.repoUrl)}/${data.path}`;
  const foldedInto = foldsInto(data, byNode);

  return (
    <div style={style} className={ROW}>
      {node.isInternal ? (
        <button
          type="button"
          className={`${CHEVRON_SLOT} cursor-pointer border-0 bg-transparent p-0 text-muted`}
          aria-label={node.isOpen ? `Collapse ${nodeName}` : `Expand ${nodeName}`}
          onClick={() => node.toggle()}
        >
          {node.isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
      ) : (
        <span className={CHEVRON_SLOT} />
      )}
      <span className={`min-w-0 truncate font-mono text-sm ${data.kind === "repo" ? "font-semibold" : ""}`}>
        {data.name}
      </span>
      {data.kind === "repo" && data.folderCount != null && (
        <span className={`${HINT} mx-1.5 min-w-0 shrink truncate max-[480px]:hidden`}>
          {data.folderCount} {data.folderCount === 1 ? "folder" : "folders"} · {data.levelCount}{" "}
          {data.levelCount === 1 ? "level" : "levels"}
          {data.truncated ? ` · showing the first ${data.folderCount} of ${data.totalFolders} folders` : ""}
        </span>
      )}
      {foldedInto && (
        <span className={`${HINT} shrink-0 max-[480px]:hidden`}>
          folds into <span className="font-mono">{foldedInto}</span> — remove that label to make two parts
        </span>
      )}
      {!!item?.role && hasLabelledDescendant(data, byNode) && (
        <span
          className={`${HINT} shrink-0 cursor-help max-[480px]:hidden`}
          title="Folders below can carry their own label — that label is what applies to them."
          aria-label="Folders below can carry their own label"
        >
          ⓘ
        </span>
      )}
      <PartLabel
        nodeName={nodeName}
        role={item?.role ?? null}
        auto={isAutoItem(item)}
        busy={busy}
        onChange={(role) => onLabelChange(data.repoUrl, data.path, role)}
        onConfirm={() => onConfirm(data.repoUrl, data.path)}
      />
    </div>
  );
}

// unit U4 (VD8): react-arborist's own row is the actually-focused, tabIndex(-1) DOM
// node — an ANCESTOR of the `<select>`/Confirm button our own `NodeRenderer` returns,
// not a sibling. Its container intercepts a bare Tab there and jumps focus straight
// past the whole tree (`getFocusable` explicitly excludes everything inside it) —
// fine for a tree with no inline controls, but VD8 promises the per-row `<select>`
// "stays an ordinary focusable form control", and U3 tasks/05 criterion 9's
// Tab-to-select sequence must not regress. Stopping the bubble *here*, on the row
// itself rather than on our nested content, lets the browser's default Tab order run
// inside the row instead of being hijacked.
export function PartsTreeRowWrapper<T>({ node, innerRef, attrs, children }: RowRendererProps<T>) {
  return (
    <div
      {...attrs}
      ref={innerRef}
      onFocus={(e) => e.stopPropagation()}
      onClick={node.handleClick}
      onKeyDown={(e) => {
        if (e.key === "Tab") e.stopPropagation();
      }}
    >
      {children}
    </div>
  );
}

// ADR 0141 §1: the tree's labels are *labels*. **Nothing here reaches indexing,
// `scan_root` or `build_map`** (Review Note 1/3): changing a label posts the `parts`
// answer and nothing else, and the whole repository is always read whatever the tree
// says. unit U4 (VD7): the caller no longer gates this component on `all_read` — it
// renders for whatever repos are already read; the questions section keeps that gate.
export function ProductPartsTree({
  orgId,
  productName,
  repos,
  reposError,
  onboarding,
  onboardingErrors,
  partsAnswer,
  onSave,
  onSkipTree,
}: {
  orgId: string;
  productName: string;
  repos: RepoConnection[];
  reposError: unknown;
  onboarding: Record<string, OnboardingChecklist | undefined>;
  onboardingErrors: Record<string, unknown>;
  partsAnswer: ProfileAnswer | undefined;
  onSave: (items: PartItem[]) => Promise<void>;
  /** unit U5 (VD13, Review Note 9): moves focus past the tree to what follows it in step
   * 2's card — never just a scroll, so a keyboard user's focus doesn't stay stranded inside
   * the tree. (The stepper sits above the tree since ADR 0164, so it is no longer the target.) */
  onSkipTree: () => void;
}) {
  const [filter, setFilter] = useState("");
  // D8: a save's outcome belongs in this card — `actionError` renders under the page
  // header, four cards above a box that scrolls on its own, so a 403 or 422 on a label
  // change was simply never seen.
  const [saveError, setSaveError] = useState<unknown>(null);
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const treeRef = useRef<TreeApi<PartsTreeNode> | undefined>(undefined);

  const items = useMemo(() => parsePartItems(partsAnswer), [partsAnswer]);
  const byNode = useMemo(() => {
    const map = new Map<string, PartItem>();
    for (const item of items) map.set(nodeKey(item.repo_url, item.path ?? ""), item);
    return map;
  }, [items]);

  // A label change *is* answering the `parts` fact (ADR 0141 §1), so it posts the whole
  // value — `parts` is one answer row, not a row per part (Review Note 2). "no label"
  // removes the item. unit U4 (VD5): a hand-set label is never a suggestion.
  async function save(key: string, next: PartItem[]) {
    setSavingKey(key);
    setSaveError(null);
    try {
      await onSave(next);
    } catch (e) {
      setSaveError(e);
    } finally {
      setSavingKey(null);
    }
  }

  function setRole(repoUrl: string, path: string, role: string) {
    const key = nodeKey(repoUrl, path);
    const next = items.filter((i) => nodeKey(i.repo_url, i.path ?? "") !== key);
    if (role) {
      const existing = byNode.get(key);
      next.push({
        ...(existing ?? {}),
        repo_url: cleanRemoteUrl(repoUrl),
        path,
        role,
        produced_by: "human",
      });
    }
    save(key, next);
  }

  // unit U4 (VD5): confirms exactly the one item at this node — every other item's
  // `produced_by` is left exactly as it was, and the whole value is still one POST.
  function confirmItem(repoUrl: string, path: string) {
    const key = nodeKey(repoUrl, path);
    const next = items.map((i) =>
      nodeKey(i.repo_url, i.path ?? "") === key ? { ...i, produced_by: "human" as const } : i,
    );
    save(key, next);
  }

  const data = useMemo<PartsTreeNode[]>(
    () =>
      repos.map((repo) => {
        const checklist = onboarding[repo.id];
        const mapBuilt = checklist?.steps?.map_built;
        const read = checklist?.status === "succeeded";
        const rawFolders = mapBuilt?.folders;

        let children: PartsTreeNode[];
        let folderCount: number | undefined;
        let levelCount: number | undefined;
        let truncated: boolean | undefined;
        let totalFolders: number | undefined;

        if (checklist === undefined && onboardingErrors[repo.id] != null) {
          // D1/D5: a checklist we could not read is not "not read yet" — that was the
          // page stating a fact it had discarded the evidence for.
          children = [
            {
              id: `${repo.id}::unreadable`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "We couldn't check this repository — reload to try again.",
            },
          ];
        } else if (!read) {
          children = [
            {
              id: `${repo.id}::not-read`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "not read yet",
            },
          ];
        } else if (rawFolders === undefined) {
          // VD6: absent means "not captured yet", not "nothing here" — the cheap fix is
          // a Re-read (ADR 0141 §3), offered right here rather than left implicit.
          children = [
            {
              id: `${repo.id}::absent`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "We haven't captured this repository's folders yet.",
              reReadLink: true,
            },
          ];
        } else if (rawFolders.length === 0) {
          children = [
            {
              id: `${repo.id}::empty`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "This repository has no sub-folders to label — label the whole repository above.",
            },
          ];
        } else {
          children = buildFolderNodes(repo.remote_url, rawFolders);
          folderCount = rawFolders.length;
          levelCount = rawFolders.reduce((max, f) => Math.max(max, f.depth), 0);
          truncated = !!mapBuilt?.folders_truncated;
          totalFolders = mapBuilt?.folders_total;
        }

        return {
          id: repo.id,
          kind: "repo",
          name: repoLabel(repo.remote_url),
          repoUrl: repo.remote_url,
          path: "",
          folderCount,
          levelCount,
          truncated,
          totalFolders,
          children,
        } satisfies PartsTreeNode;
      }),
    [repos, onboarding, onboardingErrors],
  );

  const rowHeight = 30;
  const nodeCount = useMemo(
    () => data.reduce((sum, repoNode) => sum + 1 + countTreeNodes(repoNode.children), 0),
    [data],
  );
  // P5: this box scrolls inside a page that already scrolls — raising the cap means a
  // small-to-medium tree sizes to its own content instead of nesting a scrollbar. A cap
  // stays because ADR 0142 allows up to 800 folders, where an uncapped tree is worse.
  const treeHeight = Math.min(720, Math.max(rowHeight, nodeCount * rowHeight));
  const term = filter.trim();
  const noMatches = term.length > 0 && countMatches(data, term) === 0;

  return (
    <section className="flex flex-col gap-2">
      <SubHeading>Your product&apos;s parts</SubHeading>
      <p className={LINE}>Label what each folder is: labels shape how we describe your product. Labels also decide which folders are read in full; the rest of the repository is still read.</p>
      {/* D8: the save's own outcome, in the block the save was made in. */}
      {saveError ? <ErrorState error={saveError} /> : null}
      {reposError ? (
        <ErrorState error={reposError} />
      ) : repos.length === 0 ? (
        <p className={LINE}>No repository is connected yet.</p>
      ) : (
        <>
          <a
            href="#skip-parts-tree-target"
            className="sr-only focus:not-sr-only focus:mb-2 focus:block focus:w-fit focus:rounded-sm focus:border focus:border-border focus:bg-surface focus:px-2 focus:py-1"
            onClick={(e) => {
              e.preventDefault();
              onSkipTree();
            }}
          >
            Skip the parts tree
          </a>
          <span className="text-sm font-semibold text-fg">{productName}</span>
          <div className="flex flex-wrap items-center gap-2">
            {/* D9: expanding and collapsing are view operations — they were gated on the
                label-save flag, so a network write blocked them for no reason. */}
            <Button variant="secondary" size="sm" onClick={() => treeRef.current?.openAll()}>
              Expand all
            </Button>
            <Button variant="secondary" size="sm" onClick={() => treeRef.current?.closeAll()}>
              Collapse all
            </Button>
            <input
              className={`${INPUT} min-w-0 flex-1 basis-52`}
              placeholder="Filter by folder path…"
              aria-label="Filter by folder path"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          {noMatches ? (
            <p className={LINE}>No folders match &ldquo;{term}&rdquo;.</p>
          ) : (
          <Tree<PartsTreeNode>
            ref={treeRef}
            data={data}
            openByDefault
            width="100%"
            height={treeHeight}
            rowHeight={rowHeight}
            indent={20}
            renderRow={PartsTreeRowWrapper}
            disableDrag
            disableDrop
            disableMultiSelection
            aria-label={`${productName} parts`}
            searchTerm={filter}
            searchMatch={(node, searchTerm) => folderMatches(node.data, searchTerm)}
          >
            {(nodeProps) => (
              <PartsTreeRow
                {...nodeProps}
                orgId={orgId}
                byNode={byNode}
                savingKey={savingKey}
                onLabelChange={setRole}
                onConfirm={confirmItem}
              />
            )}
          </Tree>
          )}
        </>
      )}
    </section>
  );
}
