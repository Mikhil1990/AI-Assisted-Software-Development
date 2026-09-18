import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { Activity, Bot, Building2, CircleHelp, FilePlus2, Inbox, Layers, LogOut, MessagesSquare, Monitor, Moon, Search, Settings, Sun } from "lucide-react";
import { fetchStats, logout, switchOrg } from "../api";
import { BrandMark } from "./ui";
import { useIdentity } from "../identity";

type ThemePreference = "light" | "dark" | "system";

const THEME_CYCLE: Record<ThemePreference, ThemePreference> = {
  light: "dark",
  dark: "system",
  system: "light",
};

// The label names the *current* state and what the click does, because the icon alone
// cannot say which of the three the viewer is in.
const THEME_LABEL: Record<ThemePreference, string> = {
  light: "Light theme — switch to dark",
  dark: "Dark theme — switch to system",
  system: "System theme — switch to light",
};

export default function Nav() {
  const identity = useIdentity();
  const currentOrg = identity.orgs.find((o) => o.id === identity.org_id);
  const linkClass = ({ isActive }: { isActive: boolean }) => `sidebar-link${isActive ? " active" : ""}`;
  const [pendingApprovals, setPendingApprovals] = useState<number | null>(null);
  const [switching, setSwitching] = useState(false);
  // Three states: an explicit "light"/"dark", or "system" (the key absent) which follows
  // the OS. The key is versioned because the previous one was written on every mount (not
  // only on toggle), so every existing user has a "dark" value whether or not they ever
  // chose it — reading that key would have made the default flip invisible to exactly the
  // people already using the app. Storing only on toggle is what keeps "never chose"
  // distinguishable from a real preference, and so what makes "system" expressible at all.
  const [theme, setTheme] = useState<ThemePreference>(() => {
    const stored = localStorage.getItem("vyomgrid-theme-v2");
    return stored === "dark" || stored === "light" ? stored : "system";
  });

  useEffect(() => {
    fetchStats()
      .then((stats) => setPendingApprovals(stats.pending_approvals))
      .catch(() => setPendingApprovals(null));
  }, [identity.org_id]);

  // Reflect the theme onto <html>, but do NOT persist here: writing on mount is what made
  // "never chose" indistinguishable from a real preference. Persisting is the toggle's job.
  // In "system" mode we also have to re-apply when the OS flips while the tab is open.
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || (theme === "system" && media.matches);
      if (dark) document.documentElement.dataset.theme = "dark";
      else delete document.documentElement.dataset.theme;
    };
    apply();
    if (theme !== "system") return;
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [theme]);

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
    <nav className="sidebar">
      <div className="sidebar-brand">
        <BrandMark size={16} />
        <span className="brand-name">VyomGrid</span>
      </div>

      <button
        className="sidebar-search"
        onClick={() => window.dispatchEvent(new CustomEvent("agent-platform:open-palette"))}
      >
        <Search size={14} />
        <span className="sidebar-label">Search…</span>
        <kbd>⌘K</kbd>
      </button>

      {/* unit D15 (ADR 0104 §1, spec phase-d/23 `tasks/02` Step 6): the work-request
          intake, in the shell rather than tucked inside repo settings — the only
          creation action the shell already exposes outside a page (the search
          button above), same fire-and-forget event pattern. */}
      <button
        className="sidebar-search"
        onClick={() => window.dispatchEvent(new CustomEvent("agent-platform:raise-request"))}
      >
        <FilePlus2 size={14} />
        <span className="sidebar-label">Raise a request</span>
      </button>

      <div className="sidebar-nav">
        <div className="sidebar-section">Workspace</div>
        <NavLink to={`/orgs/${identity.org_id}/approvals`} className={linkClass}>
          <Inbox size={15} />
          <span className="sidebar-label">Inbox</span>
          {!!pendingApprovals && <span className="nav-badge">{pendingApprovals}</span>}
        </NavLink>
        <NavLink to={`/orgs/${identity.org_id}/`} end className={linkClass}>
          <Activity size={15} />
          <span className="sidebar-label">Activity</span>
        </NavLink>
        <NavLink to={`/orgs/${identity.org_id}/product`} className={linkClass}>
          <Layers size={15} />
          <span className="sidebar-label">Product</span>
        </NavLink>
        <NavLink to={`/orgs/${identity.org_id}/agents`} className={linkClass}>
          <Bot size={15} />
          <span className="sidebar-label">Agents</span>
        </NavLink>
        <NavLink to={`/orgs/${identity.org_id}/sessions`} className={linkClass}>
          <MessagesSquare size={15} />
          <span className="sidebar-label">Sessions</span>
        </NavLink>

        <div className="sidebar-section">Configure</div>
        <NavLink to={`/orgs/${identity.org_id}/settings`} className={linkClass}>
          <Settings size={15} />
          <span className="sidebar-label">Settings</span>
        </NavLink>
        {/* Not org-scoped: the help pages carry no org data and must open for someone
            whose org has nothing connected yet. */}
        <NavLink to="/help" className={linkClass}>
          <CircleHelp size={15} />
          <span className="sidebar-label">Help</span>
        </NavLink>
      </div>

      <div className="sidebar-footer">
        <div className="org-switcher-wrap">
          <Building2 size={14} />
          {identity.orgs.length > 1 ? (
            <select
              className="select org-switcher"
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
            <span className="org-name">{currentOrg?.name ?? identity.org_id}</span>
          )}
          <button
            className="theme-toggle"
            onClick={() => {
              const next = THEME_CYCLE[theme];
              setTheme(next);
              // "system" is the absence of a preference, so it is stored by removing the
              // key rather than by writing a third value the pre-paint script would then
              // have to special-case.
              if (next === "system") localStorage.removeItem("vyomgrid-theme-v2");
              else localStorage.setItem("vyomgrid-theme-v2", next);
            }}
            title={THEME_LABEL[theme]}
            aria-label={THEME_LABEL[theme]}
          >
            {theme === "light" ? <Sun size={14} /> : theme === "dark" ? <Moon size={14} /> : <Monitor size={14} />}
          </button>
        </div>
        <div className="sidebar-user">
          <span className="user-email">{identity.user_id ?? "signed in"}</span>
          <button onClick={handleSignOut} title="Sign out" aria-label="Sign out">
            <LogOut size={14} />
          </button>
        </div>
      </div>
    </nav>
  );
}
