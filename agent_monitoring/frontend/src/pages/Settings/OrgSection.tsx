// The org identity panel: rename. In-app org creation was retired (unit P8, ADR 0091 VD10) —
// a new org is only founded from a founder link; there is no in-app "create another org".
import { useState } from "react";
import { renameOrg } from "../../api";
import ErrorState from "../../components/ErrorState";
import { INPUT } from "../../components/card-parts";
import { Button } from "@/components/ui/button";
import { useIdentity } from "../../identity";
import { Panel } from "./parts";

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
    <Panel title="Organization" summary={isAdmin ? undefined : currentOrg?.name}>
      {error ? <ErrorState error={error} /> : null}
      {isAdmin && (
        <div className="flex flex-wrap items-center gap-2">
          <input
            aria-label="Organization name"
            className={`${INPUT} min-w-[240px] flex-1`}
            type="text"
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              setSaved(false);
            }}
          />
          <Button disabled={busy || !name.trim() || name.trim() === currentOrg?.name} onClick={handleSave}>
            {busy ? "Saving…" : "Rename"}
          </Button>
          {saved && <span className="text-sm text-success">Saved</span>}
        </div>
      )}
    </Panel>
  );
}
