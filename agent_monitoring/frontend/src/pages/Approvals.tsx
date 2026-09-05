import { useEffect, useState } from "react";
import { FileWarning, GitPullRequest, ShieldQuestion } from "lucide-react";
import { approveApproval, fetchApprovalDelta, fetchApprovals, raiseUrgency, rejectApproval } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import { PageHeader } from "../components/ui";
import { useToast } from "../components/Toast";
import { formatDateTime, relativeTime } from "../format";
import type { Approval, ApprovalDelta } from "../types";

// Colour bands for queue age (phase-b/27 / unit S5, ADR 0035 amendment). A display
// concern — the API returns `age_days`, the SPA maps it. Thresholds are tunable here
// without an ADR or a migration. ADR 0035's "eleven days" example sits inside `stalled`.
function ageBand(days: number): { label: string; className: string } {
  if (days >= 7) return { label: "stalled", className: "age-band-stalled" };
  if (days >= 3) return { label: "aging", className: "age-band-aging" };
  return { label: "fresh", className: "age-band-fresh" };
}

const STATUS_TABS = [
  { value: "pending", label: "Pending" },
  { value: "", label: "All" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

function ApprovalCard({ approval, onResolved }: { approval: Approval; onResolved: () => void }) {
  const [reason, setReason] = useState("");
  const [urgencyReason, setUrgencyReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();

  const age = approval.age_days ?? 0;
  const band = ageBand(age);

  async function handleRaiseUrgency() {
    if (!urgencyReason.trim()) {
      setError("A reason is required to raise urgency.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await raiseUrgency(approval.id, urgencyReason);
      toast("Urgency raised", "info");
      onResolved();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const isPatch = approval.type === "code_correction_patch";
  const isFeatureSpecBuild = approval.type === "feature_spec_build";
  const isSectionRatification = approval.type === "section_ratification";
  const isSeamChange = approval.type === "seam_change";
  const isDriftCheck = approval.type === "drift_check";
  const [delta, setDelta] = useState<ApprovalDelta | null>(null);
  const [deltaOpen, setDeltaOpen] = useState(false);

  async function toggleDelta() {
    if (deltaOpen) {
      setDeltaOpen(false);
      return;
    }
    setDeltaOpen(true);
    if (!delta) {
      try {
        setDelta(await fetchApprovalDelta(approval.id));
      } catch (e) {
        setError(String(e));
      }
    }
  }
  let attachedReliabilityNarrative = "";
  if (isSectionRatification && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      attachedReliabilityNarrative = data.audit_report_narrative ?? "";
    } catch {
      // patch_data wasn't valid JSON — leave the attached-evidence panel empty
    }
  }

  let patch = "";
  let explanation = "";
  if (isPatch && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      patch = data.patch ?? "";
      explanation = data.explanation ?? "";
    } catch {
      // patch_data wasn't valid JSON — leave the diff viewer empty rather than crash
    }
  }

  let seamChange: {
    seam_key?: string;
    consumers_state?: string;
    consumers_message?: string | null;
    breaks_existing_callers?: boolean;
    proposed_change?: unknown;
    consumers?: { consumer_block_key: string; evidence: string }[];
    notified_connections?: string[];
    notification_incomplete?: boolean;
    landed?: boolean;
  } | null = null;
  if (isSeamChange && approval.patch_data) {
    try {
      seamChange = JSON.parse(approval.patch_data);
    } catch {
      // patch_data wasn't valid JSON — leave the seam-change panel empty rather than crash
    }
  }

  let driftCheck: {
    arc42_section?: string;
    predicted?: { target_type: string; target_key: string }[];
    actual?: { target_type: string; target_key: string }[];
    classification?: string | null;
  } | null = null;
  if (isDriftCheck && approval.patch_data) {
    try {
      driftCheck = JSON.parse(approval.patch_data);
    } catch {
      // patch_data wasn't valid JSON — leave the drift panel empty rather than crash
    }
  }

  let specMarkdown = "";
  let taskFileContent = "";
  let requestSummary = "";
  let repoRoot = "";
  if (isFeatureSpecBuild && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      specMarkdown = data.spec_markdown ?? "";
      taskFileContent = data.task_file_content ?? "";
      requestSummary = data.request_summary ?? "";
      repoRoot = data.repo_root ?? "";
    } catch {
      // patch_data wasn't valid JSON — leave the spec viewer empty rather than crash
    }
  }

  async function handleApprove() {
    setBusy(true);
    setError(null);
    try {
      await approveApproval(approval.id);
      toast("Approved");
      onResolved();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    if (!reason.trim()) {
      setError("A reject reason is required.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await rejectApproval(approval.id, reason);
      toast("Rejected", "info");
      onResolved();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const title = isPatch
    ? "Patch pending pre-apply approval"
    : isFeatureSpecBuild
      ? "Spec pending approval to build"
      : isSeamChange
        ? "Seam change — mid-build callback"
        : isDriftCheck
          ? "Close-time drift — did the code do what we predicted?"
          : "PR pending merge approval";
  const icon = isPatch
    ? <FileWarning size={15} />
    : isFeatureSpecBuild || isSeamChange || isDriftCheck
      ? <ShieldQuestion size={15} />
      : <GitPullRequest size={15} />;

  return (
    <div id={`run-${approval.run_id}`} className="card approval-card">
      <div className="approval-card-header">
        <span className="approval-icon">{icon}</span>
        <strong>{title}</strong>
      </div>
      <p className="approval-card-meta">
        run <code>{approval.run_id}</code> · created {relativeTime(approval.created_at)}
        {!approval.resolved_at && (
          <>
            {" · "}
            <span className={`age-band ${band.className}`}>
              {age === 0 ? "today" : `${age}d`} · {band.label}
            </span>
          </>
        )}
      </p>

      {approval.stale ? (
        <div className="urgency-banner">
          <strong>Stale</strong> — this ratification was signed against v
          {approval.section_snapshot_version ?? "?"}; the section has since moved to v
          {approval.stale_against_version ?? "?"}. The record stays as history — a fresh
          gate has been opened (unit D3, ADR 0039: surfaced, never auto-cleared).
        </div>
      ) : null}

      {isSectionRatification && attachedReliabilityNarrative && (
        <div className="section-delta">
          <p className="hint">
            Attached SRE reliability digest (unit D4, ADR 0073) — context for this sign-off; it is
            never merged into the section's own text.
          </p>
          <pre className="report">{attachedReliabilityNarrative}</pre>
        </div>
      )}

      {isSectionRatification && (
        <p>
          <button className="link-button" onClick={toggleDelta}>
            {deltaOpen ? "Hide delta" : "View delta"}
          </button>
          {deltaOpen && delta && (
            <div className="section-delta">
              <p className="hint">
                signed v{delta.signed_version} → current v{delta.current_version}
              </p>
              <pre className="report">{delta.prose_diff || "(no textual difference)"}</pre>
              {delta.current_artifacts.length > 0 && (
                <ul className="hint">
                  {delta.current_artifacts.map((a) => (
                    <li key={`${a.artifact_path}:${a.source}`}>
                      {a.artifact_path} <em>({a.source})</em>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </p>
      )}

      {approval.urgency_raised_by && (
        <div className="urgency-banner">
          <strong>Urgent</strong> — {approval.urgency_reason}
          <span className="hint">
            {" "}raised by {approval.urgency_raised_by}
            {approval.urgency_raised_at ? ` · ${formatDateTime(approval.urgency_raised_at)}` : ""}
          </span>
        </div>
      )}

      {approval.pr_url && (
        <p>
          <a href={approval.pr_url} target="_blank" rel="noreferrer">
            {approval.pr_url}
          </a>
        </p>
      )}

      {explanation && <p>{explanation}</p>}
      {patch && <pre className="report">{patch}</pre>}

      {isFeatureSpecBuild && (
        <div className="feature-spec-build">
          {requestSummary && <p>{requestSummary}</p>}
          {repoRoot && <p className="hint">repo: {repoRoot}</p>}
          {specMarkdown && (
            <>
              <h3>Spec</h3>
              <pre className="report">{specMarkdown}</pre>
            </>
          )}
          {taskFileContent && (
            <>
              <h3>Task file</h3>
              <pre className="report">{taskFileContent}</pre>
            </>
          )}
        </div>
      )}

      {isSeamChange && seamChange && (
        <div className="seam-change">
          <p>
            Seam <code>{seamChange.seam_key}</code>
            {approval.persona ? ` · owner: ${approval.persona}` : ""}
          </p>
          <p>
            Breaking existing callers (as submitted):{" "}
            <strong>{seamChange.breaks_existing_callers ? "yes" : "no"}</strong>
            {approval.resolved_at ? "" : " — read-only until this gate resolves"}
          </p>
          {seamChange.consumers_state === "unknown" && (
            <div className="error-banner">
              {seamChange.consumers_message ?? "unknown consumers — human check"} — the
              notification set below is possibly incomplete.
            </div>
          )}
          {seamChange.consumers && seamChange.consumers.length > 0 && (
            <>
              <h3>Consumers</h3>
              <ul className="hint">
                {seamChange.consumers.map((c) => (
                  <li key={c.consumer_block_key}>
                    {c.consumer_block_key} <em>({c.evidence})</em>
                  </li>
                ))}
              </ul>
            </>
          )}
          {seamChange.proposed_change != null && (
            <>
              <h3>Proposed change</h3>
              <pre className="report">{JSON.stringify(seamChange.proposed_change, null, 2)}</pre>
            </>
          )}
          {seamChange.notified_connections && seamChange.notified_connections.length > 0 && (
            <p className="hint">
              Notified {seamChange.notified_connections.length} connection(s)
              {seamChange.notification_incomplete ? " (possibly incomplete)" : ""}
              {seamChange.landed ? " — landed" : ""}
            </p>
          )}
        </div>
      )}

      {isDriftCheck && driftCheck && (
        <div className="seam-change">
          <p>
            §{driftCheck.arc42_section} — predicted vs. actual differ. The section's text
            already followed reality; this only classifies whether it counts as a miss.
          </p>
          <p className="hint">predicted: {(driftCheck.predicted ?? []).map((t) => `${t.target_type}:${t.target_key}`).join(", ") || "(none)"}</p>
          <p className="hint">actual: {(driftCheck.actual ?? []).map((t) => `${t.target_type}:${t.target_key}`).join(", ") || "(none)"}</p>
          {driftCheck.classification && (
            <p className="hint">classified: {driftCheck.classification}</p>
          )}
        </div>
      )}

      {approval.resolved_at && (
        <p className="hint">
          Resolved {relativeTime(approval.resolved_at)} by <strong>{approval.resolved_by ?? "unknown"}</strong>
        </p>
      )}

      {error && <div className="error-banner">{error}</div>}

      {!approval.resolved_at && (
        <div className="approval-actions">
          <button className="btn btn-success" disabled={busy} onClick={handleApprove}>
            {isPatch
              ? "Approve & apply"
              : isFeatureSpecBuild
                ? "Approve & build"
                : isSeamChange
                  ? "Approve"
                  : isDriftCheck
                    ? "Fine — no miss"
                    : "Approve & merge"}
          </button>
          <input
            className="input"
            type="text"
            placeholder={isDriftCheck ? "Why is this something wrong? (required)" : "Reason for rejecting"}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <button className="btn btn-danger" disabled={busy} onClick={handleReject}>
            {isDriftCheck ? "Something wrong" : "Reject"}
          </button>
        </div>
      )}

      {!approval.resolved_at && !approval.urgency_raised_by && (
        <div className="approval-actions">
          <input
            className="input"
            type="text"
            placeholder="Why is this urgent? (required)"
            value={urgencyReason}
            onChange={(e) => setUrgencyReason(e.target.value)}
          />
          <button className="btn" disabled={busy} onClick={handleRaiseUrgency}>
            Raise urgency
          </button>
        </div>
      )}
    </div>
  );
}

export default function Approvals() {
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [status, setStatus] = useState("pending");
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  function load() {
    setLoading(true);
    fetchApprovals(status || undefined)
      .then(setApprovals)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [status]);

  return (
    <div>
      <PageHeader
        title="Inbox"
        description="Decisions waiting on a human. Approving here unblocks the run."
        actions={
          <div className="segmented">
            {STATUS_TABS.map((tab) => (
              <button
                key={tab.value}
                className={status === tab.value ? "active" : ""}
                onClick={() => setStatus(tab.value)}
              >
                {tab.label}
              </button>
            ))}
          </div>
        }
      />

      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : approvals.length === 0 ? (
        <EmptyState
          title="All clear"
          message="No approvals in this view. When agents need a human decision, requests appear here."
        />
      ) : (
        approvals.map((a) => <ApprovalCard key={a.id} approval={a} onResolved={load} />)
      )}
    </div>
  );
}
