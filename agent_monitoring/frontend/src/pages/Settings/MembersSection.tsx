// The org members list and the invite control (ADR 0045: admin gates config).
import { useEffect, useState } from "react";
import { fetchOrgMembers, inviteMember, setMemberRole } from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { INPUT } from "../../components/card-parts";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDateTime } from "../../format";
import { useIdentity } from "../../identity";
import type { OrgMember } from "../../types";
import { NOTE, Panel, Row, RowList } from "./parts";

export function MembersSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [inviteError, setInviteError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [roleErrors, setRoleErrors] = useState<Record<string, unknown>>({});
  const [roleBusy, setRoleBusy] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchOrgMembers(identity.org_id)
      .then(setMembers)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [identity.org_id]);

  async function handleInvite() {
    if (!email.trim()) return;
    setBusy(true);
    setInviteError(null);
    try {
      await inviteMember(identity.org_id, email.trim());
      setEmail("");
      load();
    } catch (e) {
      setInviteError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleRoleChange(userId: string, role: "admin" | "member") {
    setRoleBusy(userId);
    setRoleErrors((prev) => ({ ...prev, [userId]: null }));
    try {
      await setMemberRole(identity.org_id, userId, role);
      load();
    } catch (e) {
      // The last-admin 409 (and any other rejection) surfaces here, not pre-blocked
      // client-side — the endpoint's guard is the source of truth (phase-b/36 tasks/03, VD9).
      setRoleErrors((prev) => ({ ...prev, [userId]: e }));
    } finally {
      setRoleBusy(null);
    }
  }

  const admins = members.filter((m) => m.role === "admin").length;
  const summary = loading || error ? undefined : `${members.length} ${members.length === 1 ? "member" : "members"} · ${admins} ${admins === 1 ? "admin" : "admins"}`;

  return (
    <Panel title="Members" summary={summary}>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : members.length === 0 && !error ? (
        <p className={NOTE}>No members yet.</p>
      ) : (
        <RowList label="Members">
          {members.map((m) => (
            <Row key={m.user_id}>
              <Avatar name={m.display_name ?? m.email} className="size-8" />
              <div className="flex min-w-0 flex-1 basis-36 flex-col">
                <span className="truncate text-sm font-medium text-fg">{m.display_name ?? m.email}</span>
                {m.display_name ? <span className="truncate text-xs text-muted">{m.email}</span> : null}
              </div>
              <span className="text-xs text-muted">Joined {formatDateTime(m.joined_at)}</span>
              {isAdmin ? (
                <div className="flex flex-col items-end gap-1">
                  <select
                    aria-label={`Role for ${m.email}`}
                    className={INPUT}
                    value={m.role}
                    disabled={roleBusy === m.user_id}
                    onChange={(e) => handleRoleChange(m.user_id, e.target.value as "admin" | "member")}
                  >
                    <option value="admin">Admin</option>
                    <option value="member">Member</option>
                  </select>
                  {roleErrors[m.user_id] ? <ErrorState error={roleErrors[m.user_id]} /> : null}
                </div>
              ) : (
                <Badge tone={m.role === "admin" ? "accent" : "neutral"}>{m.role === "admin" ? "Admin" : "Member"}</Badge>
              )}
            </Row>
          ))}
        </RowList>
      )}

      {isAdmin && (
        <div className="flex flex-col gap-2 border-t border-border pt-3">
          {inviteError ? <ErrorState error={inviteError} /> : null}
          <div className="flex flex-wrap items-center gap-2">
            <input
              aria-label="Teammate email"
              className={`${INPUT} min-w-[240px] flex-1`}
              type="email"
              placeholder="teammate@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <Button disabled={busy || !email.trim()} onClick={handleInvite}>
              {busy ? "Inviting…" : "Invite a teammate"}
            </Button>
          </div>
          <p className={NOTE}>They must have signed in once before they can be added; an invite adds them straight away.</p>
        </div>
      )}
    </Panel>
  );
}
