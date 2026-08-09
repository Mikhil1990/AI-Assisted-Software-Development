import * as http from "http";
import { GraphStore } from "../graph/store";
import { QueryService } from "./queryService";
import { buildContextMarkdown, bugHotspots } from "./contextBuilder";
import { buildOperationContext, Operation, ContextParams } from "./operationContext";
import type { LLMClient } from "./llmClient";

function isOperation(s: string): s is Operation {
  return s === "feature-doc" || s === "pbi" || s === "tech-spec" || s === "plan-task" || s === "update-docs";
}

/**
 * Local, loopback-only REST server that exposes graph queries to external AI
 * assistants (Claude Code, terminal agents, etc.). Listens on port 9998 and
 * binds strictly to 127.0.0.1; any non-loopback connection is dropped.
 *
 * Routes:
 *   GET /query?anchor=<absPath>&depth=<n>   → markdown context block
 *   GET /query/bug-hotspots?days=<n>        → files touched by bug-fix commits
 *   GET /symbol?name=<name>                 → nodes whose label matches the symbol
 *   GET /stats                              → node/edge counts
 *   GET /context/<op>?anchor=...&query=...  → SDLC operation context block
 */
export class RestServer {
  private server: http.Server | undefined;

  constructor(
    private store: GraphStore,
    private query: QueryService,
    private llm: LLMClient,
    private port = 9998
  ) {}

  start(): Promise<void> {
    return new Promise((resolve, reject) => {
      this.server = http.createServer((req, res) => this.handle(req, res));
      this.server.on("connection", (socket) => {
        // reject any non-loopback client
        if (socket.remoteAddress && socket.remoteAddress !== "127.0.0.1" && socket.remoteAddress !== "::1") {
          socket.destroy();
        }
      });
      this.server.listen(this.port, "127.0.0.1", () => resolve());
      this.server.on("error", reject);
    });
  }

  async stop(): Promise<void> {
    if (!this.server) return;
    await new Promise<void>((resolve) => this.server!.close(() => resolve()));
    this.server = undefined;
  }

  private async handle(req: http.IncomingMessage, res: http.ServerResponse): Promise<void> {
    if (!req.url) {
      this.text(res, 400, "bad request");
      return;
    }
    const u = new URL(req.url, "http://127.0.0.1");
    const p = u.pathname;
    try {
      if (p === "/query") {
        const anchor = u.searchParams.get("anchor") || "";
        const depth = parseInt(u.searchParams.get("depth") || "2", 10);
        this.text(res, 200, buildContextMarkdown(this.store, anchor, depth));
      } else if (p === "/query/bug-hotspots") {
        const days = parseInt(u.searchParams.get("days") || "14", 10);
        this.text(res, 200, bugHotspots(this.store, days));
      } else if (p === "/symbol") {
        const name = (u.searchParams.get("name") || "").toLowerCase();
        if (!name) {
          this.json(res, 400, { error: "name required" });
          return;
        }
        const matches = this.store
          .nodesByType("Function")
          .concat(this.store.nodesByType("Class"))
          .filter((n) => n.label.toLowerCase().includes(name))
          .slice(0, 50)
          .map((n) => ({ id: n.id, type: n.type, label: n.label, path: n.properties.path }));
        this.json(res, 200, { matches });
      } else if (p === "/stats") {
        const s = this.store.stats();
        this.json(res, 200, { ...s, repos: this.store.nodesByType("Repository").length, apis: this.store.nodesByType("APIInterface").length });
      } else if (p.startsWith("/context/")) {
        const op = p.slice("/context/".length) as Operation;
        if (!isOperation(op)) {
          this.text(res, 404, `unknown operation: ${op}`);
          return;
        }
        const params: ContextParams = {
          anchor: u.searchParams.get("anchor") || undefined,
          line: u.searchParams.get("line") ? parseInt(u.searchParams.get("line")!, 10) : undefined,
          files: u.searchParams.get("files") || undefined,
          api: u.searchParams.get("api") || undefined,
          query: u.searchParams.get("query") || undefined,
        };
        this.text(res, 200, await buildOperationContext(this.store, this.llm, op, params));
      } else {
        this.text(res, 404, "not found");
      }
    } catch (err) {
      this.text(res, 500, String(err));
    }
  }

  private text(res: http.ServerResponse, status: number, body: string): void {
    res.writeHead(status, { "Content-Type": "text/plain; charset=utf-8" });
    res.end(body);
  }

  private json(res: http.ServerResponse, status: number, body: unknown): void {
    res.writeHead(status, { "Content-Type": "application/json" });
    res.end(JSON.stringify(body));
  }
}
