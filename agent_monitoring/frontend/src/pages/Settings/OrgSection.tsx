// The org identity section: rename and switch. In-app org creation was retired
// (unit P8, ADR 0091 VD10) — the only way to found a new org is a founder link
// from the product owner; there is no in-app "create another org" control.
//
// Split out of the former single-file pages/Settings.tsx.
import { useState } from "react";
import {
  renameOrg,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import { useIdentity } from "../../identity";

export function OrgSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const currentOrg = identity.orgs.find((o) => o.id === identity.org_id);
  const [name, setName] = useState(currentOrg?.name ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);

  async function handleSave() {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await renameOrg(identity.org_id, name.trim());
      setSaved(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Organization</h2>
      {error ? <ErrorState error={error} /> : null}
      {isAdmin ? (
        <>
          <div className="settings-row">
            <input
              className="input"
              type="text"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setSaved(false);
              }}
            />
            <button className="btn" disabled={busy || !name.trim() || name.trim() === currentOrg?.name} onClick={handleSave}>
              {busy ? "Saving…" : "Rename"}
            </button>
          </div>
          {saved && <p className="hint">Saved.</p>}
        </>
      ) : (
        <p className="settings-row">{currentOrg?.name}</p>
      )}
    </section>
  );
}

