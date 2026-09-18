import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { ApiError, fetchApprovalDelta } from "../api";
import type { ApprovalDelta } from "../types";
import { Button } from "@/components/ui/button";
import UnifiedDiff from "./UnifiedDiff";
import { Reveal } from "./card-parts";

// ADR 0113: a section signer can see what changed since the last signature — on the Inbox
// card and on Product's sign-off row alike. Loaded on first open; a failed load is said
// inline and never blocks signing.
export default function SectionDelta({ approvalId }: { approvalId: string }) {
  const [delta, setDelta] = useState<ApprovalDelta | null>(null);
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  // `404`: the section was never signed, so there is nothing to compare — not a failure.
  const [neverSigned, setNeverSigned] = useState(false);

  async function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    if (delta || neverSigned) return;
    setFailed(null);
    try {
      setDelta(await fetchApprovalDelta(approvalId));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setNeverSigned(true);
      else setFailed(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <Button variant="ghost" size="sm" className="self-start" aria-expanded={open} onClick={toggle}>
        <ChevronDown className={`size-3.5 transition-transform ${open ? "" : "-rotate-90"}`} aria-hidden />
        What changed since it was last signed
      </Button>
      {open && neverSigned && (
        <p className="m-0 text-sm text-muted">
          This section has not been signed before, so there is nothing to compare. Read it in full instead.
        </p>
      )}
      {open && failed && (
        <p className="m-0 text-sm text-muted">
          We could not load what changed ({failed}). This does not stop you from deciding.
        </p>
      )}
      {open && delta && (
        <div className="flex flex-col gap-2">
          <UnifiedDiff diff={delta.prose_diff || "(no textual difference)"} />
          {delta.current_artifacts.length > 0 && (
            <Reveal label={`Based on ${delta.current_artifacts.length} ${delta.current_artifacts.length === 1 ? "file" : "files"}`}>
              <ul className="m-0 pl-4 text-xs text-muted">
                {delta.current_artifacts.map((a) => (
                  <li key={`${a.artifact_path}:${a.source}`}>
                    <code>{a.artifact_path}</code> ({a.source})
                  </li>
                ))}
              </ul>
            </Reveal>
          )}
        </div>
      )}
    </div>
  );
}
