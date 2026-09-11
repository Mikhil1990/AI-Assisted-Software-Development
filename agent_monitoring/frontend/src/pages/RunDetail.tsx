import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ExternalLink } from "lucide-react";
import { fetchRun, fetchRunContext } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import FileSessionHistory from "../components/FileSessionHistory";
import Markdown from "../components/Markdown";
import PipelineStages from "../components/PipelineStages";
import StatusBadge from "../components/StatusBadge";
import { PageHeader } from "../components/ui";
import { agentLabel } from "../copy";
import { formatDateTime, formatDuration } from "../format";
import type { PipelineStage, Run } from "../types";

// Per-agent sections carved out of the ContextBus JSON blob client-side — the
// "expandable per-agent timeline" v1.5 adds over v1's raw-JSON dump (see
// docs/implementation-plan.md § Phase B v1.5's competitive scan). No backend schema
// change: this just knows the ContextBus field names agent_core/context/context_bus.py
// defines and groups them by which agent in the six-agent loop wrote them.
const AGENT_SECTIONS: { key: string; label: string; blurb: string }[] = [
  { key: "product_understanding", label: "Read the product", blurb: "What the agent understood this product to be before touching anything." },
  { key: "past_incidents", label: "Checked past incidents", blurb: "Things that have gone wrong here before, and were worth avoiding again." },
  { key: "change_impact_report", label: "Worked out the impact", blurb: "What this change was expected to affect." },
  { key: "code_correction", label: "Corrected the code", blurb: "Fixes made to the code itself." },
  { key: "feature_plan", label: "Planned the work", blurb: "The plan the build followed." },
  { key: "feature_build", label: "Built it", blurb: "What was actually written, and where." },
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
            {run.repo} — {agentLabel(run.action)} <StatusBadge status={run.status} />
          </>
        }
        description={
          <>
            Started {formatDateTime(run.started_at)}
            {run.completed_at && ` · completed ${formatDateTime(run.completed_at)}`}
            {duration && ` · took ${duration}`}
            {" · started by "}
            <strong>{run.initiated_by ?? "unknown"}</strong>
            {" · reference "}
            <code title={run.run_id}>{run.run_id.slice(0, 8)}</code>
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
        {run.prompt_hash && (
          <>
            {" · Prompt fingerprint "}
            <code title={run.prompt_hash}>{run.prompt_hash.slice(0, 8)}</code>
          </>
        )}
      </p>

      <PipelineStages stages={stages} runId={run.run_id} />

      {context ? (
        <>
          <h2>What each agent did</h2>
          {AGENT_SECTIONS.filter((s) => context[s.key] != null).map((section) => (
            <div key={section.key} className="agent-section">
              <h3 style={{ margin: "12px 0 2px" }}>{section.label}</h3>
              <p className="hint" style={{ margin: "0 0 4px" }}>
                {section.blurb}
                {producedBy?.[section.key] && ` Recorded by ${agentLabel(producedBy[section.key])}.`}
              </p>
              {/* The payload is a ContextBus blob whose shape is per-agent and not
                  designed to be read (agent_core/context/context_bus.py). Collapsed by a
                  CONSTANT `open` — never derived from the viewer (ADR 0018/0037). */}
              <details className="tech-detail">
                <summary>What it recorded (technical detail)</summary>
                <pre className="report">{JSON.stringify(context[section.key], null, 2)}</pre>
              </details>
            </div>
          ))}

          {changeImpactReport && (
            <>
              <h2>What this change affects</h2>
              <Markdown>{changeImpactReport}</Markdown>
            </>
          )}

          {modifiedFiles && <FileSessionHistory files={modifiedFiles} />}
        </>
      ) : (
        <EmptyState message="This run recorded nothing about what it did." />
      )}
    </div>
  );
}
