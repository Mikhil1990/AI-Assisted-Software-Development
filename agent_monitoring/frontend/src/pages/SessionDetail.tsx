import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, ChevronLeft, CircleDot } from "lucide-react";
import { closeSession, fetchSession, updateSessionDigest } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import Markdown from "../components/Markdown";
import { PROSE } from "../components/card-parts";
import { WorkRow, runAsWorkItem } from "../components/WorkRow";
import { useToast } from "../components/Toast";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useNow } from "../hooks/useActivityFeed";
import { stripFrontmatter } from "./Sessions";
import { formatDateTime, relativeTime } from "../format";
import type { SessionDetail as SessionDetailType } from "../types";

const H2 = "m-0 text-md font-semibold text-fg";

export default function SessionDetail() {
  const { orgId, sessionId } = useParams<{ orgId: string; sessionId: string }>();
  const [session, setSession] = useState<SessionDetailType | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const now = useNow();

  function load() {
    if (!sessionId) return;
    fetchSession(sessionId)
      .then((s) => {
        setSession(s);
        setDraft(s.digest_markdown ?? "");
      })
      .catch(setError);
  }

  useEffect(load, [sessionId]);

  if (error) return <ErrorState error={error} />;
  if (!session) return <Loading />;

  async function handleClose() {
    if (!sessionId) return;
    setSaving(true);
    try {
      await closeSession(sessionId);
      toast("Closed. A summary has been written.");
      load();
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  }

  // Reviewing as-is is a PATCH with the same text unchanged (D3, task 02 Step 5) — there is no
  // separate "approve without editing" action, so Save always does the same thing.
  async function handleSaveDigest() {
    if (!sessionId) return;
    setSaving(true);
    try {
      const updated = await updateSessionDigest(sessionId, draft);
      setSession((prev) => (prev ? { ...prev, ...updated } : prev));
      setEditing(false);
      toast("Saved, and marked as checked by you.");
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="flex max-w-[860px] flex-col gap-5">
      <Link
        to={`/orgs/${orgId}/sessions`}
        className="inline-flex items-center gap-1 text-sm text-muted no-underline hover:text-fg hover:no-underline"
      >
        <ChevronLeft className="size-3.5" aria-hidden />
        Sessions
      </Link>

      <header className="flex flex-wrap items-start gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="m-0 text-xl font-semibold text-fg">{session.title}</h1>
          <p className="m-0 text-sm text-muted">
            {session.repo} · started by <strong className="text-fg">{session.opened_by ?? "unknown"}</strong> ·{" "}
            {formatDateTime(session.opened_at)}
            {session.closed_at && ` · closed ${formatDateTime(session.closed_at)}`}
          </p>
        </div>
        {session.closed_at ? (
          <Badge tone="neutral">
            <CheckCircle2 aria-hidden />
            Closed
          </Badge>
        ) : (
          <>
            <Badge tone="info">
              <CircleDot aria-hidden />
              Still open
            </Badge>
            <Button onClick={handleClose} disabled={saving}>
              {saving ? "Closing…" : "Finish and summarise"}
            </Button>
          </>
        )}
      </header>

      {/* A digest is evidence, not instruction (spec-plan.md Contracts) — this view is
          read-only context plus an optional human correction, never an "apply this" affordance. */}
      <section className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-5 shadow-1" aria-label="Summary">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className={H2}>What was learned</h2>
          {session.digest_markdown ? (
            session.reviewed_by ? (
              <Badge tone="success">
                <CheckCircle2 aria-hidden />
                Checked by {session.reviewed_by}
                {session.reviewed_at ? ` · ${relativeTime(session.reviewed_at)}` : ""}
              </Badge>
            ) : (
              <Badge tone="warning">Not checked yet</Badge>
            )
          ) : null}
        </div>

        {session.digest_markdown ? (
          editing ? (
            <>
              <textarea
                aria-label="Summary"
                className="min-h-[320px] w-full rounded-sm border border-border-strong bg-surface p-3 font-mono text-xs text-fg outline-none focus:border-accent focus:ring-2 focus:ring-accent-soft"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={20}
              />
              <div className="flex gap-2">
                <Button onClick={handleSaveDigest} disabled={saving}>
                  {saving ? "Saving…" : "Save"}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => {
                    setEditing(false);
                    setDraft(session.digest_markdown ?? "");
                  }}
                  disabled={saving}
                >
                  Cancel
                </Button>
              </div>
            </>
          ) : (
            <>
              <div className={PROSE}>
                <Markdown>{stripFrontmatter(session.digest_markdown ?? "")}</Markdown>
              </div>
              <div>
                <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
                  Correct anything wrong
                </Button>
              </div>
            </>
          )
        ) : (
          <p className="m-0 text-sm text-muted">No summary yet — finish the session to write one.</p>
        )}
      </section>

      <section className="flex flex-col gap-2" aria-label="Participants">
        <h2 className={H2}>Who took part ({session.participants.length})</h2>
        {session.participants.length === 0 ? (
          <p className="m-0 text-sm text-muted">Nobody is recorded as taking part.</p>
        ) : (
          <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-2 p-0">
            {session.participants.map((p) => (
              <li key={p} className="flex items-center gap-2 text-sm text-fg">
                <Avatar name={p} />
                {p}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-2" aria-label="Related runs">
        <h2 className={H2}>Related runs ({session.runs.length})</h2>
        {session.runs.length === 0 ? (
          <p className="m-0 text-sm text-muted">No work is linked to this session yet.</p>
        ) : (
          <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-lg border border-border bg-surface p-0 shadow-1">
            {session.runs.map((run) => (
              <WorkRow key={run.run_id} item={runAsWorkItem(run)} orgId={orgId ?? ""} now={now} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
