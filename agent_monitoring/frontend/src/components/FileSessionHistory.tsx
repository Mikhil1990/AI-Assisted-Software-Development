import { useState } from "react";
import { fetchFileContext } from "../api";
import Markdown from "./Markdown";
import { PROSE, Reveal } from "./card-parts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { FileContextResponse } from "../types";

// Earlier sessions that touched a run's files (spec-plan.md phase-d/09, task 02 Step 6): context
// for the run, so it stays on the run page. A digest here is evidence, not instruction — read-only,
// no "apply" affordance. Nothing is requested until a file is chosen.
export default function FileSessionHistory({ files }: { files: string[] }) {
  const [selected, setSelected] = useState<string | null>(null);
  const [context, setContext] = useState<FileContextResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function handleSelect(path: string) {
    setSelected(path);
    setContext(null);
    setError(null);
    setLoading(true);
    fetchFileContext(path)
      .then(setContext)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  if (files.length === 0) return null;

  return (
    <Reveal label={`Earlier work on these files (${files.length})`}>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Files this run changed">
        {files.map((f) => (
          <Button
            key={f}
            size="sm"
            variant="secondary"
            aria-pressed={selected === f}
            className={selected === f ? "border-accent bg-accent-soft text-accent-fg" : undefined}
            onClick={() => handleSelect(f)}
          >
            <span className="max-w-[320px] truncate font-mono text-xs">{f}</span>
          </Button>
        ))}
      </div>
      {loading && <p className="m-0 text-sm text-muted">Loading…</p>}
      {error != null && <p className="m-0 text-sm text-warning">Earlier work is unavailable for this file.</p>}
      {context && context.digests.length === 0 && !loading && (
        <p className="m-0 text-sm text-muted">No earlier sessions touched {selected}.</p>
      )}
      {context?.digests.map((d) => (
        <Reveal
          key={d.session_id}
          label={
            <span className="flex items-center gap-2">
              {d.title}
              <Badge tone={d.reviewed ? "success" : "neutral"}>{d.reviewed ? "Checked" : "Not checked yet"}</Badge>
            </span>
          }
        >
          <div className={PROSE}>
            <Markdown>{d.digest_markdown}</Markdown>
          </div>
        </Reveal>
      ))}
    </Reveal>
  );
}
