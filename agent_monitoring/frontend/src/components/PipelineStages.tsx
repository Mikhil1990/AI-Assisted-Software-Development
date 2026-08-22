import { Link } from "react-router-dom";
import type { PipelineStage } from "../types";

// Deep-links a pending_approval stage into the approvals list — the one concrete
// "net-new" pattern the v1.5 competitive scan called out vs. v1's static row
// (docs/implementation-plan.md § Phase B v1.5, LangGraph Studio comparison): today the
// approvals list itself filters by run_id in the URL hash for the user to spot the
// right item, since /approvals doesn't take a run_id filter param on the backend yet.
export default function PipelineStages({ stages, runId }: { stages: PipelineStage[]; runId: string }) {
  if (stages.length === 0) return null;
  return (
    <div className="pipeline-row">
      {stages.map((stage) => {
        const content = <span>{stage.label}</span>;
        return (
          <div key={stage.name} className={`pipeline-stage ${stage.status}`}>
            {stage.status === "failed" ? (
              <Link to={`/approvals#run-${runId}`} title="See approval inbox">
                {content}
              </Link>
            ) : (
              content
            )}
          </div>
        );
      })}
    </div>
  );
}
