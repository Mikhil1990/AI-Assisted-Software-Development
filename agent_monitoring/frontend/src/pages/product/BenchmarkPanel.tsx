// The rework tracker (unit D8, ADR 0094 §5, spec phase-d/17 tasks/09), on Product's
// Features tab since spec phase-b/56 (ADR 0184 §4) — one entry per closed request. Read-only: the two signals side by side and the not-classified count (ADR 0250 §3), no
// configuration, no target, no traffic-light — the benchmark gates nothing.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CircleHelp, RotateCcw, Unplug } from "lucide-react";
import { ensureOrgProductProfile, fetchProductBenchmark } from "../../api";
import type { ProductBenchmark, ProductBenchmarkFeature } from "../../types";
import { Reveal, SummaryTiles } from "../../components/card-parts";
import Markdown from "../../components/Markdown";
import { WORK_KINDS } from "../../components/RaiseRequestModal";
import { formatDateTime } from "../../format";
import { stripFrontmatter } from "../Sessions";
import { CARD, CARD_BODY, CARD_HEAD, CARD_TITLE } from "./ui";

const CLASSIFICATION: Record<ProductBenchmarkFeature["human_classification"], string> = {
  fine: "Looked fine",
  something_wrong: "Something was wrong",
  not_classified: "Differed from the plan — not classified",
};

// The server's four readings (`agent_monitoring/benchmark.py`) in plain words. A reading
// this map doesn't know is shown as sent rather than dropped.
const READING: Record<string, string> = {
  "success — low callbacks and predicted matched actual": "Went as planned.",
  "silent drift — zero callbacks but predicted did not match actual": "No questions came back, but it changed more than planned.",
  "callbacks and drift — both signals need attention": "Questions came back and it changed more than planned.",
  "callbacks logged; predicted matched actual": "Questions came back; the changes matched the plan.",
};

export function BenchmarkPanel({ orgId }: { orgId: string }) {
  const [benchmark, setBenchmark] = useState<ProductBenchmark | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await ensureOrgProductProfile(orgId);
        const data = await fetchProductBenchmark(profile.id);
        if (!cancelled) setBenchmark(data);
      } catch (e) {
        if (!cancelled) setError(e);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [orgId]);

  // A failed read says so; it never breaks Product (and never silently vanishes, ADR 0162).
  if (error) {
    return (
      <section className={CARD}>
        <div className={CARD_BODY}>
          <p className="m-0 text-sm text-muted">Finished features could not be loaded just now. Try again in a moment.</p>
        </div>
      </section>
    );
  }
  if (!benchmark) return null;
  if (benchmark.per_feature.length === 0) {
    return (
      <section className={CARD}>
        <header className={CARD_HEAD}>
          <RotateCcw className="size-4 text-muted" aria-hidden />
          <h2 className={`${CARD_TITLE} flex-1`}>Finished features</h2>
        </header>
        <div className={CARD_BODY}>
          <p className="m-0 text-sm text-muted">
            No finished features yet. A request appears here once its closing go/no-go is decided, with how often
            it came back and what was learned.
          </p>
        </div>
      </section>
    );
  }

  const notClassified = benchmark.per_feature.filter((f) => f.human_classification === "not_classified").length;

  return (
    <section className={CARD}>
      <header className={CARD_HEAD}>
        <RotateCcw className="size-4 text-muted" aria-hidden />
        {/* grow (basis auto), not flex-1 (basis 0): a basis-0 title never pushes the window
            text to its own line, so on a phone the window keeps its width and starves the
            title into a narrow column. With basis auto the window wraps below it instead;
            desktop pixels are unchanged (both still fit on one line and the title grows). */}
        <h2 className={`${CARD_TITLE} grow`}>How often finished features came back</h2>
        <span className="text-xs text-muted">{benchmark.window}</span>
      </header>
      <div className={CARD_BODY}>
        <SummaryTiles
          tiles={[
            { label: "Came back with questions", value: benchmark.callbacks, icon: RotateCcw, tone: "text-accent-fg" },
            {
              label: "Because of a part we didn't know used it",
              value: benchmark.unknown_consumer_callbacks,
              icon: Unplug,
              tone: "text-warning",
            },
            { label: "Differed, not classified", value: notClassified, icon: CircleHelp, tone: "text-info" },
          ]}
        />
        <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-md border border-border p-0">
          {benchmark.per_feature.map((f) => (
            <li key={f.dossier_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 text-sm">
              <Link to={`/orgs/${orgId}/dossiers/${f.dossier_id}`} className="font-medium">
                {f.heading}
              </Link>
              <span className="text-xs text-muted">
                {WORK_KINDS.find((k) => k.value === f.work_kind)?.label ?? "Request"}
                {f.closed_at && <> · Closed {formatDateTime(f.closed_at)}</>}
              </span>
              <span className="w-full" />
              <span className="text-muted">
                came back {f.callbacks} {f.callbacks === 1 ? "time" : "times"}
                {f.unknown_consumer_callbacks > 0 && ` (${f.unknown_consumer_callbacks} from an unexpected user)`}
              </span>
              <span className="text-muted">
                {f.unpredicted} unexpected {f.unpredicted === 1 ? "change" : "changes"}, {f.unreached} planned but not
                touched
              </span>
              <span className="text-muted">{CLASSIFICATION[f.human_classification] ?? f.human_classification}</span>
              {f.joint_reading && (
                <span className="w-full text-xs text-muted">{READING[f.joint_reading] ?? f.joint_reading}</span>
              )}
              <div className="w-full">
                {f.digest_markdown ? (
                  <Reveal label="What was learned">
                    <Markdown>{stripFrontmatter(f.digest_markdown)}</Markdown>
                  </Reveal>
                ) : (
                  <span className="text-xs text-muted">No summary was written for this request.</span>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
