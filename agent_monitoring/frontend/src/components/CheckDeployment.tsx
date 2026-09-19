import { useState } from "react";
import { checkDeployment, type DeploymentCheck, type DeploymentCheckLine } from "../api";
import ErrorState from "./ErrorState";
import { Button } from "@/components/ui/button";

const STATE_WORDS: Record<DeploymentCheckLine["state"], string> = {
  running: "Still running",
  passed: "Passed",
  failed: "Failed",
  no_run: "No run found yet",
  not_merged: "No run found yet",
};

// unit R20 (ADR 0173 §4): has this build's merged PR gone through its pipeline? View only —
// pressing reads the stored result and asks for a fresh check; nothing refreshes by itself,
// and nothing is deployed, re-run or approved from here. Shown only on rows the server's
// eligibility helper flagged (`can_check_deployment`).
export function CheckDeployment({ orgId, runId }: { orgId: string; runId: string }) {
  const [check, setCheck] = useState<DeploymentCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function press() {
    setBusy(true);
    setError(null);
    try {
      setCheck(await checkDeployment(orgId, runId));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const result = check?.result;
  return (
    <div className="flex flex-col gap-1.5">
      <div>
        <Button size="sm" variant="secondary" onClick={press} disabled={busy}>
          Check deployment
        </Button>
      </div>
      {error ? <ErrorState error={error} /> : null}
      {check && !result && <p className="m-0 text-sm text-muted">Checking the pipeline — press again in a moment for the result.</p>}
      {result && (
        <div className="flex flex-col gap-1 rounded-md border border-border bg-surface-sunken/60 px-3 py-2 text-sm">
          {!result.merged && (
            <p className="m-0 text-fg">
              No run found yet — <a href={result.pr_url}>the PR</a> isn't merged yet.
            </p>
          )}
          {result.merged && result.lines.length === 0 && (
            <p className="m-0 text-muted">No pipeline that runs on merge or tag is in the signed write-up.</p>
          )}
          {result.merged && (
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {result.lines.map((l) => (
                <li key={`${l.system}-${l.pipeline_id}`}>
                  <span className="font-medium text-fg">{l.name}</span>
                  <span className="text-fg">: {STATE_WORDS[l.state]}</span>
                  {l.matched === "newest_on_branch" && <span className="text-muted"> — the pipeline's newest run, not necessarily this commit's</span>}
                  {l.url && (
                    <>
                      {" · "}
                      <a href={l.url}>open the run</a>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="m-0 text-xs text-faint">
            Checked {new Date(result.checked_at).toLocaleString()}
            {check?.pending ? " · a newer check is on its way — press again for it" : ""}
          </p>
        </div>
      )}
    </div>
  );
}
