import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { GraphStore } from "../graph/store";
import { Edge, Node, nodeId } from "../graph/types";

/**
 * Document ingester for local markdown files. Regex-based (no markdown lib).
 * Extracts:
 *   - headings -> Document node label/section
 *   - [text](rel-path) links -> DOCUMENTS edge if target is a code file, REFERENCES if target is another .md
 *   - fenced code blocks referencing file paths -> DOCUMENTS edge
 *
 * LLM-inferred doc-code alignment is deferred to Phase 3.
 */
export class DocumentIngester {
  constructor(private store: GraphStore, private workspaceRoot: string) {}

  async ingestFile(uri: vscode.Uri): Promise<void> {
    const absPath = uri.fsPath;
    if (!absPath.endsWith(".md") && !absPath.endsWith(".markdown")) {
      return;
    }
    let text: string;
    try {
      text = fs.readFileSync(absPath, "utf8");
    } catch {
      return;
    }

    // remove previous Document node for this file
    const docId = nodeId("Document", absPath);
    this.store.removeNode(docId);

    const title = this.extractTitle(text) || path.basename(absPath);
    const docNode: Node = {
      id: docId,
      type: "Document",
      label: title,
      properties: {
        path: absPath,
        relPath: path.relative(this.workspaceRoot, absPath) || absPath,
        headings: this.extractHeadings(text),
      },
    };
    this.store.upsertNode(docNode);

    for (const target of this.extractLinkTargets(text, absPath)) {
      if (target.resolved) {
        const isMarkdown = target.resolved.endsWith(".md") || target.resolved.endsWith(".markdown");
        const targetId = nodeId(isMarkdown ? "Document" : "File", target.resolved);
        if (!this.store.getNode(targetId)) {
          this.store.upsertNode({
            id: targetId,
            type: isMarkdown ? "Document" : "File",
            label: path.basename(target.resolved),
            properties: { path: target.resolved },
          });
        }
        const edgeType = isMarkdown ? "REFERENCES" : "DOCUMENTS";
        const edge: Edge = {
          id: `${edgeType}:${docId}->${targetId}`,
          type: edgeType,
          source: docId,
          target: targetId,
        };
        this.store.upsertEdge(edge);
      }
    }

    this.store.save();
  }

  async ingestAll(): Promise<number> {
    const mdFiles = await this.findMarkdownFiles();
    for (const file of mdFiles) {
      await this.ingestFile(vscode.Uri.file(file));
    }
    return mdFiles.length;
  }

  private async findMarkdownFiles(): Promise<string[]> {
    return new Promise((resolve) => {
      const results: string[] = [];
      const skip = new Set(["node_modules", ".vscode", "out", ".git"]);
      const walk = (dir: string) => {
        let entries: fs.Dirent[];
        try {
          entries = fs.readdirSync(dir, { withFileTypes: true });
        } catch {
          return;
        }
        for (const ent of entries) {
          if (skip.has(ent.name)) {
            continue;
          }
          const full = path.join(dir, ent.name);
          if (ent.isDirectory()) {
            walk(full);
          } else if (ent.isFile() && (full.endsWith(".md") || full.endsWith(".markdown"))) {
            results.push(full);
          }
        }
      };
      walk(this.workspaceRoot);
      resolve(results);
    });
  }

  private extractTitle(text: string): string | undefined {
    const match = text.match(/^#\s+(.+)$/m);
    return match?.[1].trim();
  }

  private extractHeadings(text: string): string[] {
    const headings: string[] = [];
    const re = /^(#{1,6})\s+(.+)$/gm;
    let m: RegExpExecArray | null;
    while ((m = re.exec(text)) !== null) {
      headings.push(m[2].trim());
    }
    return headings;
  }

  private extractLinkTargets(text: string, docPath: string): { specifier: string; resolved?: string }[] {
    const out: { specifier: string; resolved?: string }[] = [];
    // [text](target)  — ignore http/https and anchors
    const linkRe = /\[([^\]]*)\]\(([^)]+)\)/g;
    let m: RegExpExecArray | null;
    const seen = new Set<string>();
    while ((m = linkRe.exec(text)) !== null) {
      const target = m[2].trim();
      if (target.startsWith("http") || target.startsWith("#") || target.startsWith("mailto:")) {
        continue;
      }
      const clean = target.split("#")[0].split(" ")[0];
      if (!clean || seen.has(clean)) {
        continue;
      }
      seen.add(clean);
      const resolved = this.resolveLink(clean, docPath);
      out.push({ specifier: clean, resolved });
    }
    // fenced code blocks that mention a file path like "./src/foo.ts"
    const fenceRe = /```[^\n]*\n([\s\S]*?)```/g;
    while ((m = fenceRe.exec(text)) !== null) {
      const body = m[1];
      const pathRe = /(?:^|\s)(\.{1,2}\/[^\s)]+\.(?:ts|tsx|js|jsx|py|go|java|cs|rs))/gm;
      let pm: RegExpExecArray | null;
      while ((pm = pathRe.exec(body)) !== null) {
        const spec = pm[1];
        if (seen.has(spec)) {
          continue;
        }
        seen.add(spec);
        const resolved = this.resolveLink(spec, docPath);
        out.push({ specifier: spec, resolved });
      }
    }
    return out;
  }

  private resolveLink(specifier: string, docPath: string): string | undefined {
    if (specifier.startsWith(".")) {
      const base = path.resolve(path.dirname(docPath), specifier);
      if (fs.existsSync(base)) {
        return base;
      }
      const withExt = [base + ".md", base + ".markdown"];
      for (const cand of withExt) {
        if (fs.existsSync(cand)) {
          return cand;
        }
      }
      return undefined;
    }
    // absolute-ish workspace path
    const asAbs = path.resolve(this.workspaceRoot, specifier);
    if (fs.existsSync(asAbs)) {
      return asAbs;
    }
    return undefined;
  }
}
