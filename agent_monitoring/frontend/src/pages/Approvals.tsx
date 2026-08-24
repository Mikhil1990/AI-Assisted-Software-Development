import { useEffect, useState } from "react";
import { approveApproval, fetchApprovals, rejectApproval } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import type { Approval } from "../types";

function ApprovalCard({ approval, onResolved }: { approval: Approval; onResolved: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
      onResolved();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div id={`run-${approval.run_id}`} className="card approval-card">
      <div>
        <strong>
          {isPatch
            ? "Patch pending pre-apply approval"
            : isFeatureSpecBuild
              ? "Spec pending approval to build"
              : "PR pending merge approval"}
        </strong>
        <span style={{ color: "var(--text-muted)", marginLeft: 8, fontSize: 13 }}>
          run {approval.run_id} · created {new Date(approval.created_at).toLocaleString()}
        </span>
      </div>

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
          {repoRoot && (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>repo: {repoRoot}</p>
          )}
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
        <p style={{ color: "var(--text-muted)", fontSize: 13 }}>
          Resolved {new Date(approval.resolved_at).toLocaleString()} by{" "}
          <strong>{approval.resolved_by ?? "unknown"}</strong>
        </p>
      )}

      {error && <div className="error-banner">{error}</div>}

      <div className="approval-actions">
        <button className="approve" disabled={busy} onClick={handleApprove}>
          {isPatch ? "Approve & apply" : isFeatureSpecBuild ? "Approve & build" : "Approve & merge"}
        </button>
        <input
          type="text"
          placeholder="Reason for rejecting"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <button className="reject" disabled={busy} onClick={handleReject}>
          Reject
        </button>
      </div>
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
      <h1>Approval Inbox</h1>
      <div className="filters">
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="pending">Pending</option>
          <option value="">All</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : approvals.length === 0 ? (
        <EmptyState message="No approvals in this view." />
      ) : (
        approvals.map((a) => <ApprovalCard key={a.id} approval={a} onResolved={load} />)
      )}
    </div>
  );
}
