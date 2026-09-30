// The repo docs reader (unit U41, ADR 0232 §4, phase-b/84 VD13): what each part of one
// repository's code does, every line linked to the file it came from. Read-only — the pages are
// written by the read itself; only the Profile is editable, through its own editor. A `name` link
// means the name was found in the linked file's text, so a chip says "linked", never "verified".
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, ExternalLink, FileText } from "lucide-react";
import { getRepoDocs, getRepoDocsPage } from "../../api";
import ErrorState from "../../components/ErrorState";
import Markdown from "../../components/Markdown";
import { Badge } from "@/components/ui/badge";
import type { RepoDocsIndex, RepoDocsLink, RepoDocsPage, RepoDocsPageSummary } from "../../types";
import { RepoProfileEditor } from "./onboarding";
import { LINE, WARN } from "./ui";

const PROFILE_KEY = "profile";
const CROSS_REPO_PREFIX = "repo-docs:";
const SECTIONS: { title: string; kind: RepoDocsPageSummary["kind"] }[] = [
  { title: "Overview", kind: "overview" },
  { title: "Entry points", kind: "entry_points" },
  { title: "Contracts", kind: "contracts" },
  { title: "Folders", kind: "folder" },
  { title: "Workflows", kind: "workflow" },
  { title: "Decisions", kind: "decisions" },
];
// A `[path]` / `[path#Name]` source marker in a line — the chips below the line replace it.
const MARKER = /\s*\[[^\[\]\s#()]+(?:#[^\[\]\s()]+)?\](?!\()/g;

// Only a GitHub connection has a file URL we can build; every other provider shows the path.
function fileHref(index: RepoDocsIndex, commitSha: string, path: string): string | null {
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

function PageView({ orgId, repoId, index, pageKey }: { orgId: string; repoId: string; index: RepoDocsIndex; pageKey: string }) {
  const [page, setPage] = useState<RepoDocsPage | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    setPage(null);
    setError(null);
    if (pageKey === PROFILE_KEY) return;
    getRepoDocsPage(orgId, repoId, pageKey).then(setPage).catch(setError);
  }, [orgId, repoId, pageKey]);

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
        <span className="text-xs text-muted">
          Written from commit <code>{page.commit_sha.slice(0, 7)}</code>
        </span>
      </div>
      <PageBody index={index} page={page} />
    </div>
  );
}

export function RepoDocs({ orgId, repoId }: { orgId: string; repoId: string }) {
  const [index, setIndex] = useState<RepoDocsIndex | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    getRepoDocs(orgId, repoId)
      .then((d) => {
        setIndex(d);
        setSelected((cur) => cur ?? d.pages.find((p) => p.kind === "overview")?.page_key ?? (d.profile ? PROFILE_KEY : d.pages[0]?.page_key ?? null));
      })
      .catch(setError);
  }, [orgId, repoId]);

  if (error) return <ErrorState error={error} />;
  if (!index) return <p className={LINE}>Loading repo docs…</p>;

  const failed = index.step?.status === "error";
  const reading = index.status === "queued" || index.status === "running";
  const empty = index.pages.length === 0 && !index.profile;
  return (
    <div className="flex flex-col gap-3" aria-label="Repo docs">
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
        <div className="grid gap-4 md:grid-cols-[15rem_minmax(0,1fr)]">
          <nav aria-label="Repo docs pages" className="flex flex-col gap-3">
            {index.profile && (
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
                <PageButton label="Profile" active={selected === PROFILE_KEY} onClick={() => setSelected(PROFILE_KEY)} />
              </ul>
            )}
            {SECTIONS.map(({ title, kind }) => {
              const pages = index.pages.filter((p) => p.kind === kind);
              if (pages.length === 0) return null;
              return (
                <div key={kind} className="flex flex-col gap-0.5">
                  {(kind === "folder" || kind === "workflow" || pages.length > 1) && (
                    <span className="text-xs font-semibold uppercase tracking-wide text-muted">{title}</span>
                  )}
                  <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
                    {pages.map((p) => (
                      <PageButton
                        key={p.page_key}
                        label={kind === "folder" || kind === "workflow" ? p.title.replace(/`/g, "") : title}
                        stale={p.status === "stale"}
                        active={selected === p.page_key}
                        onClick={() => setSelected(p.page_key)}
                      />
                    ))}
                  </ul>
                </div>
              );
            })}
          </nav>
          <div className="min-w-0">
            {selected && <PageView orgId={orgId} repoId={repoId} index={index} pageKey={selected} />}
          </div>
        </div>
      )}
    </div>
  );
}

function PageButton({ label, active, stale, onClick }: { label: string; active: boolean; stale?: boolean; onClick: () => void }) {
  return (
    <li>
      <button
        type="button"
        onClick={onClick}
        aria-current={active ? "page" : undefined}
        className={`flex w-full items-center justify-between gap-2 rounded-sm px-2 py-1 text-left text-sm ${
          active ? "bg-accent-soft text-accent-fg" : "text-fg hover:bg-surface-sunken"
        }`}
      >
        <span className="min-w-0 break-words">{label}</span>
        {stale && <Badge tone="warning">Out of date</Badge>}
      </button>
    </li>
  );
}
