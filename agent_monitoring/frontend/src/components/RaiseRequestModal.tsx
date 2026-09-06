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

  if (!open) return null;

  async function handleSubmit() {
    if (!requestText.trim() || !workKind || !repoId) return;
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

  return (
    <div className="command-palette-overlay" onClick={() => setOpen(false)}>
      <div className="raise-request-modal" onClick={(e) => e.stopPropagation()}>
        <div className="raise-request-header">
          <h2>Raise a request</h2>
          <button onClick={() => setOpen(false)} title="Close" aria-label="Close">
            <X size={16} />
          </button>
        </div>
        <label className="hint" htmlFor="raise-request-text">
          What's the problem or the change you need?
        </label>
        <textarea
          id="raise-request-text"
          className="raise-request-textarea"
          rows={5}
          value={requestText}
          onChange={(e) => setRequestText(e.target.value)}
          placeholder="Describe what needs to happen…"
        />
        <div className="raise-request-row">
          <div>
            <label className="hint" htmlFor="raise-request-kind">
              Kind
            </label>
            <select
              id="raise-request-kind"
              className="select"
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
            <div>
              <label className="hint" htmlFor="raise-request-repo">
                Repo
              </label>
              <select
                id="raise-request-repo"
                className="select"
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
        <label className="hint" htmlFor="raise-request-pr">
          PR URL (optional)
        </label>
        <input
          id="raise-request-pr"
          className="input"
          value={prUrl}
          onChange={(e) => setPrUrl(e.target.value)}
          placeholder="https://…"
        />
        {error ? <p className="raise-request-error">{String(error)}</p> : null}
        <div className="raise-request-footer">
          <button className="btn btn-sm" onClick={() => setOpen(false)}>
            Cancel
          </button>
          <button
            className="btn btn-sm btn-primary"
            disabled={busy || !requestText.trim() || !workKind || !repoId}
            onClick={handleSubmit}
          >
            {busy ? "Submitting…" : "Submit request"}
          </button>
        </div>
      </div>
    </div>
  );
}
