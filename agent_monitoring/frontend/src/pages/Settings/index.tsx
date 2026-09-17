import ConnectCloudSection from "../../components/ConnectCloud";
import { PageHeader } from "../../components/ui";
import { MembersSection } from "./MembersSection";
import { NotificationPreferencesSection } from "./NotificationPreferencesSection";
import { OrgRolesSection } from "./OrgRolesSection";
import { OrgSection } from "./OrgSection";
import { ReposSection } from "./ReposSection";
import { RuntimeConfigSection } from "./RuntimeConfigSection";
import { SchedulesSection } from "./SchedulesSection";
import { TokensSection } from "./TokensSection";

// Eight panels used to render as one unbroken scroll of several thousand lines of markup,
// with nothing telling a first-time admin which of them they actually needed. Same panels,
// same order within each group, now grouped by what the reader is trying to do — and the
// three that only matter to whoever wires up automation are behind one disclosure.
//
// The grouping and the collapsed state are identical for every member (ADR 0018/0037):
// nothing here branches on who is viewing. The panels themselves still hide or disable
// their own admin-only controls, exactly as before.
export default function Settings() {
  return (
    <div>
      <PageHeader
        title="Settings"
        description="Your team, the repositories you've connected, and how this workspace is set up."
      />

      <h2 className="settings-group">Your team</h2>
      <OrgSection />
      <MembersSection />
      <OrgRolesSection />

      <h2 className="settings-group">Connected work</h2>
      <ReposSection />
      <ConnectCloudSection />

      <h2 className="settings-group">Notifications</h2>
      <NotificationPreferencesSection />

      <details className="settings-advanced">
        <summary>
          Advanced — model settings, API tokens and scheduled runs
        </summary>
        <div className="settings-advanced-body">
          <RuntimeConfigSection />
          <TokensSection />
          <SchedulesSection />
        </div>
      </details>
    </div>
  );
}
