// "Record incident" (ADR 0174 §8, spec phase-b/48 tasks/02): the only writer of incident memory.
// It offers new or returned log signals only — the server never lists a known one.
import { useState } from "react";
import { X } from "lucide-react";
import { fetchIncidentCandidates, recordIncident } from "../api";
import type { LogSignal } from "../api";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { INPUT } from "./card-parts";

export default function RecordIncidentButton({ productId }: { productId: string }) {
  const [open, setOpen] = useState(false);
  const [candidates, setCandidates] = useState<LogSignal[]>([]);
  const [signalId, setSignalId] = useState("");
  const [title, setTitle] = useState("");
  const [severity, setSeverity] = useState("");
  const [summary, setSummary] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState(false);

  function openForm() {
    setOpen(true);
    setError(null);
    setDone(false);
    setSignalId("");
    setTitle("");
    setSeverity("");
    setSummary("");
    fetchIncidentCandidates(productId).then(setCandidates).catch(() => setCandidates([]));
  }

  function pick(id: string) {
    setSignalId(id);
    const signal = candidates.find((c) => c.id === id);
    if (signal) setTitle(signal.masked_template.slice(0, 120));
  }

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await recordIncident(productId, {
        title: title.trim(),
        severity: severity.trim() || undefined,
        summary: summary.trim() || undefined,
        signal_id: signalId || undefined,
      });
      setDone(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const LABEL = "text-sm text-muted";
  return (
    <>
      <Button variant="secondary" size="sm" onClick={openForm}>
        Record incident
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="flex flex-col gap-2.5">
          <div className="flex items-center justify-between">
            <DialogTitle>Record incident</DialogTitle>
            <DialogClose asChild>
              <Button variant="ghost" size="icon" aria-label="Close">
                <X className="size-4" aria-hidden />
              </Button>
            </DialogClose>
          </div>
          <DialogDescription className="sr-only">Save an incident to the product's memory.</DialogDescription>
          {done ? (
            <p className="m-0 text-sm text-fg">Recorded.</p>
          ) : (
            <>
              <label className={LABEL} htmlFor="record-incident-signal">
                From a new or returned log error (optional)
              </label>
              <select id="record-incident-signal" className={INPUT} value={signalId} onChange={(e) => pick(e.target.value)}>
                <option value="">None — describe it below</option>
                {candidates.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.state === "fixed" ? "Returned: " : "New: "}
                    {c.masked_template.slice(0, 80)}
                  </option>
                ))}
              </select>
              <label className={LABEL} htmlFor="record-incident-title">
                Title
              </label>
              <input id="record-incident-title" className={INPUT} value={title} onChange={(e) => setTitle(e.target.value)} />
              <label className={LABEL} htmlFor="record-incident-severity">
                Severity (optional)
              </label>
              <input id="record-incident-severity" className={INPUT} value={severity} onChange={(e) => setSeverity(e.target.value)} />
              <label className={LABEL} htmlFor="record-incident-summary">
                What happened (optional)
              </label>
              <textarea
                id="record-incident-summary"
                className={`${INPUT} w-full resize-y`}
                rows={4}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
              />
              {error ? (
                <p role="alert" className="m-0 text-sm text-danger">
                  {String(error)}
                </p>
              ) : null}
              <div className="mt-1 flex justify-end gap-2">
                <Button variant="secondary" size="sm" onClick={() => setOpen(false)}>
                  Cancel
                </Button>
                <Button size="sm" disabled={busy || !title.trim()} onClick={submit}>
                  {busy ? "Saving…" : "Record incident"}
                </Button>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
