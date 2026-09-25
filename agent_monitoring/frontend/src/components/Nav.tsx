import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  Bot,
  Building2,
  Check,
  ChevronsUpDown,
  CircleHelp,
  House,
  Inbox,
  Layers,
  Menu,
  LogOut,
  MessagesSquare,
  Monitor,
  Moon,
  Plus,
  Search,
  Settings,
  Sun,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { fetchStats, logout, switchOrg } from "../api";
import { BrandMark } from "./ui/brand-mark";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { useIdentity } from "../identity";

type ThemePreference = "light" | "dark" | "system";

export default function Nav() {
  const identity = useIdentity();
  const currentOrg = identity.orgs.find((o) => o.id === identity.org_id);
  const [pendingApprovals, setPendingApprovals] = useState<number | null>(null);
  const [switching, setSwitching] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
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
      .then((stats) => setPendingApprovals(stats.pending_items ?? stats.pending_approvals))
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

  function chooseTheme(next: ThemePreference) {
    setTheme(next);
    // "system" is the absence of a preference, so it is stored by removing the key rather
    // than by writing a third value the pre-paint script would then have to special-case.
    if (next === "system") localStorage.removeItem("vyomgrid-theme-v2");
    else localStorage.setItem("vyomgrid-theme-v2", next);
  }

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

  // Following a link, or firing the New request / Search buttons, closes the drawer.
  function closeOnNavigate(e: React.MouseEvent) {
    if ((e.target as HTMLElement).closest("a, [data-close]")) setMenuOpen(false);
  }

  // The person's name, else their email (ADR 0181 §4) — the ladder's first two rungs.
  const userLabel = identity.display_name || identity.email || "";

  // Below 768px the sidebar is a top bar with a menu button that opens the same links, in
  // the same order, as a drawer (ADR 0018: what renders is unchanged; only the container
  // is). From 768px to 860px it stays the icon rail (`rail:` variant, styles.css).
  const inner = (
    <>
      <div className="flex items-center gap-2.5 px-2 pb-3 rail:justify-center rail:px-0">
          <BrandMark size={16} />
          <span className="text-md font-semibold tracking-tight text-fg rail:hidden">VyomGrid</span>
        </div>

        {/* unit D15 (ADR 0104 §1): the work-request intake lives in the shell, not inside
            repo settings. It is the shell's one creation action, so it looks like one. */}
        <Button
          className="w-full justify-start rail:justify-center rail:px-0"
          onClick={() => window.dispatchEvent(new CustomEvent("agent-platform:raise-request"))}
          aria-label="New request"
          data-close
        >
          <Plus className="size-4" />
          <span className="rail:hidden">New request</span>
        </Button>

        <button
          type="button"
          onClick={() => window.dispatchEvent(new CustomEvent("agent-platform:open-palette"))}
          className="mb-3 mt-1.5 flex h-8 w-full cursor-pointer items-center gap-2 rounded-sm border border-border bg-surface px-2.5 font-sans text-sm text-faint transition-colors hover:border-border-strong hover:text-muted rail:justify-center rail:px-0"
          aria-label="Search"
          data-close
        >
          <Search className="size-3.5" />
          <span className="flex-1 text-left rail:hidden">Search</span>
          <kbd className="rounded-[5px] border border-border bg-surface-sunken px-1.5 font-sans text-[11px] text-faint rail:hidden">⌘K</kbd>
        </button>

        <div className="flex flex-1 flex-col gap-0.5">
          <NavItem to={`/orgs/${identity.org_id}/`} end icon={House} label="Home" />
          <NavItem to={`/orgs/${identity.org_id}/approvals`} icon={Inbox} label="Inbox">
            {!!pendingApprovals && (
              <span className="nav-badge ml-auto rounded-pill bg-accent px-1.5 text-[11px] font-semibold leading-[18px] text-on-accent rail:absolute rail:right-1 rail:top-0.5">
                {pendingApprovals}
              </span>
            )}
          </NavItem>
          <NavItem to={`/orgs/${identity.org_id}/activity`} icon={Activity} label="Activity" />
          <NavItem to={`/orgs/${identity.org_id}/product`} icon={Layers} label="Product" />
          <NavItem to={`/orgs/${identity.org_id}/agents`} icon={Bot} label="Agents" />
          <NavItem to={`/orgs/${identity.org_id}/sessions`} icon={MessagesSquare} label="Sessions" />

          <div className="mt-auto flex flex-col gap-0.5 pt-4">
            <NavItem to={`/orgs/${identity.org_id}/settings`} icon={Settings} label="Settings" />
            {/* Not org-scoped: the help pages carry no org data and must open for someone
                whose org has nothing connected yet. */}
            <NavItem to="/help" icon={CircleHelp} label="Help" />
          </div>
        </div>

        <div className="mt-2 flex flex-col gap-2 border-t border-border pt-3">
          <div className="flex items-center gap-2 px-1 rail:justify-center rail:px-0">
            <Building2 className="size-3.5 shrink-0 text-faint rail:hidden" aria-hidden />
            {identity.orgs.length > 1 ? (
              <select
                className="h-7 min-w-0 flex-1 cursor-pointer rounded-sm border border-border bg-surface px-1.5 font-sans text-sm text-fg rail:hidden"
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
              <span className="min-w-0 flex-1 truncate text-sm font-medium text-fg rail:hidden">
                {currentOrg?.name ?? identity.org_id}
              </span>
            )}
          </div>

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                className="flex w-full cursor-pointer items-center gap-2 rounded-sm border-0 bg-transparent p-1 text-left font-sans hover:bg-surface rail:justify-center"
                aria-label="Account and theme"
              >
                <Avatar name={userLabel} />
                <span className="min-w-0 flex-1 truncate text-sm text-muted rail:hidden">{userLabel}</span>
                <ChevronsUpDown className="size-3.5 text-faint rail:hidden" aria-hidden />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent side="top" align="start">
              <DropdownMenuItem asChild>
                <NavLink to={`/orgs/${identity.org_id}/settings/profile`}>
                  <UserRound />
                  Profile
                </NavLink>
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuLabel>Theme</DropdownMenuLabel>
              {(["light", "dark", "system"] as const).map((pref) => {
                const Icon = pref === "light" ? Sun : pref === "dark" ? Moon : Monitor;
                return (
                  <DropdownMenuItem key={pref} onSelect={() => chooseTheme(pref)}>
                    <Icon />
                    <span className="flex-1 capitalize">{pref}</span>
                    {theme === pref && <Check className="!text-accent-fg" aria-label="current" />}
                  </DropdownMenuItem>
                );
              })}
              <DropdownMenuSeparator />
              <DropdownMenuItem onSelect={handleSignOut}>
                <LogOut />
                Sign out
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
    </>
  );

  return (
    <>
      <header className="fixed inset-x-0 top-0 z-30 flex h-12 items-center gap-2 border-b border-border bg-surface-sunken px-3 md:hidden">
        <Dialog open={menuOpen} onOpenChange={setMenuOpen}>
          <DialogTrigger asChild>
            <Button variant="ghost" size="icon" aria-label="Open menu">
              <Menu className="size-4" aria-hidden />
              {!!pendingApprovals && <span className="sr-only">{pendingApprovals} waiting in your inbox</span>}
            </Button>
          </DialogTrigger>
          <DialogContent placement="left" onClick={closeOnNavigate}>
            <DialogTitle className="sr-only">Menu</DialogTitle>
            <DialogDescription className="sr-only">Move between the main areas of VyomGrid.</DialogDescription>
            <nav aria-label="Main" className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
              {inner}
            </nav>
          </DialogContent>
        </Dialog>
        <BrandMark size={16} />
        <span className="text-md font-semibold tracking-tight text-fg">VyomGrid</span>
        {!!pendingApprovals && (
          <span className="ml-auto rounded-pill bg-accent px-1.5 text-[11px] font-semibold leading-[18px] text-on-accent" aria-hidden>
            {pendingApprovals}
          </span>
        )}
      </header>
      <nav
        aria-label="Main"
        className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col gap-1 border-r border-border bg-surface-sunken px-3 py-4 md:flex rail:w-16 rail:px-2"
      >
        {inner}
      </nav>
    </>
  );
}

function NavItem({
  to,
  end,
  icon: Icon,
  label,
  children,
}: {
  to: string;
  end?: boolean;
  icon: LucideIcon;
  label: string;
  children?: React.ReactNode;
}) {
  return (
    <NavLink
      to={to}
      end={end}
      title={label}
      className={({ isActive }) =>
        cn(
          "relative flex h-8 items-center gap-2.5 rounded-sm px-2.5 text-sm font-medium no-underline transition-colors hover:no-underline rail:justify-center rail:px-0",
          isActive ? "bg-surface text-fg shadow-1" : "text-muted hover:bg-surface hover:text-fg",
        )
      }
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="rail:hidden">{label}</span>
      {children}
    </NavLink>
  );
}
