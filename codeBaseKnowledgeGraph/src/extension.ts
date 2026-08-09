import * as vscode from "vscode";
import * as path from "path";
import { GraphStore } from "./graph/store";
import { SymbolIngester } from "./ingestion/symbolIngester";
import { DocumentIngester } from "./ingestion/documentIngester";
import { GitIngester } from "./ingestion/gitIngester";
import { BuildIngester } from "./ingestion/buildIngester";
import { IdeSessionIngester } from "./ingestion/ideSessionIngester";
import { ContractIngester } from "./ingestion/contractIngester";
import { IngestionCoordinator } from "./ingestion/coordinator";
import { CommitClassifier } from "./ingestion/commitClassifier";
import { AzureDevOpsSync } from "./ingestion/azureDevOpsSync";
import { ConfluenceSync } from "./ingestion/confluenceSync";
import { QueryService } from "./bridge/queryService";
import { GraphHoverProvider } from "./ui/hoverProvider";
import { ImpactPanel } from "./ui/impactPanel";
import { SessionSidebar } from "./ui/sessionSidebar";
import { ContextPanel } from "./ui/contextPanel";
import { RestServer } from "./bridge/restServer";
import { LLMClient, createLlmClient } from "./bridge/llmClient";
import { buildContextMarkdown } from "./bridge/contextBuilder";
import { buildOperationContext, Operation, ContextParams } from "./bridge/operationContext";
import { loadConfig, KgConfig } from "./config";
import { nodeId, Node } from "./graph/types";

const SECRET_CONFLUENCE = "codebaseKg.confluence.apiToken";
const SECRET_ADO = "codebaseKg.azureDevOps.pat";

export interface KgApi {
  query(anchor: string, depth?: number): string;
  querySymbol(name: string): Node[];
  getContextMap(anchor: string, depth?: number): string;
  buildContext(operation: Operation, params: ContextParams): Promise<string>;
  stats(): { nodes: number; edges: number };
}

export function activate(context: vscode.ExtensionContext): KgApi {
  const folders = (vscode.workspace.workspaceFolders ?? []).map((f) => f.uri.fsPath);
  const workspaceRoot = folders[0];
  if (!workspaceRoot) {
    vscode.window.showWarningMessage("Knowledge Graph: no workspace folder open.");
    return { query: () => "", querySymbol: () => [], getContextMap: () => "", buildContext: () => Promise.resolve(""), stats: () => ({ nodes: 0, edges: 0 }) };
  }

  const config = loadConfig(workspaceRoot);
  const store = new GraphStore(workspaceRoot, folders);
  store.load();

  // WorkspaceRoot node (single, shared by all Repository nodes)
  store.upsertNode({
    id: nodeId("WorkspaceRoot", "workspace"),
    type: "WorkspaceRoot",
    label: vscode.workspace.name || path.basename(workspaceRoot),
    properties: { folders },
  });

  const symbolIngester = new SymbolIngester(store, workspaceRoot);
  const documentIngester = new DocumentIngester(store, workspaceRoot);
  const gitIngester = new GitIngester(store, workspaceRoot, folders);
  const buildIngester = new BuildIngester(store);
  const sessionIngester = new IdeSessionIngester();
  const query = new QueryService(store);
  const contractIngester = new ContractIngester(store, workspaceRoot, query);
  const llm: LLMClient = createLlmClient(config.llm);
  const classifier = new CommitClassifier(store, llm);

  const coordinator = new IngestionCoordinator(symbolIngester, documentIngester, contractIngester);
  coordinator.start();
  buildIngester.start();
  sessionIngester.start();

  const hoverProvider = new GraphHoverProvider(store, query);

  const hoverDisposable = vscode.languages.registerHoverProvider(
    [
      { scheme: "file", language: "typescript" },
      { scheme: "file", language: "javascript" },
      { scheme: "file", language: "typescriptreact" },
      { scheme: "file", language: "javascriptreact" },
    ],
    hoverProvider
  );

  const reindexCmd = vscode.commands.registerCommand("codebaseKg.reindex", () =>
    coordinator.ingestActiveEditor().then(() => {
      const s = store.stats();
      vscode.window.showInformationMessage(`Knowledge Graph: indexed. ${s.nodes} nodes, ${s.edges} edges.`);
    })
  );

  const statsCmd = vscode.commands.registerCommand("codebaseKg.stats", () => {
    const s = store.stats();
    const session = sessionIngester.getSession();
    const repos = store.nodesByType("Repository").length;
    const apis = store.nodesByType("APIInterface").length;
    const features = store.nodesByType("Feature").length;
    vscode.window.showInformationMessage(
      `Knowledge Graph: ${s.nodes} nodes, ${s.edges} edges | repos: ${repos} | APIs: ${apis} | features: ${features} | open files: ${session.openFiles.length}`
    );
  });

  const gitCmd = vscode.commands.registerCommand("codebaseKg.gitIngest", () =>
    gitIngester.ingest().then(
      (r) =>
        vscode.window.showInformationMessage(
          `Knowledge Graph: git ingested ${r.commits} commits, ${r.files} files across ${folders.length} repo(s).`
        ),
      (err) => vscode.window.showErrorMessage(`KG git ingest failed: ${err}`)
    )
  );

  const docCmd = vscode.commands.registerCommand("codebaseKg.docIngest", () =>
    documentIngester.ingestAll().then(
      (n) =>
        vscode.window.showInformationMessage(`Knowledge Graph: ingested ${n} markdown files.`),
      (err) => vscode.window.showErrorMessage(`KG doc ingest failed: ${err}`)
    )
  );

  const contractCmd = vscode.commands.registerCommand("codebaseKg.contractIngest", () =>
    contractIngester.ingestAll().then(
      (r) =>
        vscode.window.showInformationMessage(
          `Knowledge Graph: contracts ingested ${r.specs} spec file(s), ${r.apiNodes} API interface(s).`
        ),
      (err) => vscode.window.showErrorMessage(`KG contract ingest failed: ${err}`)
    )
  );

  const impactCmd = vscode.commands.registerCommand("codebaseKg.impact", () =>
    ImpactPanel.createOrShow(store, query)
  );

  const contextCmd = vscode.commands.registerCommand("codebaseKg.buildContext", () =>
    ContextPanel.createOrShow(store, llm, sessionIngester)
  );

  const classifyCmd = vscode.commands.registerCommand("codebaseKg.classifyCommits", () =>
    classifier.classify().then(
      (r) =>
        vscode.window.showInformationMessage(
          `Knowledge Graph: classified ${r.classified} commits (${r.bugFixes} bug-fix) via "${llm.provider}".`
        ),
      (err) => vscode.window.showErrorMessage(`KG classify failed: ${err}`)
    )
  );

  const confluenceCmd = vscode.commands.registerCommand("codebaseKg.confluenceSync", () =>
    runConfluenceSync(context, config, store, documentIngester, workspaceRoot)
  );
  const adoCmd = vscode.commands.registerCommand("codebaseKg.adoSync", () =>
    runAdoSync(context, config, store)
  );

  const sidebar = new SessionSidebar(store, query, sessionIngester);
  context.subscriptions.push(sidebar);

  // Local REST server (loopback only) — best effort; ignore port-in-use errors
  const restServer = new RestServer(store, query, llm);
  restServer.start().catch((err) => {
    vscode.window.showWarningMessage(`Knowledge Graph: REST server on :9998 not started (${err}).`);
  });

  context.subscriptions.push(
    coordinator,
    buildIngester,
    sessionIngester,
    hoverDisposable,
    reindexCmd,
    statsCmd,
    gitCmd,
    docCmd,
    contractCmd,
    impactCmd,
    contextCmd,
    classifyCmd,
    confluenceCmd,
    adoCmd,
    { dispose: () => restServer.stop().catch(() => {}) }
  );

  // initial ingestion: active code file, git history, markdown files, contracts, current diagnostics
  const active = vscode.window.activeTextEditor;
  if (active && isCode(active.document)) {
    symbolIngester.ingestFile(active.document.uri).then(
      () => contractIngester.scanCodeFile(active.document.uri).catch(() => {}),
      (err) => vscode.window.showErrorMessage(`KG ingest failed: ${err}`)
    );
  }
  gitIngester.ingest().catch((err) =>
    vscode.window.showErrorMessage(`KG git ingest failed: ${err}`)
  );
  documentIngester.ingestAll().catch((err) =>
    vscode.window.showErrorMessage(`KG doc ingest failed: ${err}`)
  );
  contractIngester.ingestAll().catch((err) =>
    vscode.window.showErrorMessage(`KG contract ingest failed: ${err}`)
  );
  buildIngester.reconcileAll();

  // exported API for other VS Code extensions
  const api: KgApi = {
    query: (anchor: string, depth?: number) => buildContextMarkdown(store, anchor, depth),
    querySymbol: (name: string) => {
      const lower = name.toLowerCase();
      return store
        .nodesByType("Function")
        .concat(store.nodesByType("Class"))
        .filter((n) => n.label.toLowerCase().includes(lower))
        .slice(0, 50);
    },
    getContextMap: (anchor: string, depth?: number) => buildContextMarkdown(store, anchor, depth),
    buildContext: (operation: Operation, params: ContextParams) => buildOperationContext(store, llm, operation, params),
    stats: () => store.stats(),
  };
  return api;
}

export function deactivate(): void {
  // disposables handled by context.subscriptions
}

async function runConfluenceSync(
  context: vscode.ExtensionContext,
  config: KgConfig,
  store: GraphStore,
  documentIngester: DocumentIngester,
  workspaceRoot: string
): Promise<void> {
  if (!config.confluence) {
    vscode.window.showErrorMessage("Knowledge Graph: Confluence not configured. Add `confluence` to .vscode/kg.config.json.");
    return;
  }
  let token = await context.secrets.get(SECRET_CONFLUENCE);
  if (!token) {
    token = await vscode.window.showInputBox({
      prompt: "Confluence API token",
      password: true,
      ignoreFocusOut: true,
      placeHolder: "Atlassian API token",
    });
    if (token) {
      await context.secrets.store(SECRET_CONFLUENCE, token);
    }
  }
  if (!token) return;
  const sync = new ConfluenceSync(store, documentIngester, config.confluence, workspaceRoot);
  sync.sync(token).then(
    (r) => vscode.window.showInformationMessage(`Knowledge Graph: Confluence synced ${r.pages} pages.`),
    (err) => vscode.window.showErrorMessage(`KG Confluence sync failed: ${err}`)
  );
}

async function runAdoSync(
  context: vscode.ExtensionContext,
  config: KgConfig,
  store: GraphStore
): Promise<void> {
  if (!config.azureDevOps) {
    vscode.window.showErrorMessage("Knowledge Graph: Azure DevOps not configured. Add `azureDevOps` to .vscode/kg.config.json.");
    return;
  }
  let pat = await context.secrets.get(SECRET_ADO);
  if (!pat) {
    pat = await vscode.window.showInputBox({
      prompt: "Azure DevOps Personal Access Token",
      password: true,
      ignoreFocusOut: true,
      placeHolder: "PAT (work-item:read)",
    });
    if (pat) {
      await context.secrets.store(SECRET_ADO, pat);
    }
  }
  if (!pat) return;
  const sync = new AzureDevOpsSync(store, config.azureDevOps);
  sync.sync(pat).then(
    (r) => vscode.window.showInformationMessage(`Knowledge Graph: Azure DevOps enriched ${r.enriched} + created ${r.created} work items.`),
    (err) => vscode.window.showErrorMessage(`KG Azure DevOps sync failed: ${err}`)
  );
}

function isCode(doc: vscode.TextDocument): boolean {
  return (
    doc.languageId === "typescript" ||
    doc.languageId === "javascript" ||
    doc.languageId === "typescriptreact" ||
    doc.languageId === "javascriptreact"
  );
}
