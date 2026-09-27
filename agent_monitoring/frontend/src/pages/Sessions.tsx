import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, CircleDot, MessagesSquare } from "lucide-react";
import { fetchOrgMembers, fetchSessions } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { Badge } from "@/components/ui/badge";
import { personaLabel } from "../copy";
import { relativeTime } from "../format";
import { useIdentity } from "../identity";
import { memberName, membersById } from "../members";
import type { OrgMember, RequestStage, Session, SessionRequest } from "../types";

// The digest's `files:` frontmatter is metadata for the doc bridge, not something to read.
export function stripFrontmatter(md: string): string {
  return md.replace(/^---\n[\s\S]*?\n---\n?/, "");
}

// The Sessions list's own coarse five-value stage (`RequestStage`), not the request page's seven.
const STAGE_LABEL: Record<RequestStage, string> = {
  request: "Request",
  scope: "Scope agreed",
  signoffs: "Sign-offs",
  built: "Built",
  closed: "Closed",
};

// Who the request waits on, from the server's data (the same claims/gates `yourTurn` reads):
// a named person when the pending step is assigned to one, else the persona's role.
function waitingLine(req: SessionRequest, members: Map<string, OrgMember>): string {
  if (!req.waiting_on) return req.status === "closed" ? "Done" : "";
  // spec phase-b/82 (ADR 0220 §1): a stage's signers act at once, so several can be waited on.
  const many = (req.waiting_on.personas?.length ?? 1) > 1;
  if (many) return `${req.note ? `${req.note} — ` : ""}Waiting on ${req.waiting_on.personas!.length} people`;
  const [userId] = req.waiting_on.user_ids;
  const who = userId
    ? memberName(members.get(userId), "someone")
    : `the ${personaLabel(req.waiting_on.persona).toLowerCase()}`;
  return `${req.note ? `${req.note} — ` : ""}Waiting on ${who}`;
}

export default function Sessions() {
  const { orgId } = useParams<{ orgId: string }>();
  const identity = useIdentity();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [members, setMembers] = useState<Map<string, OrgMember>>(new Map());
  const [mineOnly, setMineOnly] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchSessions()
      .then((rows) => {
        setSessions(rows);
        setError(null);
      })
      .catch(setError)
      .finally(() => setLoading(false));
    if (orgId) fetchOrgMembers(orgId).then((m) => setMembers(membersById(m))).catch(() => setMembers(new Map()));
  }, [orgId]);

  // Every request in flight, newest first (the server returns them so); a session with no
  // request behind it has nothing to show here.
  const requests = sessions.filter((s): s is Session & { request: SessionRequest } => !!s.request);
  const mine = requests.filter((s) => s.request.waiting_on?.user_ids.includes(identity.user_id ?? ""));
  const rows = mineOnly ? mine : requests;
  const open = requests.filter((s) => s.request.status === "open").length;

  return (
    <div className="flex max-w-[960px] flex-col gap-5">
      <h1 className="m-0 text-2xl font-semibold text-fg">Sessions</h1>
      {!loading && !error && requests.length > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <p className="m-0 text-sm text-muted">
            {requests.length} {requests.length === 1 ? "request" : "requests"} · {open} still open
          </p>
          <label className="inline-flex items-center gap-2 text-sm text-fg">
            <input type="checkbox" checked={mineOnly} onChange={(e) => setMineOnly(e.target.checked)} />
            Waiting on me ({mine.length})
          </label>
        </div>
      )}

      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : requests.length === 0 && !error ? (
        <div className="flex flex-col items-start gap-2 rounded-lg border border-border bg-surface p-6 shadow-1">
          <MessagesSquare className="size-5 text-muted" aria-hidden />
          <h2 className="m-0 text-md font-semibold text-fg">No requests yet</h2>
          <p className="m-0 text-sm text-muted">Raise one with + New request — it shows up here while it is in flight.</p>
        </div>
      ) : rows.length === 0 && !error ? (
        <p className="m-0 text-sm text-muted">Nothing is waiting on you right now.</p>
      ) : (
        <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-lg border border-border bg-surface p-0 shadow-1">
          {rows.map(({ id, opened_at, request }) => (
            <li key={id} className="relative flex flex-col gap-1 px-4 py-3 hover:bg-surface-sunken">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <Link
                  to={`/orgs/${orgId}/dossiers/${request.dossier_id}`}
                  className="min-w-0 truncate text-sm font-medium text-fg no-underline after:absolute after:inset-0 hover:underline"
                >
                  {request.heading}
                </Link>
                <Badge tone="neutral">{request.kind_label}</Badge>
                {request.status === "closed" ? (
                  <Badge tone="neutral">
                    <CheckCircle2 aria-hidden />
                    Closed
                  </Badge>
                ) : (
                  <Badge tone="info">
                    <CircleDot aria-hidden />
                    {STAGE_LABEL[request.stage]}
                    {request.stage === "signoffs" ? ` ${request.signed}/${request.signed_of}` : ""}
                  </Badge>
                )}
              </div>
              <p className="m-0 text-sm text-muted">{waitingLine(request, members)}</p>
              <p className="m-0 text-xs text-faint" title={new Date(opened_at).toLocaleString()}>
                Started {relativeTime(opened_at)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
