import { NavLink } from "react-router-dom";
import { logout } from "../api";
import { useIdentity } from "../identity";

export default function Nav() {
  const identity = useIdentity();
  const currentOrg = identity.orgs.find((o) => o.id === identity.org_id);
  const linkClass = ({ isActive }: { isActive: boolean }) => `nav-link${isActive ? " active" : ""}`;

  async function handleSignOut() {
    await logout();
    window.location.href = "/app";
  }

  return (
    <nav className="top-nav">
      <span className="brand">Agent Monitoring</span>
      <NavLink to="/" end className={linkClass}>
        Dashboard
      </NavLink>
      <NavLink to="/runs" className={linkClass}>
        Runs
      </NavLink>
      <NavLink to="/approvals" className={linkClass}>
        Approvals
      </NavLink>
      <NavLink to="/agents" className={linkClass}>
        Agents
      </NavLink>
      <NavLink to="/settings" className={linkClass}>
        Settings
      </NavLink>
      <span className="nav-identity">
        {currentOrg?.name ?? identity.org_id}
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
