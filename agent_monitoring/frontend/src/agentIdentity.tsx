import {
  Bot,
  FileText,
  GitCompare,
  GitPullRequest,
  Hammer,
  HeartPulse,
  Import,
  ListChecks,
  PlugZap,
  RefreshCw,
  ScanSearch,
  Server,
  ShieldCheck,
  Siren,
  Workflow,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import { agentLabel } from "./copy";
import { cn } from "@/lib/utils";

// Agents are visible actors (ADR 0162 principle 5): each one keeps the same icon and tint on
// every screen. The name still comes from copy.ts's AGENT_LABEL — this only adds the look.
// Tints avoid the danger colour so an agent never reads as a failure.
type Tone = "accent" | "info" | "success" | "warning" | "neutral";

const LOOK: Record<string, { icon: LucideIcon; tone: Tone; does?: string }> = {
  product_understanding: { icon: ScanSearch, tone: "accent", does: "Reads your code and drafts what your product is and does." },
  change_impact: { icon: GitCompare, tone: "info", does: "Works out what a code change touches before it merges." },
  incident_learning: { icon: Siren, tone: "warning", does: "Learns from past incidents so the same mistake is caught earlier." },
  code_correction: { icon: Wrench, tone: "success", does: "Proposes a fix for a problem it found, for a person to review." },
  feature_planning: { icon: ListChecks, tone: "accent", does: "Turns a request into a plan a person can approve." },
  feature_build: { icon: Hammer, tone: "success", does: "Builds an approved plan, checked against the scope that was agreed." },
  infrastructure: { icon: Server, tone: "info", does: "Proposes changes to your cloud setup. It never applies them." },
  devops: { icon: Workflow, tone: "info", does: "Proposes changes to your build and deploy pipelines. It never applies them." },
  sre: { icon: HeartPulse, tone: "warning", does: "Reviews how reliable your setup is and flags the weak spots." },
  infra_audit: { icon: ShieldCheck, tone: "info", does: "Compares your cloud with what you declared and lists the differences." },
  audit: { icon: ShieldCheck, tone: "info", does: "Checks the code against your architecture rules and reports what breaks them." },
  onboarding: { icon: PlugZap, tone: "accent", does: "Connects a repository and reads it for the first time." },
  onboard: { icon: PlugZap, tone: "accent" },
  product_import: { icon: Import, tone: "accent", does: "Reads every connected repository, in order, to build your product picture." },
  pr_review: { icon: GitPullRequest, tone: "info", does: "Reviews a pull request for what it changes." },
  impact_pr: { icon: GitPullRequest, tone: "info" },
  session_digest: { icon: FileText, tone: "neutral", does: "Writes up what a work session learned." },
  reindex: { icon: RefreshCw, tone: "neutral" },
  reindex_push: { icon: RefreshCw, tone: "neutral" },
  // The `agent-cli` command names runs and jobs carry in `action` (copy.ts AGENT_LABEL).
  impact: { icon: GitCompare, tone: "info" },
  correct: { icon: Wrench, tone: "success" },
  plan: { icon: ListChecks, tone: "accent" },
  build: { icon: Hammer, tone: "success" },
  understand_product: { icon: ScanSearch, tone: "accent" },
  onboard_repo: { icon: PlugZap, tone: "accent" },
  infra_audit_live: { icon: ShieldCheck, tone: "info" },
  infra_propose: { icon: Server, tone: "info" },
  pipeline_audit: { icon: Workflow, tone: "info" },
  pipeline_author: { icon: Workflow, tone: "info" },
  pipeline_rerun_proposal: { icon: Workflow, tone: "info" },
  sre_digest: { icon: HeartPulse, tone: "warning" },
  write_session_digest: { icon: FileText, tone: "neutral" },
  review: { icon: GitPullRequest, tone: "info" },
};

const TINT: Record<Tone, string> = {
  accent: "bg-accent-soft text-accent-fg",
  info: "bg-info-soft text-info",
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  neutral: "bg-surface-sunken text-muted",
};

export interface AgentIdentity {
  name: string;
  icon: LucideIcon;
  tone: Tone;
  // One line on what the agent does; only the registry agents carry one.
  does?: string;
}

// The `action` a run or job carries → the registry agent that ran it. Only the sure ones are
// listed: an action with no entry (`pipeline_audit` could be DevOps or the infra audit; `reindex*`
// belongs to no agent) is not guessed at, so the Agents page shows no activity line for it rather than a wrong one.
const CANONICAL: Record<string, string> = {
  impact: "change_impact",
  impact_pr: "change_impact",
  correct: "code_correction",
  plan: "feature_planning",
  build: "feature_build",
  understand_product: "product_understanding",
  onboard: "onboarding",
  onboard_repo: "onboarding",
  infra_audit_live: "infra_audit",
  write_session_digest: "session_digest",
  review: "pr_review",
  sre_digest: "sre",
  infra_propose: "infrastructure",
  pipeline_author: "devops",
  pipeline_rerun_proposal: "devops",
};

export function canonicalAgent(action: string | null | undefined): string | null {
  const key = (action ?? "").replace(/-/g, "_").toLowerCase();
  if (!key) return null;
  return CANONICAL[key] ?? (LOOK[key]?.does ? key : null);
}

export function agentIdentity(action: string | null | undefined): AgentIdentity {
  const key = (action ?? "").replace(/-/g, "_").toLowerCase();
  const look = LOOK[key] ?? { icon: Bot, tone: "neutral" as Tone };
  return { name: agentLabel(action), ...look };
}

// The agent's tinted icon. Decorative: the name is always printed beside it.
export function AgentAvatar({ action, size = "md" }: { action: string | null | undefined; size?: "sm" | "md" }) {
  const { icon: Icon, tone } = agentIdentity(action);
  return (
    <span
      className={cn(
        "grid shrink-0 place-items-center rounded-sm",
        size === "sm" ? "size-6" : "size-8",
        TINT[tone],
      )}
      aria-hidden
    >
      <Icon className={size === "sm" ? "size-3.5" : "size-4"} />
    </span>
  );
}
