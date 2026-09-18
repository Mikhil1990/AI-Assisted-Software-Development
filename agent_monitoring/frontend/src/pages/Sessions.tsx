import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, CircleDot, MessagesSquare } from "lucide-react";
import { fetchSessions } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { INPUT } from "../components/card-parts";
import { Badge } from "@/components/ui/badge";
import { relativeTime } from "../format";
import type { Session } from "../types";

// The digest's `files:` frontmatter is metadata for the doc bridge, not something to read.
export function stripFrontmatter(md: string): string {
  return md.replace(/^---\n[\s\S]*?\n---\n?/, "");
}

// What was learned, as plain text, from the digest the row already carries — no request per row.
// Frontmatter, headings and markdown marks are dropped; the first two lines are kept and clipped.
export function digestPreview(md: string | null): string | null {
  if (!md) return null;
  const body = stripFrontmatter(md);
  const lines = body
    .split(/\r?\n/)
    .filter((l) => !/^\s*#{1,6}\s/.test(l))
    .map((l) =>
      l
        .replace(/^\s*([-*+]|\d+\.|>)\s+/, "")
        .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
        .replace(/[*_`~]/g, "")
        .trim(),
    )
    .filter(Boolean);
  const text = lines.slice(0, 2).join(" ");
  if (!text) return null;
  return text.length > 200 ? `${text.slice(0, 199).trimEnd()}…` : text;
}

export default function Sessions() {
  const { orgId } = useParams<{ orgId: string }>();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [repo, setRepo] = useState("");
  const [actor, setActor] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchSessions({ repo: repo || undefined, actor: actor || undefined })
      .then((rows) => {
        setSessions(rows);
        setError(null);
      })
      .catch(setError)
      .finally(() => setLoading(false));
  }, [repo, actor]);

  const actorOptions = Array.from(new Set(sessions.map((s) => s.opened_by).filter((v): v is string => !!v))).sort();
  const repoOptions = Array.from(new Set(sessions.map((s) => s.repo))).sort();
  const open = sessions.filter((s) => !s.closed_at).length;
  const needCheck = sessions.filter((s) => s.closed_at && s.digest_markdown && !s.reviewed_by).length;

  return (
    <div className="flex max-w-[960px] flex-col gap-5">
      <h1 className="m-0 text-2xl font-semibold text-fg">Sessions</h1>
      {!loading && !error && sessions.length > 0 && (
        <p className="m-0 text-sm text-muted">
          {sessions.length} {sessions.length === 1 ? "session" : "sessions"} · {open} still open · {needCheck} to check
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <select aria-label="Repository" className={INPUT} value={repo} onChange={(e) => setRepo(e.target.value)}>
          <option value="">All repos</option>
          {repoOptions.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
        <select aria-label="Started by" className={INPUT} value={actor} onChange={(e) => setActor(e.target.value)}>
          <option value="">All actors</option>
          {actorOptions.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
      </div>

      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : sessions.length === 0 && !error ? (
        <div className="flex flex-col items-start gap-2 rounded-lg border border-border bg-surface p-6 shadow-1">
          <MessagesSquare className="size-5 text-muted" aria-hidden />
          <h2 className="m-0 text-md font-semibold text-fg">No sessions yet</h2>
          <p className="m-0 text-sm text-muted">A summary appears once agents have finished a piece of work.</p>
        </div>
      ) : (
        <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-lg border border-border bg-surface p-0 shadow-1">
          {sessions.map((session) => {
            const preview = digestPreview(session.digest_markdown);
            return (
              <li key={session.id} className="relative flex flex-col gap-1 px-4 py-3 hover:bg-surface-sunken">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <Link
                    to={`/orgs/${orgId}/sessions/${session.id}`}
                    className="min-w-0 truncate text-sm font-medium text-fg no-underline after:absolute after:inset-0 hover:underline"
                  >
                    {session.title}
                  </Link>
                  {session.closed_at ? (
                    <Badge tone="neutral">
                      <CheckCircle2 aria-hidden />
                      Closed
                    </Badge>
                  ) : (
                    <Badge tone="info">
                      <CircleDot aria-hidden />
                      Still open
                    </Badge>
                  )}
                  {session.reviewed_by && (
                    <Badge tone="success">
                      <CheckCircle2 aria-hidden />
                      Checked by {session.reviewed_by}
                    </Badge>
                  )}
                </div>
                <p className="m-0 text-sm text-muted">
                  {session.closed_at ? (preview ?? "Closed without a written summary.") : "Still open — nothing learned yet."}
                </p>
                <p className="m-0 text-xs text-faint" title={new Date(session.opened_at).toLocaleString()}>
                  {session.repo} · started {relativeTime(session.opened_at)} by {session.opened_by ?? "unknown"}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
