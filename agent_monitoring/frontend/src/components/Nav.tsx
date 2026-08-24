import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { fetchStats, logout, switchOrg } from "../api";
import { useIdentity } from "../identity";

export default function Nav() {
  const identity = useIdentity();
  const currentOrg = identity.orgs.find((o) => o.id === identity.org_id);
  const linkClass = ({ isActive }: { isActive: boolean }) => `nav-link${isActive ? " active" : ""}`;
  const [pendingApprovals, setPendingApprovals] = useState<number | null>(null);
  const [switching, setSwitching] = useState(false);

  useEffect(() => {
    fetchStats()
      .then((stats) => setPendingApprovals(stats.pending_approvals))
      .catch(() => setPendingApprovals(null));
  }, [identity.org_id]);

  async function handleSignOut() {
    await logout();
    window.location.href = "/app";
  }

  // Full reload to the new org's URL root (task 02 Before-you-start #5) — the same path
  // App.tsx's OrgShell uses for a mismatched deep link, so a switch always lands on a
  // clean, correctly-scoped render rather than a partial in-place refetch.
  async function handleOrgChange(e: React.ChangeEvent<HTMLSelectElement>) {
    const orgId = e.target.value;
    if (orgId === identity.org_id) return;
    setSwitching(true);
    try {
      await switchOrg(orgId);
      window.location.href = `/app/orgs/${orgId}/`;
    } catch {
      setSwitching(false);
    }
  }

  return (
    <nav className="top-nav">
      <span className="brand">Agent Monitoring</span>
      <NavLink to={`/orgs/${identity.org_id}/approvals`} className={linkClass}>
        Inbox
        {!!pendingApprovals && <span className="nav-badge">{pendingApprovals}</span>}
      </NavLink>
      <NavLink to={`/orgs/${identity.org_id}/`} end className={linkClass}>
        Activity
      </NavLink>
      <NavLink to={`/orgs/${identity.org_id}/agents`} className={linkClass}>
        Agents
      </NavLink>
      <NavLink to={`/orgs/${identity.org_id}/sessions`} className={linkClass}>
        Sessions
      </NavLink>
      <NavLink to={`/orgs/${identity.org_id}/settings`} className={linkClass}>
        Settings
      </NavLink>
      <span className="nav-identity">
        {identity.orgs.length > 1 ? (
          <select
            className="org-switcher"
            value={identity.org_id}
            disabled={switching}
            onChange={handleOrgChange}
            aria-label="Switch organization"
          >
            {identity.orgs.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        ) : (
          <>{currentOrg?.name ?? identity.org_id}</>
        )}
        {identity.auth_mode === "hosted" && (
          <>
            {" · "}
            <button className="link-button" onClick={handleSignOut}>
              Sign out
            </button>
          </>
        )}
      </span>
    </nav>
  );
}
