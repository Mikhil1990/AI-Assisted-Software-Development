import { AlertTriangle, Cable } from "lucide-react";
import type { ProductSeam } from "../../api";
import { humaniseKey } from "../../copy";
import { Badge } from "@/components/ui/badge";
import ErrorState from "../../components/ErrorState";
import { CARD, CARD_BODY, CARD_HEAD, CARD_TITLE, LINE } from "./ui";

// The consumers we can name. An `unknown` row is not a part — the badge below says it.
function known(s: ProductSeam) {
  return s.consumers.filter((c) => c.evidence !== "unknown");
}

// The Connections tab (ADR 0164 §3). unit U2 (`tasks/06` Step 4, ADR 0134 §5, VD10): the
// roster, read-only — no edit control here, that stays wherever the roster is authored.
// unit U3 (VD14): the parts themselves are the tree in step 2; connections between parts
// are not in the tree and have no other home. D1: a failed read says so; an empty roster
// says so too, now that this is a whole tab rather than one card among many.
export function ConnectionsBetweenParts({ seams, error }: { seams: ProductSeam[] | null; error: unknown }) {
  return (
    <section className={CARD}>
      <header className={CARD_HEAD}>
        <Cable className="size-4 text-muted" aria-hidden />
        <h2 className={`${CARD_TITLE} flex-1`}>Connections between parts</h2>
        {seams && seams.length > 0 && <Badge>{seams.length}</Badge>}
      </header>
      <div className={CARD_BODY}>
        {error ? (
          <ErrorState error={error} />
        ) : seams === null ? null : seams.length === 0 ? (
          <p className={LINE}>No connections between parts found yet.</p>
        ) : (
          <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-md border border-border p-0">
            {seams.map((s) => (
              <li key={s.seam_key} className="flex flex-col gap-1.5 px-4 py-3">
                <span className="break-all font-mono text-sm text-fg">{s.identifier}</span>
                <span className="text-xs text-muted">
                  Provided by <strong className="font-medium text-fg">{humaniseKey(s.provider_block_key)}</strong>
                  {known(s).length > 0 && (
                    <>
                      {" · used by "}
                      {known(s).map((c) => humaniseKey(c.consumer_block_key)).join(", ")}
                    </>
                  )}
                  {s.consumers.length === 0 && s.consumers_state === "known" && " · nothing uses it yet"}
                </span>
                {/* ADR 0093 §5: an unknown consumer is never shown as "no consumers". */}
                {s.consumers_state === "unknown" && (
                  <Badge tone="warning" className="self-start">
                    <AlertTriangle aria-hidden />
                    Some users of it may be missing, worth a check
                  </Badge>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
