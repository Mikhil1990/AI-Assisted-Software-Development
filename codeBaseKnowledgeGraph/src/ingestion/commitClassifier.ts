import { GraphStore } from "../graph/store";
import { Edge } from "../graph/types";
import { LLMClient } from "../bridge/llmClient";

/**
 * Classifies Commit nodes that still carry `classification: "unknown"` using
 * the configured LLM bridge. Commits are batched (≤25 messages per call) to
 * bound token cost. The LLM returns one label per commit:
 * `bug-fix | feature | refactor | chore | hotfix`.
 *
 * Bug-fix commits additionally get `FIXED_IN` edges to the files they modified
 * (files already linked via MODIFIED_BY). If the LLM is unavailable (`none`
 * provider) or returns nothing, classification stays `unknown` and no FIXED_IN
 * edges are created — the graph remains functional.
 */
export class CommitClassifier {
  constructor(private store: GraphStore, private llm: LLMClient) {}

  async classify(batchSize = 25): Promise<{ classified: number; bugFixes: number }> {
    const unclassified = this.store
      .nodesByType("Commit")
      .filter((n) => (n.properties.classification as string) === "unknown");

    let classified = 0;
    let bugFixes = 0;

    for (let i = 0; i < unclassified.length; i += batchSize) {
      const batch = unclassified.slice(i, i + batchSize);
      const labels = await this.classifyBatch(batch.map((n) => ({
        id: n.id,
        message: (n.properties.message as string) || n.label,
      })));

      for (const item of batch) {
        const label = labels.get(item.id);
        if (!label) {
          continue;
        }
        const commit = this.store.getNode(item.id);
        if (!commit) {
          continue;
        }
        commit.properties.classification = label;
        this.store.upsertNode(commit);
        classified++;

        if (label === "bug-fix") {
          bugFixes++;
          this.addFixedInEdges(item.id);
        }
      }
    }

    if (classified) {
      this.store.save();
    }
    return { classified, bugFixes };
  }

  private async classifyBatch(items: { id: string; message: string }[]): Promise<Map<string, string>> {
    const out = new Map<string, string>();
    if (!items.length || this.llm.provider === "none") {
      return out;
    }

    const payload = items.map((x, i) => ({ idx: i, message: x.message.slice(0, 500) }));
    const prompt = `You classify git commits. For each commit below, return ONLY a JSON array of objects with "idx" and "label". label must be one of: bug-fix, feature, refactor, chore, hotfix. Base the label on the commit message only.\n\nCommits:\n${JSON.stringify(payload)}\n\nReturn only the JSON array.`;

    const raw = await this.llm.complete(prompt);
    if (!raw) {
      return out;
    }

    try {
      const start = raw.indexOf("[");
      const end = raw.lastIndexOf("]");
      if (start < 0 || end < 0) {
        return out;
      }
      const arr = JSON.parse(raw.slice(start, end + 1)) as { idx?: number; label?: string }[];
      for (const r of arr) {
        if (typeof r.idx !== "number" || typeof r.label !== "string") {
          continue;
        }
        const item = items[r.idx];
        if (item && VALID_LABELS.has(r.label)) {
          out.set(item.id, r.label);
        }
      }
    } catch {
      // malformed response → leave unclassified
    }
    return out;
  }

  private addFixedInEdges(commitId: string): void {
    // files modified by this commit are inbound MODIFIED_BY edges on the commit
    const modified = this.store.inEdges(commitId, "MODIFIED_BY");
    for (const e of modified) {
      const fileId = e.source;
      const fixedEdge: Edge = {
        id: `FIXED_IN:${commitId}->${fileId}`,
        type: "FIXED_IN",
        source: commitId,
        target: fileId,
      };
      this.store.upsertEdge(fixedEdge);
    }
  }
}

const VALID_LABELS = new Set(["bug-fix", "feature", "refactor", "chore", "hotfix"]);
