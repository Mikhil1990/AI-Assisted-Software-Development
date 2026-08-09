import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { GraphStore } from "../graph/store";
import { DocumentIngester } from "./documentIngester";
import { ConfluenceConfig } from "../config";

/**
 * Confluence Cloud sync connector. Pulls pages from configured spaces, converts
 * the storage-format (XHTML) body to a focused Markdown approximation, caches
 * the markdown under `.vscode/kg/cache/confluence/<pageId>.md`, and feeds each
 * cached file into the existing Document ingester so cloud docs get
 * `DOCUMENTS` / `REFERENCES` edges to code automatically.
 *
 * Auth: Atlassian account email + API token via HTTP Basic. The token is read
 * from the VS Code `secrets` vault at call time — never stored in config.
 *
 * No new deps: uses Node 18 global `fetch` and a hand-written HTML→MD
 * converter (headings, lists, code blocks, links, tables, paragraphs).
 */
export class ConfluenceSync {
  constructor(
    private store: GraphStore,
    private documentIngester: DocumentIngester,
    private config: ConfluenceConfig,
    private workspaceRoot: string
  ) {}

  /**
   * @param apiToken Confluence API token (read from VS Code secrets by the caller)
   */
  async sync(apiToken: string): Promise<{ pages: number }> {
    if (!apiToken || !this.config.email) {
      return { pages: 0 };
    }
    const auth = "Basic " + btoa(`${this.config.email}:${apiToken}`);
    const cacheDir = this.cacheDir();
    fs.mkdirSync(cacheDir, { recursive: true });

    const pageIds = new Set<string>();
    if (this.config.pageIds) {
      for (const id of this.config.pageIds) pageIds.add(id);
    }
    if (this.config.spaceIds) {
      for (const spaceId of this.config.spaceIds) {
        const ids = await this.listPagesInSpace(spaceId, auth);
        for (const id of ids) pageIds.add(id);
      }
    }

    let pages = 0;
    for (const id of pageIds) {
      const page = await this.fetchPage(id, auth);
      if (!page) continue;
      const md = this.toMarkdown(page);
      const file = path.join(cacheDir, `${page.id}.md`);
      fs.writeFileSync(file, md, "utf8");
      await this.documentIngester.ingestFile(vscode.Uri.file(file));
      pages++;
    }
    return { pages };
  }

  private cacheDir(): string {
    return path.join(this.workspaceRoot, ".vscode", "kg", "cache", "confluence");
  }

  private async listPagesInSpace(spaceId: string, auth: string): Promise<string[]> {
    const ids: string[] = [];
    let url: string | undefined =
      `https://${this.config.host}/wiki/api/v2/pages?spaceId=${spaceId}&limit=250`;
    while (url) {
      try {
        const res = await fetch(url, {
          headers: { Authorization: auth, Accept: "application/json" },
        });
        if (!res.ok) break;
        const data = (await res.json()) as {
          results?: { id: string }[];
          _links?: { next?: string };
        };
        for (const r of data.results || []) ids.push(r.id);
        url = data._links?.next
          ? `https://${this.config.host}${data._links.next}`
          : undefined;
      } catch {
        break;
      }
    }
    return ids;
  }

  private async fetchPage(pageId: string, auth: string): Promise<ConfluencePage | undefined> {
    const url = `https://${this.config.host}/wiki/api/v2/pages/${pageId}?body-format=storage`;
    try {
      const res = await fetch(url, {
        headers: { Authorization: auth, Accept: "application/json" },
      });
      if (!res.ok) return undefined;
      const data = (await res.json()) as ConfluencePage;
      return data;
    } catch {
      return undefined;
    }
  }

  /** Focused storage-format (XHTML) → Markdown converter. */
  private toMarkdown(page: ConfluencePage): string {
    const title = page.title || `Confluence ${page.id}`;
    const body = page.body?.storage?.value || "";
    let md = `# ${title}\n\n`;
    md += `_Source: [Confluence ${page.id}](https://${this.config.host}/wiki/spaces/.../pages/${page.id})_\n\n`;

    // extract code blocks first and replace with placeholders to protect them
    const codeBlocks: string[] = [];
    let html = body.replace(/<ac:structured-macro[^>]*ac:name="code"[^>]*>([\s\S]*?)<\/ac:structured-macro>/g, (_m, inner) => {
      const langMatch = inner.match(/<ac:parameter[^>]*ac:name="language"[^>]*>([^<]*)<\/ac:parameter>/);
      const lang = langMatch ? langMatch[1].trim() : "";
      const bodyMatch = inner.match(/<ac:plain-text-body>\s*<!\[CDATA\[([\s\S]*?)\]\]>\s*<\/ac:plain-text-body>/);
      const code = bodyMatch ? bodyMatch[1] : "";
      const idx = codeBlocks.length;
      codeBlocks.push("```" + lang + "\n" + code + "\n```");
      return `\x00CODE${idx}\x00`;
    });
    // also handle plain <pre><code>...</code></pre>
    html = html.replace(/<pre[^>]*><code[^>]*>([\s\S]*?)<\/code><\/pre>/g, (_m, code) => {
      const idx = codeBlocks.length;
      codeBlocks.push("```\n" + this.decodeEntities(code) + "\n```");
      return `\x00CODE${idx}\x00`;
    });

    // headings
    html = html.replace(/<h([1-6])[^>]*>([\s\S]*?)<\/h\1>/g, (_m, lvl, inner) => {
      return "\n" + "#".repeat(parseInt(lvl, 10)) + " " + this.textOnly(inner).trim() + "\n";
    });

    // links: <a href="x">text</a>
    html = html.replace(/<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g, (_m, href, inner) => {
      const text = this.textOnly(inner).trim() || href;
      return `[${text}](${href})`;
    });

    // list items
    html = html.replace(/<li[^>]*>([\s\S]*?)<\/li>/g, (_m, inner) => `- ${this.textOnly(inner).trim()}\n`);
    html = html.replace(/<\/?(ul|ol)[^>]*>/g, "\n");

    // table rows / cells (very rough — one line per row)
    html = html.replace(/<tr[^>]*>([\s\S]*?)<\/tr>/g, (_m, row) => {
      const cells = [...row.matchAll(/<t[dh][^>]*>([\s\S]*?)<\/t[dh]>/g)].map((c) =>
        this.textOnly(c[1]).trim()
      );
      return cells.join(" | ") + "\n";
    });
    html = html.replace(/<\/?table[^>]*>/g, "\n");

    // paragraphs / breaks
    html = html.replace(/<p[^>]*>/g, "\n");
    html = html.replace(/<\/p>/g, "\n");
    html = html.replace(/<br\s*\/?>/g, "\n");

    // strip remaining tags
    html = html.replace(/<[^>]+>/g, "");

    // decode entities
    html = this.decodeEntities(html);

    // restore code blocks
    html = html.replace(/\x00CODE(\d+)\x00/g, (_m, idx) => "\n" + codeBlocks[parseInt(idx, 10)] + "\n");

    // tidy whitespace
    html = html.replace(/\n{3,}/g, "\n\n");
    md += html.trim() + "\n";
    return md;
  }

  private textOnly(html: string): string {
    return this.decodeEntities(html.replace(/<[^>]+>/g, "")).replace(/\s+/g, " ");
  }

  private decodeEntities(html: string): string {
    return html
      .replace(/&amp;/g, "&")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'")
      .replace(/&nbsp;/g, " ");
  }
}

interface ConfluencePage {
  id: string;
  title: string;
  body?: {
    storage?: { value: string };
  };
}
