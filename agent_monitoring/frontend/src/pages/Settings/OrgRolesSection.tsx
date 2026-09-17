// Org-level role slots (ADR 0151 §2). A step with no feature dossier behind it goes to the
// person holding the matching slot here; with nobody assigned, an admin covers it. Admins
// assign; every member can see who holds what (ADR 0037).
import { useEffect, useState } from "react";
import { assignOrgPersona, fetchOrgMembers, fetchOrgPersonas } from "../../api";
import { personaLabel } from "../../copy";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { useIdentity } from "../../identity";
import { memberName, membersById } from "../../members";
import type { OrgMember, OrgPersona } from "../../types";

const ORG_ROLES = ["tech_lead", "product_manager", "architect", "sre_ops"];

export function OrgRolesSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [slots, setSlots] = useState<OrgPersona[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [saveErrors, setSaveErrors] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    Promise.all([fetchOrgMembers(identity.org_id), fetchOrgPersonas(identity.org_id)])
      .then(([m, s]) => {
        setMembers(m);
        setSlots(s);
      })
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [identity.org_id]);

  async function handleAssign(persona: string, userId: string) {
    if (!userId) return;
    setBusy(persona);
    setSaveErrors((prev) => ({ ...prev, [persona]: null }));
    try {
      await assignOrgPersona(identity.org_id, persona, userId);
      load();
    } catch (e) {
      setSaveErrors((prev) => ({ ...prev, [persona]: e }));
    } finally {
      setBusy(null);
    }
  }

  const byId = membersById(members);
  const holder = (persona: string) => slots.find((s) => s.persona === persona)?.user_id ?? "";

  return (
    <section className="card settings-section">
      <h2>Org roles</h2>
      <p className="hint">
        Work that isn't part of a feature — pull request reviews, plans, product facts — goes to the person in the
        matching role. If nobody is assigned, an admin covers it.
      </p>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Role</th>
              <th>Assigned to</th>
            </tr>
          </thead>
          <tbody>
            {ORG_ROLES.map((persona) => (
              <tr key={persona}>
                <td>{personaLabel(persona)}</td>
                <td>
                  {isAdmin ? (
                    <>
                      <select
                        className="input"
                        aria-label={`${personaLabel(persona)} assignee`}
                        value={holder(persona)}
                        disabled={busy === persona}
                        onChange={(e) => handleAssign(persona, e.target.value)}
                      >
                        <option value="" disabled>
                          Nobody — an admin covers it
                        </option>
                        {members.map((m) => (
                          <option key={m.user_id} value={m.user_id}>
                            {memberName(m, m.user_id)}
                          </option>
                        ))}
                      </select>
                      {saveErrors[persona] ? <ErrorState error={saveErrors[persona]} /> : null}
                    </>
                  ) : holder(persona) ? (
                    memberName(byId.get(holder(persona)), holder(persona))
                  ) : (
                    <span className="cell-muted">Nobody — an admin covers it</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
