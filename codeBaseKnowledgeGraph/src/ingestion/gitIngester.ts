import * as cp from "child_process";
import * as path from "path";
import { GraphStore } from "../graph/store";
import { Edge, Node, nodeId } from "../graph/types";

/**
 * Git ingester. Uses raw child_process git calls (no simple-git dependency).
 * Pulls last 500 commits with file lists per repository in a multi-root
 * workspace. Creates Commit, Author nodes and MODIFIED_BY, AUTHORED_BY,
 * INTRODUCED edges.
 *
 * Commit classification (FIXED_IN edges) is deferred to Phase 3 when the LLM
 * bridge exists. Commits are stored with label "unknown" until then.
 */
export class GitIngester {
  constructor(private store: GraphStore, private workspaceRoot: string, private folders?: string[]) {}

  async ingest(): Promise<{ commits: number; files: number }> {
    const folders = this.folders ?? this.store.folders;
    let commits = 0;
    const fileSet = new Set<string>();
    for (const folder of folders) {
      const r = await this.ingestFolder(folder);
      commits += r.commits;
      for (const f of r.files) {
        fileSet.add(f);
      }
    }
    return { commits, files: fileSet.size };
  }

  private async ingestFolder(folder: string): Promise<{ commits: number; files: Set<string> }> {
    const log = await this.runGitLog(folder);
    if (!log) {
      return { commits: 0, files: new Set() };
    }

    // track first (earliest) appearance of each file for INTRODUCED
    // log is newest-first; earliest = last occurrence in the list
    const introducedByFile = new Map<string, string>(); // file path -> commit hash (earliest)

    let commits = 0;
    const fileSet = new Set<string>();

    for (const entry of log) {
      commits++;
      const authorId = nodeId("Author", entry.authorEmail);
      if (!this.store.getNode(authorId)) {
        this.store.upsertNode({
          id: authorId,
          type: "Author",
          label: entry.authorName,
          properties: { name: entry.authorName, email: entry.authorEmail },
        });
      }

      const commitId = nodeId("Commit", entry.hash);
      this.store.upsertNode({
        id: commitId,
        type: "Commit",
        label: entry.hash.slice(0, 7),
        properties: {
          hash: entry.hash,
          message: entry.subject,
          author: entry.authorName,
          date: entry.date,
          // classification deferred to Phase 3 LLM bridge
          classification: "unknown",
        },
      });

      const authoredEdge: Edge = {
        id: `AUTHORED_BY:${commitId}->${authorId}`,
        type: "AUTHORED_BY",
        source: commitId,
        target: authorId,
      };
      this.store.upsertEdge(authoredEdge);

      // Feature alignment: parse work-item refs from the commit message and
      // link the commit to Feature placeholder nodes (enriched by the ADO
      // connector in Phase 4).
      for (const ref of this.extractTicketRefs(entry.subject)) {
        const featureId = nodeId("Feature", ref.key);
        if (!this.store.getNode(featureId)) {
          this.store.upsertNode({
            id: featureId,
            type: "Feature",
            label: ref.key,
            properties: {
              ref: ref.key,
              source: ref.source,
              workItemId: ref.id,
              enriched: false,
            },
          });
        }
        const implEdge: Edge = {
          id: `IMPLEMENTED_BY:${featureId}->${commitId}`,
          type: "IMPLEMENTED_BY",
          source: featureId,
          target: commitId,
        };
        this.store.upsertEdge(implEdge);
      }

      for (const file of entry.files) {
        const absPath = path.resolve(folder, file);
        fileSet.add(absPath);
        const fileId = nodeId("File", absPath);
        // create a stub File node if not already ingested by symbol ingester
        if (!this.store.getNode(fileId)) {
          this.store.upsertNode({
            id: fileId,
            type: "File",
            label: path.basename(absPath),
            properties: {
              path: absPath,
              relPath: path.relative(this.workspaceRoot, absPath) || absPath,
            },
          });
          this.store.linkFileToRepository(fileId);
        }
        const modifiedEdge: Edge = {
          id: `MODIFIED_BY:${fileId}->${commitId}`,
          type: "MODIFIED_BY",
          source: fileId,
          target: commitId,
        };
        this.store.upsertEdge(modifiedEdge);

        // INTRODUCED: earliest commit for this file (last in newest-first list)
        if (!introducedByFile.has(absPath)) {
          introducedByFile.set(absPath, entry.hash);
        }
      }
    }

    // write INTRODUCED edges (earliest commit -> file)
    for (const [absPath, hash] of introducedByFile) {
      const fileId = nodeId("File", absPath);
      const commitId = nodeId("Commit", hash);
      const edge: Edge = {
        id: `INTRODUCED:${commitId}->${fileId}`,
        type: "INTRODUCED",
        source: commitId,
        target: fileId,
      };
      this.store.upsertEdge(edge);
    }

    this.store.save();
    return { commits, files: fileSet };
  }

  private async runGitLog(folder: string): Promise<GitLogEntry[] | undefined> {
    const format = "%x1f%H%x1f%an%x1f%ae%x1f%aI%x1f%s%x1e";
    const args = [
      "log",
      `--max-count=500`,
      `--format=${format}`,
      "--name-only",
      "--no-merges",
    ];
    const raw = await this.git(args, folder);
    if (!raw) {
      return undefined;
    }
    return this.parseLog(raw);
  }

  private parseLog(raw: string): GitLogEntry[] {
    const entries: GitLogEntry[] = [];
    const blocks = raw.split("\x1e");
    for (const block of blocks) {
      const trimmed = block.trim();
      if (!trimmed) {
        continue;
      }
      // first line: metadata delimited by \x1f; remaining lines: file paths
      const lines = trimmed.split("\n");
      const meta = lines[0].split("\x1f");
      if (meta.length < 5) {
        continue;
      }
      const [hash, authorName, authorEmail, date, subject] = meta;
      const files = lines.slice(1).map((l) => l.trim()).filter(Boolean);
      entries.push({ hash, authorName, authorEmail, date, subject, files });
    }
    return entries;
  }

  private git(args: string[], cwd: string): Promise<string | undefined> {
    return new Promise((resolve) => {
      cp.execFile(
        "git",
        args,
        { cwd, maxBuffer: 50 * 1024 * 1024 },
        (err, stdout) => {
          if (err) {
            resolve(undefined);
            return;
          }
          resolve(stdout);
        }
      );
    });
  }

  /**
   * Extract work-item references from a commit subject.
   * Recognized formats:
   *   AB#123          → Azure DevOps work item 123        (key: ADO-123)
   *   #123            → generic numeric ref                (key: #123)
   *   [US-456]        → Jira/ADO-style project key         (key: US-456)
   */
  private extractTicketRefs(subject: string): { key: string; source: string; id: string }[] {
    const out: { key: string; source: string; id: string }[] = [];
    const seen = new Set<string>();

    const add = (key: string, source: string, id: string) => {
      if (seen.has(key)) return;
      seen.add(key);
      out.push({ key, source, id });
    };

    let m: RegExpExecArray | null;
    const adoRe = /AB#(\d+)/g;
    while ((m = adoRe.exec(subject)) !== null) {
      add(`ADO-${m[1]}`, "azure-devops", m[1]);
    }
    const bracketRe = /\[([A-Z][A-Z0-9_]+)-(\d+)\]/g;
    while ((m = bracketRe.exec(subject)) !== null) {
      add(`${m[1]}-${m[2]}`, "project-key", m[2]);
    }
    const hashRe = /(^|\s)#(\d+)\b/g;
    while ((m = hashRe.exec(subject)) !== null) {
      add(`#${m[2]}`, "generic", m[2]);
    }
    return out;
  }
}

interface GitLogEntry {
  hash: string;
  authorName: string;
  authorEmail: string;
  date: string;
  subject: string;
  files: string[];
}
