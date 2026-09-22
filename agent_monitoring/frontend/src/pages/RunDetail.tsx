import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ExternalLink } from "lucide-react";
import { fetchRun, fetchRunContext } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import FileSessionHistory from "../components/FileSessionHistory";
import Markdown from "../components/Markdown";
import PipelineStages from "../components/PipelineStages";
import { Clamped, RawJson, Reveal } from "../components/card-parts";
import { WorkStateBadge, workState } from "../components/WorkRow";
import { AgentAvatar } from "../agentIdentity";
import { agentLabel } from "../copy";
import { formatDateTime, formatDuration } from "../format";
import { useIdentity } from "../identity";
import type { PipelineStage, Run } from "../types";
import { Button } from "@/components/ui/button";

// Per-agent sections carved out of the ContextBus JSON blob client-side. No backend
// schema change: this just knows the ContextBus field names agent_core/context/context_bus.py
// defines and groups them by which agent in the six-agent loop wrote them. The blob's
// shape is per-agent and not designed to be read, so each one sits behind "Raw data".
const AGENT_SECTIONS: { key: string; label: string }[] = [
  { key: "product_understanding", label: "Read the product" },
  { key: "past_incidents", label: "Checked past incidents" },
  { key: "change_impact_report", label: "Worked out the impact" },
  { key: "code_correction", label: "Corrected the code" },
  { key: "feature_plan", label: "Planned the work" },
  { key: "feature_build", label: "Built it" },
];

// A run's page leads with its result (ADR 0162 principle 1): what the change affects,
// then the stages, then what each agent recorded. Telemetry sits behind "Run details".
export default function RunDetail() {
  const { runId } = useParams<{ runId: string }>();
  const identity = useIdentity();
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
  const recorded = context ? AGENT_SECTIONS.filter((s) => context[s.key] != null) : [];

  const duration = formatDuration(run.started_at, run.completed_at);
  const waiting = run.status === "pending_approval";

  return (
    <div className="flex max-w-[960px] flex-col gap-5">
      <header className="flex flex-col gap-3">
        <div className="flex flex-wrap items-start gap-3">
          <AgentAvatar action={run.action} />
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <h1 className="m-0 text-2xl font-semibold tracking-tight text-fg">
              {agentLabel(run.action)} <span className="font-normal text-muted">on {run.repo}</span>
            </h1>
            <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
              <WorkStateBadge state={workState(run.status)} />
              <span>Started {formatDateTime(run.started_at)}</span>
              {duration && <span>· took {duration}</span>}
              <span>· by {run.initiated_by ?? "unknown"}</span>
            </p>
          </div>
          {/* Full line of its own below 640px: pinned top-right it squeezes the title
              into a narrow column (basis-full makes this row wrap, like the badges on a
              repository card). */}
          <div className="flex shrink-0 items-center gap-1.5 max-sm:basis-full">
            <Button asChild size="sm" variant="ghost">
              <a href={`vscode://agent-platform.agent-platform-change-impact/openRun?runId=${run.run_id}`} className="no-underline hover:no-underline">
                <ExternalLink className="size-3.5" aria-hidden /> Open in IDE
              </a>
            </Button>
            {waiting && (
              <Button asChild size="sm">
                <Link to={`/orgs/${identity.org_id}/approvals#run-${run.run_id}`} className="no-underline hover:no-underline">
                  Open the decision
                </Link>
              </Button>
            )}
          </div>
        </div>
        {run.error && (
          <div role="alert" className="rounded-md border border-danger-border bg-danger-soft px-4 py-3 text-sm text-fg">
            {run.error}
          </div>
        )}
      </header>

      <section className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-5 shadow-1">
        <h2 className="m-0 text-md font-semibold text-fg">What this change affects</h2>
        {changeImpactReport ? (
          <Clamped>
            <Markdown>{changeImpactReport}</Markdown>
          </Clamped>
        ) : (
          <p className="m-0 text-sm text-muted">This run wrote no impact report.</p>
        )}
      </section>

      <PipelineStages stages={stages} runId={run.run_id} waitingOnDecision={waiting} inProgress={waiting || run.status === "running"} className="m-0" />

      {recorded.length > 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="m-0 text-md font-semibold text-fg">What each agent did</h2>
          <ul className="m-0 list-none divide-y divide-border rounded-lg border border-border bg-surface p-0 shadow-1">
            {recorded.map((section) => (
              <li key={section.key} className="flex flex-col gap-1 px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-fg">{section.label}</span>
                  {producedBy?.[section.key] && (
                    <span className="text-xs text-muted">by {agentLabel(producedBy[section.key])}</span>
                  )}
                </div>
                <Reveal label="Raw data">
                  <RawJson value={context![section.key]} />
                </Reveal>
              </li>
            ))}
          </ul>
        </section>
      )}
      {context == null && <p className="m-0 text-sm text-muted">This run recorded nothing about what it did.</p>}

      {modifiedFiles && <FileSessionHistory files={modifiedFiles} />}

      {/* phase-b/11 (P6, VD12) — cost/token/prompt telemetry. "—" when not captured
          (legacy-engine cost, native runs, runs predating the unit). */}
      <Reveal label="Run details">
        <dl className="m-0 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted">Cost</dt>
          <dd className="m-0 text-fg">{run.cost_usd != null ? `$${run.cost_usd.toFixed(4)}` : "—"}</dd>
          <dt className="text-muted">Tokens</dt>
          <dd className="m-0 text-fg">
            {run.input_tokens != null || run.output_tokens != null
              ? `${run.input_tokens ?? "?"} in / ${run.output_tokens ?? "?"} out`
              : "—"}
          </dd>
          {run.completed_at && (
            <>
              <dt className="text-muted">Finished</dt>
              <dd className="m-0 text-fg">{formatDateTime(run.completed_at)}</dd>
            </>
          )}
          <dt className="text-muted">Prompt fingerprint</dt>
          <dd className="m-0 break-all font-mono text-xs text-fg">{run.prompt_hash ?? "—"}</dd>
          <dt className="text-muted">Run reference</dt>
          <dd className="m-0 break-all font-mono text-xs text-fg">{run.run_id}</dd>
        </dl>
      </Reveal>
    </div>
  );
}
