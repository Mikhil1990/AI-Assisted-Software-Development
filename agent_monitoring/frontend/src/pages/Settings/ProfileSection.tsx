// A person's own name and job title (ADR 0181). Per-user and global, never per-org; email is
// the identity anchor and stays read-only. Saving replaces the cached identity so the nav's
// account row changes without a reload.
import { useState } from "react";
import { updateMyProfile } from "../../api";
import ErrorState from "../../components/ErrorState";
import { INPUT } from "../../components/card-parts";
import { Button } from "@/components/ui/button";
import { useIdentity, useSetIdentity } from "../../identity";
import { NOTE, Panel } from "./parts";

export function ProfileSection() {
  const identity = useIdentity();
  const setIdentity = useSetIdentity();
  const [firstName, setFirstName] = useState(identity.first_name ?? "");
  const [lastName, setLastName] = useState(identity.last_name ?? "");
  const [jobTitle, setJobTitle] = useState(identity.job_title ?? "");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const me = await updateMyProfile({
        first_name: firstName.trim() || null,
        last_name: lastName.trim() || null,
        job_title: jobTitle.trim() || null,
      });
      setIdentity(me);
      setSaved(true);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel title="Profile" summary="Your name shows wherever you appear — the nav, member lists, and “Raised by” lines. It follows you across orgs.">
      {error ? <ErrorState error={error} /> : null}
      <form onSubmit={save} className="flex max-w-md flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm font-medium text-fg">
          Email
          <input className={INPUT} value={identity.email ?? ""} readOnly aria-readonly="true" />
          <span className={NOTE}>Managed by your sign-in provider.</span>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium text-fg">
          First name
          <input className={INPUT} value={firstName} onChange={(e) => setFirstName(e.target.value)} autoComplete="given-name" />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium text-fg">
          Last name
          <input className={INPUT} value={lastName} onChange={(e) => setLastName(e.target.value)} autoComplete="family-name" />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium text-fg">
          Job title
          <input className={INPUT} value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} autoComplete="organization-title" />
        </label>
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save"}
          </Button>
          {saved ? <span className={NOTE} role="status">Saved.</span> : null}
        </div>
      </form>
    </Panel>
  );
}
