import { useEffect, useState } from "react";
import { FileWarning, GitPullRequest, ShieldQuestion } from "lucide-react";
import { approveApproval, fetchApprovals, rejectApproval } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import { PageHeader } from "../components/ui";
import { useToast } from "../components/Toast";
import { relativeTime } from "../format";
import type { Approval } from "../types";

const STATUS_TABS = [
  { value: "pending", label: "Pending" },
  { value: "", label: "All" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

function ApprovalCard({ approval, onResolved }: { approval: Approval; onResolved: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();

  const isPatch = approval.type === "code_correction_patch";
  const isFeatureSpecBuild = approval.type === "feature_spec_build";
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
      : "PR pending merge approval";
  const icon = isPatch ? <FileWarning size={15} /> : isFeatureSpecBuild ? <ShieldQuestion size={15} /> : <GitPullRequest size={15} />;

  return (
    <div id={`run-${approval.run_id}`} className="card approval-card">
      <div className="approval-card-header">
        <span className="approval-icon">{icon}</span>
        <strong>{title}</strong>
      </div>
      <p className="approval-card-meta">
        run <code>{approval.run_id}</code> · created {relativeTime(approval.created_at)}
      </p>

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

      {approval.resolved_at && (
        <p className="hint">
          Resolved {relativeTime(approval.resolved_at)} by <strong>{approval.resolved_by ?? "unknown"}</strong>
        </p>
      )}

      {error && <div className="error-banner">{error}</div>}

      {!approval.resolved_at && (
        <div className="approval-actions">
          <button className="btn btn-success" disabled={busy} onClick={handleApprove}>
            {isPatch ? "Approve & apply" : isFeatureSpecBuild ? "Approve & build" : "Approve & merge"}
          </button>
          <input
            className="input"
            type="text"
            placeholder="Reason for rejecting"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <button className="btn btn-danger" disabled={busy} onClick={handleReject}>
            Reject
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
