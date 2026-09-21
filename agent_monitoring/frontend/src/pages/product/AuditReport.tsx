import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, ShieldAlert } from "lucide-react";
import { auditReportMarkdownUrl, fetchAuditReports, runProductAudit, type AuditFinding, type AuditReport as Report } from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { Button } from "@/components/ui/button";
import { CARD, CARD_BODY, CARD_HEAD, CARD_TITLE, LINE } from "./ui";

export const AUDIT_SEEN_KEY = "audit-report-seen";

function limitsLine(report: string): string {
  return report.split("\n")[0] ?? "";
}

function Findings({ title, items }: { title: string; items: AuditFinding[] }) {
  if (items.length === 0) return null;
  return (
    <div className="flex flex-col gap-1.5">
      <h4 className="m-0 text-sm font-semibold text-fg">
        {title} ({items.length})
      </h4>
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {items.map((f) => (
          <li key={f.id} className="flex flex-col gap-0.5 text-sm">
            <span className="font-medium text-fg">{f.claim}</span>
            <span className="text-muted">{f.why_critical}</span>
            <span className="text-xs text-faint">
              {f.document} · {f.code_anchor}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// One repo's report: limits line first, then what changed since the last report, then the
// full ranked list only when there is nothing to compare against.
function ReportBody({ report }: { report: Report }) {
  const d = report.delta;
  return (
    <div className="flex flex-col gap-3">
      <p className={LINE}>{limitsLine(report.report)}</p>
      {d ? (
        <>
          <p className="m-0 text-sm text-fg">
            Since the last report: {d.new.length} new · {d.still_broken.length} still broken · {d.resolved.length} resolved
          </p>
          <Findings title="New" items={d.new} />
          <Findings title="Resolved" items={d.resolved} />
          <Findings title="Still broken" items={d.still_broken} />
        </>
      ) : (
        <Findings title="Broken promises" items={report.findings} />
      )}
      {report.findings.length === 0 && <p className={LINE}>No broken promises found.</p>}
    </div>
  );
}

export function AuditReport({ orgId, productId, isAdmin }: { orgId: string; productId: string; isAdmin: boolean }) {
  const [reports, setReports] = useState<Report[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [queued, setQueued] = useState(false);
  const [running, setRunning] = useState(false);

  const load = useCallback(() => {
    // A non-array body (proxy error page, unexpected shape) reads as "no reports" rather
    // than blanking the whole tab — same posture as FoundBlock's failed-read guard.
    fetchAuditReports(orgId, productId)
      .then((rs) => setReports(Array.isArray(rs) ? rs : []))
      .catch(setError);
  }, [orgId, productId]);
  useEffect(load, [load]);

  // Latest report per repo connection (the list is newest first).
  const latest = reports ? reports.filter((r, i, all) => all.findIndex((x) => x.repo_connection_id === r.repo_connection_id) === i) : [];
  useEffect(() => {
    if (latest.length === 0) return;
    try {
      localStorage.setItem(AUDIT_SEEN_KEY, latest.map((r) => r.created_at).sort().pop()!);
    } catch {
      // storage unavailable — Home just keeps showing the link
    }
  }, [latest.length, reports]); // eslint-disable-line react-hooks/exhaustive-deps

  async function run() {
    setRunning(true);
    setError(null);
    try {
      await runProductAudit(orgId, productId);
      setQueued(true);
    } catch (e) {
      setError(e);
    } finally {
      setRunning(false);
    }
  }

  return (
    <section id="audit" className={CARD}>
      <div className={CARD_HEAD}>
        <ShieldAlert className="size-4 text-muted" aria-hidden />
        <h2 className={`${CARD_TITLE} flex-1`}>Promises the code does not keep</h2>
        {isAdmin && (
          <Button size="sm" onClick={run} disabled={running}>
            Run audit
          </Button>
        )}
      </div>
      <div className={CARD_BODY}>
        {!isAdmin && <p className={LINE}>Audits are started by an admin.</p>}
        {queued && (
          <p className={LINE}>
            The audit is queued.{" "}
            <Link to={`/orgs/${orgId}/activity`}>Follow it in Activity</Link>, then reload this page for the report.
          </p>
        )}
        {error ? (
          <ErrorState error={error} />
        ) : !reports ? (
          <Loading />
        ) : latest.length === 0 ? (
          <p className={LINE}>No audit has run yet.</p>
        ) : (
          latest.map((r) => (
            <div key={r.report_id} className="flex flex-col gap-2">
              <ReportBody report={r} />
              <div>
                <Button asChild size="sm" variant="ghost">
                  <a href={auditReportMarkdownUrl(orgId, productId, r.report_id)} download={`audit-${r.report_id}.md`}>
                    <Download className="size-3.5" aria-hidden />
                    Download as markdown
                  </a>
                </Button>
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
