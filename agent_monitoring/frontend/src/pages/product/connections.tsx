import { useState } from "react";
import { AlertTriangle, Cable } from "lucide-react";
import {
  addSeamCaller,
  startFreshAsk,
  startFreshConfirmed,
  type ProductBlock,
  type ProductSeam,
  type StartFreshCounts,
} from "../../api";
import { humaniseKey } from "../../copy";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import ErrorState from "../../components/ErrorState";
import { INPUT } from "../../components/card-parts";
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
// Spec phase-b/91 VD7 (ADR 0244 §3): an admin names who calls a seam, from the product's other
// parts. The server swaps the seam's "unknown" row for the declared one in one step.
function AddCaller({
  productId,
  seam,
  blocks,
  onAdded,
}: {
  productId: string;
  seam: ProductSeam;
  blocks: ProductBlock[];
  onAdded: () => void;
}) {
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const options = blocks.filter((b) => b.block_key !== seam.provider_block_key);
  if (options.length === 0) return null;
  async function add() {
    setBusy(true);
    setErr(null);
    try {
      await addSeamCaller(productId, seam.seam_key, choice);
      setChoice("");
      onAdded();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <select
        className={`${INPUT} h-7 max-w-64 py-0`}
        aria-label={`Who calls ${seam.identifier}`}
        value={choice}
        disabled={busy}
        onChange={(e) => setChoice(e.target.value)}
      >
        <option value="">Who calls this?</option>
        {options.map((b) => (
          <option key={b.block_key} value={b.block_key}>
            {humaniseKey(b.block_key)}
          </option>
        ))}
      </select>
      <Button size="sm" variant="secondary" disabled={busy || !choice} loading={busy} onClick={add}>
        Add caller
      </Button>
      {err ? <ErrorState error={err} /> : null}
    </div>
  );
}

export function ConnectionsBetweenParts({
  seams,
  error,
  isAdmin = false,
  productId,
  blocks = [],
  onChanged,
}: {
  seams: ProductSeam[] | null;
  error: unknown;
  isAdmin?: boolean;
  productId?: string | null;
  blocks?: ProductBlock[];
  onChanged?: () => void;
}) {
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
                {s.consumers_state === "unknown" && isAdmin && productId && (
                  <AddCaller productId={productId} seam={s} blocks={blocks} onAdded={() => onChanged?.()} />
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

// Spec phase-b/91 VD9/VD10 (ADR 0244 §5): the second understanding button. It empties the parts
// roster (blocks, connections, callers — never the write-up, sign-offs or answers) and reads every
// repository again. The server counts what would be lost first; nothing starts until the person
// confirms. Admin-only, like Re-run understanding; one job, polled by the page.
export function StartFresh({
  isAdmin,
  productId,
  jobStatus,
  onStarted,
}: {
  isAdmin: boolean;
  productId: string | null;
  jobStatus: string | null;
  onStarted: (job: { job_id: string; status: string }) => void;
}) {
  const [counts, setCounts] = useState<StartFreshCounts | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  if (!isAdmin || !productId) return null;
  const jobLive = jobStatus === "queued" || jobStatus === "running";
  async function ask() {
    setBusy(true);
    setErr(null);
    try {
      setCounts(await startFreshAsk(productId as string));
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  }
  async function confirm() {
    setBusy(true);
    setErr(null);
    try {
      onStarted(await startFreshConfirmed(productId as string));
      setCounts(null);
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className={CARD}>
      <div className={`${CARD_BODY} gap-2 pt-4`}>
        <p className={LINE}>
          Start fresh forgets the parts and connections found so far, then reads every repository again. Your write-up,
          sign-offs and answers are kept.
        </p>
        {counts ? (
          <div role="alert" className="flex flex-col gap-2 rounded-md border border-border p-3">
            <p className={LINE}>
              This forgets {counts.parts} {counts.parts === 1 ? "part" : "parts"}, {counts.edited_descriptions} edited{" "}
              {counts.edited_descriptions === 1 ? "description" : "descriptions"} and {counts.declared_callers} caller
              {counts.declared_callers === 1 ? "" : "s"} you confirmed. Start fresh?
            </p>
            <div className="flex gap-2">
              <Button size="sm" disabled={busy} loading={busy} onClick={confirm}>
                Yes, start fresh
              </Button>
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => setCounts(null)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <div>
            <Button size="sm" variant="secondary" disabled={busy || jobLive} loading={busy} onClick={ask}>
              Start fresh
            </Button>
          </div>
        )}
        {err ? <ErrorState error={err} /> : null}
      </div>
    </section>
  );
}
