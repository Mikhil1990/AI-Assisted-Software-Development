import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Info, RefreshCw } from "lucide-react";
import type { RepoReadiness } from "../../types";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import ErrorState from "../../components/ErrorState";
import { LINE, WARN } from "./ui";

// `owner/name` from a remote URL (Step 4). Taken as the last two path segments, which
// drops the host *and* any credential a stored URL still carries in its userinfo
// (unit X3's `credential_in_url`) — this string is rendered, so it must not be a place
// a PAT can surface.
export function repoLabel(remoteUrl: string): string {
  const cleaned = remoteUrl.replace(/\.git$/, "").replace(/\/+$/, "");
  const segments = cleaned.split("/").filter(Boolean);
  return segments.length >= 2 ? segments.slice(-2).join("/") : cleaned;
}

// Step 1's body. VD2's status line: `readiness` is the server's own count (computed in
// `_runtime_config_body`), never recomputed here — Settings and Product cannot disagree
// about how many repositories are read. D1: a failed read says so rather than vanishing.
export function YourRepos({
  orgId,
  readiness,
  error,
}: {
  orgId: string;
  readiness: RepoReadiness | null;
  error: unknown;
}) {
  if (error) return <ErrorState error={error} />;
  if (!readiness) return null;
  const total = readiness.declared ?? readiness.connected;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <p className="m-0 text-sm text-fg">
        <span className="font-semibold tabular-nums">
          {readiness.read} of {total}
        </span>{" "}
        {total === 1 ? "repository" : "repositories"} read
        {readiness.declared == null && (
          <Tooltip content="Nobody has said how many repositories make up this product yet. You can set it on the Repositories tab.">
            <Info className="ml-1.5 inline size-3.5 align-[-2px] text-muted" aria-label="About this count" />
          </Tooltip>
        )}
      </p>
      <Link to={`/orgs/${orgId}/product?tab=repos`} className="inline-flex items-center gap-1 text-sm">
        Manage repositories <ArrowRight className="size-3.5" aria-hidden />
      </Link>
    </div>
  );
}

// ADR 0141 §2: a push re-reads the code map and nothing else, so the product's
// understanding can legitimately lag the code. D11: this line only states that; the one
// control that triggers a fresh understanding pass lives with the questions (step 3).
export function CodeChangedBanner({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <p className={WARN}>
      <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden />
      The code changed since we last worked out what your product is. Re-run understanding in step 3 to catch up.
    </p>
  );
}

// ADR 0157 §5: the label is the action, never the outcome. `Queued…`/`Running…` describe
// this button's own live job and are what it reads while disabled; a terminal status goes
// in the status line below, never on the control.
function rerunButtonLabel(jobStatus: string | null): string {
  if (jobStatus === "queued") return "Queued…";
  if (jobStatus === "running") return "Running…";
  return "Re-run understanding";
}

function rerunStatusLine(jobStatus: string | null): string | null {
  if (jobStatus === "succeeded") return "Last run finished.";
  // The job's own `error` still surfaces through the page-level `actionError` banner.
  if (jobStatus === "failed") return "The last run failed.";
  return null;
}

// D11/D13: the one control that applies a person's answers. Admin-only, matching the
// route's own 403 (`POST /api/products/{id}/understanding`); a member reads one line
// instead. Review Note 7: one job, one poll — the page renders this same element wherever
// it appears. `emphasis` only picks the button's weight, so a step with other work shows
// it as a secondary action.
export function RerunUnderstanding({
  isAdmin,
  busy,
  jobStatus,
  onRerun,
  emphasis = "primary",
}: {
  isAdmin: boolean;
  busy: boolean;
  jobStatus: string | null;
  onRerun: () => void;
  emphasis?: "primary" | "secondary";
}) {
  if (!isAdmin) return <p className={LINE}>An admin can re-run understanding.</p>;
  const jobLive = jobStatus === "queued" || jobStatus === "running";
  const status = rerunStatusLine(jobStatus);
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Tooltip content="Uses your answers and the current code to work out what your product is, and asks new questions if any are left.">
        <Button
          variant={emphasis === "primary" ? "default" : "secondary"}
          size="sm"
          disabled={busy || jobLive}
          loading={jobLive}
          onClick={onRerun}
        >
          {!jobLive && <RefreshCw className="size-3.5" aria-hidden />}
          {rerunButtonLabel(jobStatus)}
        </Button>
      </Tooltip>
      {status && (
        <span className="text-xs text-muted" role="status">
          {status}
        </span>
      )}
    </div>
  );
}
