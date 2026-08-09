import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";

/**
 * Workspace-level configuration for the Knowledge Graph.
 *
 * Loaded from `.vscode/kg.config.json` if present, otherwise from VS Code
 * settings (`codebaseKg.*`). Secrets (API tokens / PATs) are never read here —
 * those live in the VS Code `secrets` vault and are injected at call time.
 */
export interface KgConfig {
  llm: LlmConfig;
  confluence?: ConfluenceConfig;
  azureDevOps?: AzureDevOpsConfig;
}

export interface LlmConfig {
  provider: "none" | "local" | "copilot" | "coding-tool-bridge";
  localEndpoint?: string;
  model?: string;
  shellCommand?: string; // for coding-tool-bridge: command that reads a prompt on stdin, prints completion on stdout
}

export interface ConfluenceConfig {
  host: string; // e.g. your-org.atlassian.net
  spaceIds?: string[]; // Confluence Cloud v2 API uses space IDs
  pageIds?: string[]; // optional: restrict to these page roots
  email?: string; // Cloud: Atlassian account email (token in secrets)
}

export interface AzureDevOpsConfig {
  org: string;
  project: string;
  wiql?: string; // optional query to select work items; defaults to work items referenced by recent commits
}

const DEFAULT: KgConfig = {
  llm: { provider: "none" },
};

export function loadConfig(workspaceRoot: string): KgConfig {
  const file = path.join(workspaceRoot, ".vscode", "kg.config.json");
  try {
    if (fs.existsSync(file)) {
      const raw = fs.readFileSync(file, "utf8");
      const parsed = JSON.parse(raw) as Partial<KgConfig>;
      return {
        llm: { ...DEFAULT.llm, ...parsed.llm },
        confluence: parsed.confluence,
        azureDevOps: parsed.azureDevOps,
      };
    }
  } catch {
    // fall through to settings
  }

  const cfg = vscode.workspace.getConfiguration("codebaseKg");
  const llm = cfg.get<Partial<LlmConfig>>("llm", {});
  const confluence = cfg.get<Partial<ConfluenceConfig>>("confluence", undefined as any);
  const azureDevOps = cfg.get<Partial<AzureDevOpsConfig>>("azureDevOps", undefined as any);
  return {
    llm: { ...DEFAULT.llm, ...llm } as LlmConfig,
    confluence: confluence as ConfluenceConfig | undefined,
    azureDevOps: azureDevOps as AzureDevOpsConfig | undefined,
  };
}
