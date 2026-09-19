// The work-request intake surface (unit D15, ADR 0104 §1/§2/§3, spec phase-d/23
// `tasks/02` Step 6). The only intake before this was a button inside repo settings —
// not a place anyone goes to report a bug. This is the "Raise a request" surface: a
// global overlay opened from the sidebar, the same pattern CommandPalette already
// established (a fire-and-forget `window` event, owned state in the listening
// component).
//
// Exactly a dropdown and a textarea, plus an optional PR URL and a repo selector
// (Review Note 8) — no stage picker, no persona orderer, no step editor. Submitting
// opens a dossier the same way the old Settings button did; that request IS the
// existing `level_1_decision` approval once it reaches level-1 (ADR 0104 §3) — nothing
// here opens a second stop.
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { X } from "lucide-react";
import { fetchRepoConnections, openDossier } from "../api";
import { useIdentity } from "../identity";
import type { RepoConnection, WorkKind } from "../types";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { INPUT } from "./card-parts";

// unit D15 (ADR 0104 §5, spec phase-d/23 `tasks/03` Step 8): exported so the level-1
// panel's kind-correction select (`Dossier.tsx`) shares this one label list rather than
// hand-copying a second one.
export const WORK_KINDS: { value: WorkKind; label: string }[] = [
  { value: "feature", label: "Feature" },
  { value: "enhancement", label: "Enhancement" },
  { value: "bug", label: "Bug" },
  { value: "incident", label: "Incident" },
  { value: "security", label: "Security" },
  { value: "tech_debt", label: "Tech debt" },
  { value: "hotfix", label: "Hotfix" },
  { value: "compliance", label: "Compliance" },
  { value: "other", label: "Other" },
];

export default function RaiseRequestModal() {
  const identity = useIdentity();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [repoId, setRepoId] = useState("");
  const [requestText, setRequestText] = useState("");
  const [workKind, setWorkKind] = useState<WorkKind | "">("");
  const [prUrl, setPrUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    function handleOpen(e: Event) {
      const detail = (e as CustomEvent<{ repoId?: string }>).detail;
      setOpen(true);
      setError(null);
      setRequestText("");
      setWorkKind("");
      setPrUrl("");
      fetchRepoConnections(identity.org_id)
        .then((rows) => {
          setRepos(rows);
          setRepoId(detail?.repoId || rows[0]?.id || "");
        })
        .catch(() => setRepos([]));
    }
    window.addEventListener("agent-platform:raise-request", handleOpen);
    return () => window.removeEventListener("agent-platform:raise-request", handleOpen);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [identity.org_id]);

  async function handleSubmit() {
    if (!requestText.trim() || !workKind) return;
    if (!repoId) {
      setError("No repo is connected yet — connect one under Product before raising a request.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const dossier = await openDossier(identity.org_id, repoId, {
        requestText: requestText.trim(),
        workKind,
        prUrl: prUrl.trim() || undefined,
      });
      setOpen(false);
      navigate(`/orgs/${identity.org_id}/dossiers/${dossier.id}`);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const LABEL = "text-sm text-muted";
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="flex flex-col gap-2.5">
        <div className="flex items-center justify-between">
          <DialogTitle>Raise a request</DialogTitle>
          <DialogClose asChild>
            <Button variant="ghost" size="icon" aria-label="Close">
              <X className="size-4" aria-hidden />
            </Button>
          </DialogClose>
        </div>
        <DialogDescription className="sr-only">
          Describe a problem or a change; a feature page is opened for it.
        </DialogDescription>
        <label className={LABEL} htmlFor="raise-request-text">
          What's the problem or the change you need?
        </label>
        <textarea
          id="raise-request-text"
          className={`${INPUT} w-full resize-y`}
          rows={5}
          value={requestText}
          onChange={(e) => setRequestText(e.target.value)}
          placeholder="Describe what needs to happen…"
        />
        <div className="flex gap-3">
          <div className="flex flex-1 flex-col gap-1">
            <label className={LABEL} htmlFor="raise-request-kind">
              Kind
            </label>
            <select
              id="raise-request-kind"
              className={INPUT}
              value={workKind}
              onChange={(e) => setWorkKind(e.target.value as WorkKind)}
            >
              <option value="" disabled>
                Select a kind…
              </option>
              {WORK_KINDS.map((k) => (
                <option key={k.value} value={k.value}>
                  {k.label}
                </option>
              ))}
            </select>
          </div>
          {repos.length > 1 && (
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <label className={LABEL} htmlFor="raise-request-repo">
                Repo
              </label>
              <select
                id="raise-request-repo"
                className={`${INPUT} min-w-0`}
                value={repoId}
                onChange={(e) => setRepoId(e.target.value)}
              >
                {repos.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.remote_url}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
        <label className={LABEL} htmlFor="raise-request-pr">
          PR URL (optional)
        </label>
        <input
          id="raise-request-pr"
          className={INPUT}
          value={prUrl}
          onChange={(e) => setPrUrl(e.target.value)}
          placeholder="https://…"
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
          <Button size="sm" disabled={busy || !requestText.trim() || !workKind} onClick={handleSubmit}>
            {busy ? "Submitting…" : "Submit request"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
