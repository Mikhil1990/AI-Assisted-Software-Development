// Settings is four pages behind a sub-nav — Team, Cloud, Notifications, Advanced (ADR 0162
// principle 6, ADR 0165). Repositories moved to Product. Every page renders the same for every
// member (ADR 0018/0037): nothing here branches on who is viewing; each panel hides or disables
// its own admin-only controls, exactly as before.
import { useEffect, useState } from "react";
import { NavLink, Navigate, useLocation, useParams } from "react-router-dom";
import { Bell, Cloud, SlidersHorizontal, UserRound, Users, type LucideIcon } from "lucide-react";
import { fetchRepoConnections } from "../../api";
import ConnectCloudSection from "../../components/ConnectCloud";
import Loading from "../../components/Loading";
import { cn } from "@/lib/utils";
import { useIdentity } from "../../identity";
import { MembersSection } from "./MembersSection";
import { NotificationPreferencesSection } from "./NotificationPreferencesSection";
import { OrgRolesSection } from "./OrgRolesSection";
import { ProfileSection } from "./ProfileSection";
import { OrgSection } from "./OrgSection";
import { RuntimeConfigSection } from "./RuntimeConfigSection";
import { SchedulesSection } from "./SchedulesSection";
import { TokensSection } from "./TokensSection";

export type SettingsSection = "profile" | "team" | "cloud" | "notifications" | "advanced";

const SECTIONS: { key: SettingsSection; label: string; icon: LucideIcon }[] = [
  { key: "profile", label: "Profile", icon: UserRound },
  { key: "team", label: "Team", icon: Users },
  { key: "cloud", label: "Cloud", icon: Cloud },
  { key: "notifications", label: "Notifications", icon: Bell },
  { key: "advanced", label: "Advanced", icon: SlidersHorizontal },
];

function SettingsBody({ section }: { section: SettingsSection }) {
  switch (section) {
    case "profile":
      return <ProfileSection />;
    case "team":
      return (
        <>
          <OrgSection />
          <MembersSection />
          <OrgRolesSection />
        </>
      );
    case "cloud":
      return <ConnectCloudSection />;
    case "notifications":
      return <NotificationPreferencesSection />;
    case "advanced":
      return (
        <>
          <RuntimeConfigSection />
          <TokensSection />
          <SchedulesSection />
        </>
      );
  }
}

// A bare `/settings` lands on Team — or on Product's Repositories when the org has no
// repository yet (a read that *succeeded* empty), the same rule as Home's setup state. The
// GitHub install callback still redirects to `/settings?github_install=…&repo=…` (server side,
// unchanged); the query is forwarded to where the repository now lives.
function SettingsLanding({ orgId }: { orgId: string }) {
  const { search } = useLocation();
  const [target, setTarget] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(search);
    if (params.get("github_install")) {
      params.set("tab", "repos");
      setTarget(`/orgs/${orgId}/product?${params.toString()}`);
      return;
    }
    let cancelled = false;
    fetchRepoConnections(orgId)
      .then((repos) => {
        if (!cancelled) setTarget(repos.length === 0 ? `/orgs/${orgId}/product?tab=repos` : `/orgs/${orgId}/settings/team`);
      })
      .catch(() => {
        if (!cancelled) setTarget(`/orgs/${orgId}/settings/team`);
      });
    return () => {
      cancelled = true;
    };
  }, [orgId, search]);

  return target ? <Navigate to={target} replace /> : <Loading />;
}

export default function Settings() {
  const { section } = useParams<{ section?: string }>();
  const identity = useIdentity();
  const orgId = identity.org_id;
  const active = SECTIONS.find((s) => s.key === section);

  if (!active) {
    return section ? <Navigate to={`/orgs/${orgId}/settings/team`} replace /> : <SettingsLanding orgId={orgId} />;
  }

  return (
    <div className="flex max-w-[1180px] flex-col gap-5">
      <h1 className="m-0 text-2xl font-semibold text-fg">Settings</h1>
      <div className="flex flex-col gap-5 md:flex-row md:items-start">
        <nav
          aria-label="Settings pages"
          className="flex flex-wrap gap-1 md:sticky md:top-4 md:w-48 md:shrink-0 md:flex-col md:flex-nowrap"
        >
          {SECTIONS.map(({ key, label, icon: Icon }) => (
            <NavLink
              key={key}
              to={`/orgs/${orgId}/settings/${key}`}
              className={({ isActive }) =>
                cn(
                  "inline-flex items-center gap-2 whitespace-nowrap rounded-sm px-3 py-2 text-sm font-medium no-underline hover:no-underline",
                  isActive ? "bg-accent-soft text-accent-fg" : "text-muted hover:bg-surface-sunken hover:text-fg",
                )
              }
            >
              <Icon className="size-4" aria-hidden />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <SettingsBody section={active.key} />
        </div>
      </div>
    </div>
  );
}
