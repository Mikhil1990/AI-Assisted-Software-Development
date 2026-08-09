import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { GraphStore } from "../graph/store";
import { Edge, Node, nodeId } from "../graph/types";
import { QueryService } from "../bridge/queryService";

/**
 * Integration contract ingester.
 *
 * Two responsibilities:
 *  1. Parse contract spec files (OpenAPI/Swagger JSON + minimal YAML,
 *     AsyncAPI JSON + minimal YAML, Protobuf/gRPC `.proto`) → `APIInterface`
 *     nodes. AsyncAPI covers pub/sub channels/topics.
 *  2. Scan TS/JS code files for:
 *     - HTTP route declarations (EXPOSES_API) and client calls (CALLS_API)
 *     - Pub/sub SDK calls across common brokers (Azure Service Bus / Event
 *       Grid, kafkajs, amqplib/RabbitMQ, NATS, AWS SNS/SQS) plus a conservative
 *       `topic:`/`queue:` literal catch-all → publish = CALLS_API,
 *       subscribe = EXPOSES_API.
 *     Inferred interfaces are marked `inferred: true` so a human can confirm
 *     them per repo.
 *
 * No external YAML/protobuf/HTML deps: JSON parsed natively, everything else
 * extracted with focused regexes. This is the minimum that works.
 */
export class ContractIngester {
  constructor(
    private store: GraphStore,
    private workspaceRoot: string,
    private query: QueryService
  ) {}

  /** Re-ingest everything contract-related across all workspace folders. */
  async ingestAll(): Promise<{ specs: number; apiNodes: number }> {
    let specs = 0;
    const specFiles: string[] = [];
    const codeFiles: string[] = [];
    for (const folder of this.store.folders) {
      this.walk(folder, specFiles, codeFiles);
    }
    for (const f of specFiles) {
      this.ingestSpecFile(f);
      specs++;
    }
    for (const f of codeFiles) {
      await this.scanCodeFile(f);
    }
    this.store.save();
    return { specs, apiNodes: this.store.nodesByType("APIInterface").length };
  }

  /** Parse a single contract spec file into APIInterface nodes. */
  ingestSpecFile(absPath: string): void {
    let text: string;
    try {
      text = fs.readFileSync(absPath, "utf8");
    } catch {
      return;
    }

    const isProto = absPath.endsWith(".proto");
    const interfaces = isProto
      ? this.extractProto(text)
      : this.extractSpec(text, absPath);

    if (!interfaces.length) {
      return;
    }

    // remove prior APIInterface nodes whose source spec was this file
    for (const n of this.store.nodesByType("APIInterface")) {
      if (n.properties.specPath === absPath) {
        this.store.removeNode(n.id);
      }
    }

    for (const iface of interfaces) {
      const id = nodeId("APIInterface", iface.key);
      const node: Node = {
        id,
        type: "APIInterface",
        label: iface.label,
        properties: {
          kind: iface.kind,
          method: iface.method,
          path: iface.path,
          service: iface.service,
          operation: iface.operation,
          broker: iface.broker,
          specPath: absPath,
        },
      };
      this.store.upsertNode(node);
    }
    this.store.save();
  }

  /**
   * Scan a TS/JS file for route declarations and HTTP client calls, linking
   * the containing Function node to APIInterface nodes. Removes prior
   * CALLS_API / EXPOSES_API edges sourced from functions DEFINED by this file.
   */
  async scanCodeFile(absPathOrUri: string | vscode.Uri): Promise<void> {
    const absPath = typeof absPathOrUri === "string" ? absPathOrUri : absPathOrUri.fsPath;
    let text: string;
    try {
      text = fs.readFileSync(absPath, "utf8");
    } catch {
      return;
    }

    const fileNode = this.store.fileNodeForPath(absPath);
    if (!fileNode) {
      return;
    }

    // clear previous API edges from this file's functions
    const defines = this.store.outEdges(fileNode.id, "DEFINES");
    for (const e of defines) {
      if (this.store.getNode(e.target)?.type === "Function") {
        this.store.removeEdgesBySource(e.target, "CALLS_API");
        this.store.removeEdgesBySource(e.target, "EXPOSES_API");
      }
    }

    const lines = text.split(/\r?\n/);
    const routeRe = /\b(?:app|router|server|express\(\))\.(get|post|put|delete|patch)\s*\(\s*['"`]([^'"`]+)['"`]/g;
    const clientRe = /\b(?:fetch|axios|axios\.(get|post|put|delete|patch|request)|request)\s*\(\s*['"`]([^'"`]+)['"`]/g;

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];

      // inbound: route handlers
      let m: RegExpExecArray | null;
      routeRe.lastIndex = 0;
      while ((m = routeRe.exec(line)) !== null) {
        const method = m[1].toUpperCase();
        const routePath = this.normalizePath(m[2]);
        const key = `openapi:${method} ${routePath}`;
        this.linkApi(absPath, i, key, `${method} ${routePath}`, "openapi", method, routePath, "EXPOSES_API");
      }

      // outbound: client calls
      clientRe.lastIndex = 0;
      while ((m = clientRe.exec(line)) !== null) {
        const method = (m[1] || "GET").toUpperCase();
        const rawUrl = m[2];
        const routePath = this.normalizePath(this.stripOrigin(rawUrl));
        if (!routePath) {
          continue;
        }
        const key = `openapi:${method} ${routePath}`;
        this.linkApi(absPath, i, key, `${method} ${routePath}`, "openapi", method, routePath, "CALLS_API");
      }
    }

    // pub/sub: broker SDK calls (multiline-safe over full text)
    this.scanAsyncCode(text, absPath);

    this.store.save();
  }

  private linkApi(
    absPath: string,
    line: number,
    key: string,
    label: string,
    kind: string,
    method: string,
    apiPath: string,
    edgeType: "CALLS_API" | "EXPOSES_API",
    operation?: string,
    broker?: string
  ): void {
    const func = this.query.symbolAt(absPath, line);
    const apiId = nodeId("APIInterface", key);
    if (!this.store.getNode(apiId)) {
      this.store.upsertNode({
        id: apiId,
        type: "APIInterface",
        label,
        properties: { kind, method, path: apiPath, operation, broker, inferred: true },
      });
    }
    if (!func || func.type !== "Function") {
      return;
    }
    const edge: Edge = {
      id: `${edgeType}:${func.id}->${apiId}`,
      type: edgeType,
      source: func.id,
      target: apiId,
    };
    this.store.upsertEdge(edge);
  }

  private normalizePath(p: string): string {
    if (!p) {
      return "";
    }
    // strip query/fragment, collapse trailing slashes, ensure leading /
    let s = p.split("?")[0].split("#")[0];
    if (!s.startsWith("/")) {
      s = "/" + s;
    }
    // drop {param} braces for stable keys? keep — useful for matching. just trim trailing /
    if (s.length > 1 && s.endsWith("/")) {
      s = s.slice(0, -1);
    }
    return s;
  }

  private stripOrigin(url: string): string {
    try {
      const u = new URL(url, "http://_local_");
      return u.pathname;
    } catch {
      return url;
    }
  }

  // --- Pub/sub code scan --------------------------------------------------

  /**
   * Detect broker SDK calls and link the containing Function to an async
   * APIInterface (publish = CALLS_API, subscribe = EXPOSES_API). Multiline-safe
   * regexes over the full file; the line number is derived from the match index
   * so the surrounding function resolves correctly. Covers Azure Service Bus /
   * Event Grid, kafkajs, amqplib/RabbitMQ, NATS, AWS SNS/SQS, plus a
   * conservative `topic:`/`queue:` literal catch-all.
   */
  private scanAsyncCode(text: string, absPath: string): void {
    const patterns: AsyncPattern[] = [
      // Azure Service Bus
      { re: /createSender\s*\(\s*['"`]([^'"`]+)['"`]\)/g, edge: "CALLS_API", op: "publish", broker: "azure-service-bus", label: "azservicebus publish" },
      { re: /createReceiver\s*\(\s*['"`]([^'"`]+)['"`]\)/g, edge: "EXPOSES_API", op: "subscribe", broker: "azure-service-bus", label: "azservicebus subscribe" },
      // Azure Event Grid — first string arg is the endpoint URL; topic = first hostname label
      { re: /EventGridPublisherClient\s*\(\s*['"`](https?:\/\/([^'"`]+))['"`]/g, edge: "CALLS_API", op: "publish", broker: "azure-event-grid", label: "eventgrid publish", transform: (m) => this.topicFromUrl(m[2]) },
      // kafkajs
      { re: /producer\.send\s*\([\s\S]{0,300}?topic\s*:\s*['"`]([^'"`]+)['"`]/g, edge: "CALLS_API", op: "publish", broker: "kafka", label: "kafka publish" },
      { re: /consumer\.subscribe\s*\([\s\S]{0,300}?topic\s*:\s*['"`]([^'"`]+)['"`]/g, edge: "EXPOSES_API", op: "subscribe", broker: "kafka", label: "kafka subscribe" },
      // RabbitMQ (amqplib)
      { re: /sendToQueue\s*\(\s*['"`]([^'"`]+)['"`]/g, edge: "CALLS_API", op: "publish", broker: "rabbitmq", label: "rabbitmq sendToQueue" },
      { re: /publish\s*\(\s*['"`]([^'"`]+)['"`]/g, edge: "CALLS_API", op: "publish", broker: "rabbitmq", label: "rabbitmq publish" },
      { re: /consume\s*\(\s*['"`]([^'"`]+)['"`]/g, edge: "EXPOSES_API", op: "subscribe", broker: "rabbitmq", label: "rabbitmq consume" },
      // NATS
      { re: /\bnc\.publish\s*\(\s*['"`]([^'"`]+)['"`]/g, edge: "CALLS_API", op: "publish", broker: "nats", label: "nats publish" },
      { re: /\bnc\.subscribe\s*\(\s*['"`]([^'"`]+)['"`]/g, edge: "EXPOSES_API", op: "subscribe", broker: "nats", label: "nats subscribe" },
      // AWS SNS — topic name is the last segment of the ARN
      { re: /sns\.publish\s*\([\s\S]{0,300}?TopicArn\s*:\s*['"`]([^'"`]+)['"`]/g, edge: "CALLS_API", op: "publish", broker: "sns", label: "sns publish", transform: (m) => this.lastColonSegment(m[1]) },
      // AWS SQS — queue name is the last path segment of the URL
      { re: /sqs\.sendMessage\s*\([\s\S]{0,300}?QueueUrl\s*:\s*['"`]([^'"`]+)['"`]/g, edge: "CALLS_API", op: "publish", broker: "sqs", label: "sqs sendMessage", transform: (m) => this.lastPathSegment(m[1]) },
      // Conservative catch-all: a `topic:` or `queue:` property/variable assigned a string literal
      { re: /\b(?:topic|queueName|queue|subject|channel)\s*[:=]\s*['"`]([A-Za-z0-9_][\w.\-\/]+)['"`]/g, edge: "CALLS_API", op: "publish", broker: "generic", label: "topic/queue" },
    ];

    const seen = new Set<string>(); // dedupe (func,api,edge) within a file
    for (const p of patterns) {
      let m: RegExpExecArray | null;
      p.re.lastIndex = 0;
      while ((m = p.re.exec(text)) !== null) {
        const rawName = (p.transform ? p.transform(m) : m[1]) || "";
        const name = rawName.trim();
        if (!name) continue;
        const line = this.lineOfIndex(text, m.index);
        const key = `async:${name}`;
        const dedupeKey = `${line}:${key}:${p.edge}`;
        if (seen.has(dedupeKey)) continue;
        seen.add(dedupeKey);
        this.linkApi(absPath, line, key, `${p.label} ${name}`, "async", p.op, name, p.edge, p.op, p.broker);
      }
    }
  }

  private topicFromUrl(host: string): string {
    // e.g. mytopic.eastus-1.eventgrid.azure.net → mytopic
    const label = host.split(".")[0];
    return label || host;
  }

  private lastColonSegment(arn: string): string {
    const parts = arn.split(":");
    return parts[parts.length - 1] || arn;
  }

  private lastPathSegment(url: string): string {
    const parts = url.replace(/\/$/, "").split("/");
    return parts[parts.length - 1] || url;
  }

  private lineOfIndex(text: string, index: number): number {
    let line = 0;
    for (let i = 0; i < index; i++) {
      if (text.charCodeAt(i) === 10) line++;
    }
    return line;
  }

  // --- Spec dispatch (OpenAPI / AsyncAPI) --------------------------------

  private extractSpec(text: string, specPath: string): ApiIface[] {
    if (specPath.endsWith(".json")) {
      try {
        const doc = JSON.parse(text) as SpecDoc;
        if (doc.asyncapi) {
          return this.fromAsyncApiDoc(doc as AsyncApiDoc);
        }
        return this.fromOpenApiDoc(doc as OpenApiDoc);
      } catch {
        return [];
      }
    }
    // YAML: detect by top-level `asyncapi:` vs `openapi:`/`swagger:`
    if (/^asyncapi\s*:/m.test(text)) {
      return this.fromAsyncApiYaml(text);
    }
    return this.fromOpenApiYaml(text);
  }

  private fromOpenApiDoc(doc: OpenApiDoc): ApiIface[] {
    const out: ApiIface[] = [];
    const paths = doc.paths;
    if (!paths || typeof paths !== "object") {
      return out;
    }
    for (const [p, ops] of Object.entries(paths)) {
      if (!ops || typeof ops !== "object") {
        continue;
      }
      for (const method of Object.keys(ops)) {
        const m = method.toUpperCase();
        if (!HTTP_METHODS.has(m)) {
          continue;
        }
        const norm = this.normalizePath(p);
        out.push({
          key: `openapi:${m} ${norm}`,
          label: `${m} ${norm}`,
          kind: "openapi",
          method: m,
          path: norm,
        });
      }
    }
    return out;
  }

  /** Minimal YAML extraction: find `paths:` block and collect path/method pairs. */
  private fromOpenApiYaml(text: string): ApiIface[] {
    const out: ApiIface[] = [];
    const lines = text.split(/\r?\n/);
    let inPaths = false;
    let pathIndent = -1;
    for (let i = 0; i < lines.length; i++) {
      const raw = lines[i];
      const indent = raw.search(/\S/);
      if (indent < 0) {
        continue;
      }
      const trimmed = raw.trim();
      if (!inPaths) {
        if (/^paths\s*:/.test(trimmed)) {
          inPaths = true;
          pathIndent = indent;
        }
        continue;
      }
      // leaving paths block when indentation returns to <= paths indent and non-empty
      if (indent <= pathIndent && /^[^\s#]/.test(trimmed)) {
        inPaths = false;
        continue;
      }
      const pathMatch = trimmed.match(/^\/\S*\s*:$/);
      if (pathMatch) {
        continue;
      }
      const methodMatch = trimmed.match(/^(get|post|put|delete|patch|head|options)\s*:/);
      if (methodMatch) {
        // walk up to find the parent path line (closest preceding /...: at deeper indent)
        for (let j = i - 1; j >= 0; j--) {
          const prev = lines[j].trim();
          if (prev.match(/^\/\S*\s*:/)) {
            const p = prev.replace(/\s*:$/, "");
            const m = methodMatch[1].toUpperCase();
            const norm = this.normalizePath(p);
            out.push({
              key: `openapi:${m} ${norm}`,
              label: `${m} ${norm}`,
              kind: "openapi",
              method: m,
              path: norm,
            });
            break;
          }
        }
      }
    }
    return out;
  }

  // --- AsyncAPI (pub/sub channels) ---------------------------------------

  private fromAsyncApiDoc(doc: AsyncApiDoc): ApiIface[] {
    const out: ApiIface[] = [];
    const channels = doc.channels;
    if (!channels || typeof channels !== "object") {
      return out;
    }
    for (const [channel, body] of Object.entries(channels)) {
      if (!body || typeof body !== "object") {
        continue;
      }
      const ops: string[] = [];
      if (body.publish) ops.push("publish");
      if (body.subscribe) ops.push("subscribe");
      const operation = ops.join("/") || "channel";
      out.push({
        key: `async:${channel}`,
        label: `async ${channel}`,
        kind: "async",
        path: channel,
        operation,
        broker: doc.defaultContentType?.includes("kafka") ? "kafka" : undefined,
      });
    }
    return out;
  }

  /** Minimal AsyncAPI YAML extraction: collect `channels:` keys + publish/subscribe. */
  private fromAsyncApiYaml(text: string): ApiIface[] {
    const out: ApiIface[] = [];
    const lines = text.split(/\r?\n/);
    let inChannels = false;
    let chanIndent = -1;
    let currentChannel = "";
    let currentOps: string[] = [];
    const flush = () => {
      if (currentChannel) {
        out.push({
          key: `async:${currentChannel}`,
          label: `async ${currentChannel}`,
          kind: "async",
          path: currentChannel,
          operation: currentOps.join("/") || "channel",
        });
      }
      currentChannel = "";
      currentOps = [];
    };
    for (const raw of lines) {
      const indent = raw.search(/\S/);
      if (indent < 0) continue;
      const trimmed = raw.trim();
      if (!inChannels) {
        if (/^channels\s*:/.test(trimmed)) {
          inChannels = true;
          chanIndent = indent;
        }
        continue;
      }
      if (indent <= chanIndent && /^[^\s#]/.test(trimmed)) {
        flush();
        inChannels = false;
        continue;
      }
      // a channel key (one level deeper than `channels:`)
      if (indent === chanIndent + 2 && /^[^\s#].*:\s*$/.test(trimmed)) {
        flush();
        currentChannel = trimmed.replace(/\s*:.*$/, "");
        continue;
      }
      if (/^publish\s*:/.test(trimmed)) currentOps.push("publish");
      else if (/^subscribe\s*:/.test(trimmed)) currentOps.push("subscribe");
    }
    flush();
    return out;
  }

  // --- Protobuf / gRPC ---------------------------------------------------

  private extractProto(text: string): ApiIface[] {
    const out: ApiIface[] = [];
    // match `service Name {` ... `}` blocks
    const serviceRe = /service\s+(\w+)\s*\{([\s\S]*?)\}/g;
    let sm: RegExpExecArray | null;
    while ((sm = serviceRe.exec(text)) !== null) {
      const service = sm[1];
      const body = sm[2];
      const rpcRe = /rpc\s+(\w+)\s*\(/g;
      let rm: RegExpExecArray | null;
      while ((rm = rpcRe.exec(body)) !== null) {
        const method = rm[1];
        const key = `grpc:${service}.${method}`;
        out.push({
          key,
          label: `${service}.${method}`,
          kind: "grpc",
          service,
          method,
        });
      }
    }
    return out;
  }

  // --- filesystem walk ---------------------------------------------------

  private walk(dir: string, specs: string[], code: string[]): void {
    let entries: fs.Dirent[];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    const skip = new Set(["node_modules", ".vscode", "out", ".git", "dist", "build"]);
    for (const ent of entries) {
      if (skip.has(ent.name)) {
        continue;
      }
      const full = path.join(dir, ent.name);
      if (ent.isDirectory()) {
        this.walk(full, specs, code);
      } else if (ent.isFile()) {
        if (this.isSpecFile(full)) {
          specs.push(full);
        } else if (this.isCodeFile(full)) {
          code.push(full);
        }
      }
    }
  }

  private isSpecFile(p: string): boolean {
    const lower = p.toLowerCase();
    return (
      lower.endsWith(".openapi.json") ||
      lower.endsWith(".swagger.json") ||
      lower.endsWith(".openapi.yaml") ||
      lower.endsWith(".openapi.yml") ||
      lower.endsWith(".swagger.yaml") ||
      lower.endsWith(".swagger.yml") ||
      lower.endsWith(".asyncapi.json") ||
      lower.endsWith(".asyncapi.yaml") ||
      lower.endsWith(".asyncapi.yml") ||
      /openapi.*\.(json|ya?ml)$/.test(lower) ||
      /swagger.*\.(json|ya?ml)$/.test(lower) ||
      /asyncapi.*\.(json|ya?ml)$/.test(lower) ||
      lower.endsWith(".proto")
    );
  }

  private isCodeFile(p: string): boolean {
    return /\.(ts|tsx|js|jsx)$/.test(p);
  }
}

const HTTP_METHODS = new Set(["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"]);

interface ApiIface {
  key: string;
  label: string;
  kind: string;
  method?: string;
  path?: string;
  service?: string;
  operation?: string;
  broker?: string;
}

interface SpecDoc {
  openapi?: string;
  swagger?: string;
  asyncapi?: string;
  paths?: Record<string, Record<string, unknown>>;
  channels?: Record<string, unknown>;
}

interface OpenApiDoc {
  openapi?: string;
  swagger?: string;
  paths?: Record<string, Record<string, unknown>>;
}

interface AsyncApiDoc {
  asyncapi?: string;
  defaultContentType?: string;
  channels?: Record<string, { publish?: unknown; subscribe?: unknown }>;
}

interface AsyncPattern {
  re: RegExp;
  edge: "CALLS_API" | "EXPOSES_API";
  op: string;
  broker: string;
  label: string;
  transform?: (m: RegExpExecArray) => string;
}
