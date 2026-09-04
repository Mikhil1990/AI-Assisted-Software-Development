import ConnectCloudSection from "../../components/ConnectCloud";
import { PageHeader } from "../../components/ui";
import { MembersSection } from "./MembersSection";
import { NotificationPreferencesSection } from "./NotificationPreferencesSection";
import { OrgSection } from "./OrgSection";
import { ReposSection } from "./ReposSection";
import { RuntimeConfigSection } from "./RuntimeConfigSection";
import { SchedulesSection } from "./SchedulesSection";
import { TokensSection } from "./TokensSection";

export default function Settings() {
  return (
    <div>
      <PageHeader
        title="Settings"
        description="Organization, members, connected repos, API tokens, schedules, and notifications."
      />
      <OrgSection />
      <MembersSection />
      <ReposSection />
      <RuntimeConfigSection />
      <ConnectCloudSection />
      <TokensSection />
      <SchedulesSection />
      <NotificationPreferencesSection />
    </div>
  );
}
