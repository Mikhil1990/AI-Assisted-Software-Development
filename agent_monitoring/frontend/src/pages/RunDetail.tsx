import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ExternalLink } from "lucide-react";
import { fetchRun, fetchRunContext } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import FileSessionHistory from "../components/FileSessionHistory";
import PipelineStages from "../components/PipelineStages";
import StatusBadge from "../components/StatusBadge";
import { PageHeader } from "../components/ui";
import { formatDateTime, formatDuration } from "../format";
import type { PipelineStage, Run } from "../types";

// Per-agent sections carved out of the ContextBus JSON blob client-side — the
// "expandable per-agent timeline" v1.5 adds over v1's raw-JSON dump (see
// docs/implementation-plan.md § Phase B v1.5's competitive scan). No backend schema
// change: this just knows the ContextBus field names agent_core/context/context_bus.py
// defines and groups them by which agent in the six-agent loop wrote them.
const AGENT_SECTIONS: { key: string; label: string }[] = [
  { key: "product_understanding", label: "Product Understanding" },
  { key: "past_incidents", label: "Incident Learning" },
  { key: "change_impact_report", label: "Change Impact Analysis" },
  { key: "code_correction", label: "Code Correction" },
  { key: "feature_plan", label: "Feature Planning" },
  { key: "feature_build", label: "Feature Build" },
];

export default function RunDetail() {
  const { runId } = useParams<{ runId: string }>();
  const [run, setRun] = useState<Run | null>(null);
  const [context, setContext] = useState<Record<string, unknown> | null>(null);
  const [stages, setStages] = useState<PipelineStage[]>([]);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!runId) return;
    Promise.all([fetchRun(runId), fetchRunContext(runId)])
      .then(([runData, contextData]) => {
        setRun(runData);
        setContext(contextData.context);
        setStages(contextData.pipeline_stages);
      })
      .catch(setError);
  }, [runId]);

  if (error) return <ErrorState error={error} />;
  if (!run) return <Loading />;

  const changeImpactReport = context?.change_impact_report as string | undefined;
  const producedBy = (context?.metadata as Record<string, unknown> | undefined)?.produced_by as
    | Record<string, string>
    | undefined;
  const modifiedFiles = (
    context?.product_understanding as { modified_files?: string[] } | undefined
  )?.modified_files;

  const duration = formatDuration(run.started_at, run.completed_at);

  return (
    <div>
      <PageHeader
        title={
          <>
            {run.repo} — {run.action} <StatusBadge status={run.status} />
          </>
        }
        description={
          <>
            Run <code>{run.run_id}</code> · started {formatDateTime(run.started_at)}
            {run.completed_at && ` · completed ${formatDateTime(run.completed_at)}`}
            {duration && ` · took ${duration}`}
            {" · initiated by "}
            <strong>{run.initiated_by ?? "unknown"}</strong>
          </>
        }
        actions={
          <a
            className="btn btn-sm"
            href={`vscode://agent-platform.agent-platform-change-impact/openRun?runId=${run.run_id}`}
          >
            <ExternalLink size={12} /> Open in IDE
          </a>
        }
      />

      {run.error && <div className="error-banner">{run.error}</div>}

      {/* phase-b/11 (P6, VD12) — cost/token/prompt telemetry. "—" when not captured
          (legacy-engine cost, native runs, runs predating the unit). */}
      <p className="hint" style={{ margin: "8px 0 0" }}>
        Cost <strong>{run.cost_usd != null ? `$${run.cost_usd.toFixed(4)}` : "—"}</strong>
        {" · Tokens "}
        <strong>
          {run.input_tokens != null || run.output_tokens != null
            ? `${run.input_tokens ?? "?"} in / ${run.output_tokens ?? "?"} out`
            : "—"}
        </strong>
        {" · Prompt "}
        {run.prompt_hash ? <code>{run.prompt_hash}</code> : <strong>—</strong>}
      </p>

      <PipelineStages stages={stages} runId={run.run_id} />

      {context ? (
        <>
          <h2>Agent timeline</h2>
          {AGENT_SECTIONS.filter((s) => context[s.key] != null).map((section) => (
            <details key={section.key} className="agent-section">
              <summary>
                {section.label}
                {producedBy?.[section.key] && (
                  <span className="hint" style={{ margin: "0 0 0 8px" }}>
                    produced by {producedBy[section.key]}
                  </span>
                )}
              </summary>
              <pre>{JSON.stringify(context[section.key], null, 2)}</pre>
            </details>
          ))}

          {changeImpactReport && (
            <>
              <h2>Report</h2>
              <pre className="report">{changeImpactReport}</pre>
            </>
          )}

          {modifiedFiles && <FileSessionHistory files={modifiedFiles} />}
        </>
      ) : (
        <EmptyState message="No context snapshot recorded for this run." />
      )}
    </div>
  );
}
