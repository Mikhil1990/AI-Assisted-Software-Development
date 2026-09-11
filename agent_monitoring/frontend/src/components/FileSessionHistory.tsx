import { useState } from "react";
import { fetchFileContext } from "../api";
import Markdown from "./Markdown";
import type { FileContextResponse } from "../types";

// Backs scope item 6 (spec-plan.md, task 02 Step 6): "a human can read the session
// history for a file." RunDetail is the closest existing view that already lists a
// run's touched files (task 02 Step 7's "whatever view already shows a file") — no
// dedicated per-file page exists yet in this codebase to reuse instead. A digest here
// is evidence, not instruction (Contracts) — read-only, no "apply" affordance.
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
    <div>
      <h2>Session history</h2>
      <div className="file-chips">
        {files.map((f) => (
          <button
            key={f}
            className={`file-chip${selected === f ? " active" : ""}`}
            onClick={() => handleSelect(f)}
          >
            {f}
          </button>
        ))}
      </div>
      {loading && <p className="hint">Loading…</p>}
      {error != null && <p className="hint">Session history unavailable for this file.</p>}
      {context && context.digests.length === 0 && !loading && (
        <p className="hint">No prior session digests touch {selected}.</p>
      )}
      {context?.digests.map((d) => (
        <details key={d.session_id} className="agent-section">
          <summary>
            {d.title}
            <span style={{ color: "var(--text-muted)", fontSize: 12, marginLeft: 8 }}>
              {d.reviewed ? "reviewed" : "unreviewed"}
            </span>
          </summary>
          <Markdown>{d.digest_markdown}</Markdown>
        </details>
      ))}
    </div>
  );
}
