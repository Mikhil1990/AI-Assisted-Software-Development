// Org-level role slots (ADR 0151 §2). A step with no feature behind it goes to the person
// holding the matching slot; with nobody assigned, an admin covers it. Admins assign; every
// member can see who holds what (ADR 0037).
import { useEffect, useState } from "react";
import { assignOrgPersona, fetchOrgMembers, fetchOrgPersonas } from "../../api";
import { personaLabel } from "../../copy";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { INPUT } from "../../components/card-parts";
import { useIdentity } from "../../identity";
import { memberName, membersById } from "../../members";
import type { OrgMember, OrgPersona } from "../../types";
import { Panel, Row, RowList } from "./parts";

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
  const assigned = ORG_ROLES.filter((p) => holder(p)).length;
  const summary = loading || error ? undefined : `${assigned} of ${ORG_ROLES.length} roles assigned · an admin covers the rest`;

  return (
    <Panel title="Roles" summary={summary}>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : (
        <RowList label="Roles">
          {ORG_ROLES.map((persona) => (
            <Row key={persona}>
              <span className="min-w-[160px] flex-1 text-sm font-medium text-fg">{personaLabel(persona)}</span>
              {isAdmin ? (
                <div className="flex flex-col items-end gap-1">
                  <select
                    className={INPUT}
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
                </div>
              ) : holder(persona) ? (
                <span className="text-sm text-fg">{memberName(byId.get(holder(persona)), holder(persona))}</span>
              ) : (
                <span className="text-sm text-muted">Nobody — an admin covers it</span>
              )}
            </Row>
          ))}
        </RowList>
      )}
    </Panel>
  );
}
