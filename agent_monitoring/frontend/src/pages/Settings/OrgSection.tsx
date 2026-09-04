// The org identity section: rename, switch, and create.
//
// Split out of the former single-file pages/Settings.tsx.
import { useState } from "react";
import {
  createOrg,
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

      <CreateOrgControl />
    </section>
  );
}

export function CreateOrgControl() {
  const [newOrgName, setNewOrgName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [created, setCreated] = useState(false);

  async function handleCreate() {
    if (!newOrgName.trim()) return;
    setBusy(true);
    setError(null);
    setCreated(false);
    try {
      await createOrg(newOrgName.trim());
      setNewOrgName("");
      setCreated(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h3>Create another organization</h3>
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        <input className="input" type="text" placeholder="New org name" value={newOrgName} onChange={(e) => setNewOrgName(e.target.value)} />
        <button className="btn" disabled={busy || !newOrgName.trim()} onClick={handleCreate}>
          {busy ? "Creating…" : "Create"}
        </button>
      </div>
      {created && (
        <p className="hint">
          Created, and you&apos;re a member. Use the org switcher in the sidebar to switch into it.
        </p>
      )}
    </>
  );
}

