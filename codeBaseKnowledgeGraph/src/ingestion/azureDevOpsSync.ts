import { GraphStore } from "../graph/store";
import { Node, nodeId } from "../graph/types";
import { AzureDevOpsConfig } from "../config";

/**
 * Azure DevOps work-item sync. Enriches `Feature` placeholder nodes created by
 * the Git Ingester's ticket-ref parsing (`AB#<id>`) with real work-item data
 * from the Azure DevOps REST API, and (optionally) runs a WIQL query to pull
 * additional work items.
 *
 * Auth: Personal Access Token via HTTP Basic (`:PAT`). The PAT is passed in at
 * call time from the VS Code `secrets` vault — never stored in config.
 *
 * No new deps: uses Node 18 global `fetch`.
 */
export class AzureDevOpsSync {
  constructor(
    private store: GraphStore,
    private config: AzureDevOpsConfig
  ) {}

  /**
   * @param pat Personal Access Token (read from VS Code secrets by the caller)
   * @returns number of Feature nodes enriched/created
   */
  async sync(pat: string): Promise<{ enriched: number; created: number }> {
    if (!pat) {
      return { enriched: 0, created: 0 };
    }

    // gather work-item IDs to fetch: from existing Feature placeholders + WIQL
    const ids = await this.collectWorkItemIds(pat);
    if (!ids.length) {
      return { enriched: 0, created: 0 };
    }

    const items = await this.fetchWorkItems(ids, pat);
    let enriched = 0;
    let created = 0;
    for (const item of items) {
      const featureId = nodeId("Feature", `ADO-${item.id}`);
      const existing = this.store.getNode(featureId);
      const node: Node = {
        id: featureId,
        type: "Feature",
        label: item.fields["System.Title"] || `ADO-${item.id}`,
        properties: {
          ref: `ADO-${item.id}`,
          source: "azure-devops",
          workItemId: String(item.id),
          title: item.fields["System.Title"],
          state: item.fields["System.State"],
          workItemType: item.fields["System.WorkItemType"],
          areaPath: item.fields["System.AreaPath"],
          assignedTo: item.fields["System.AssignedTo"]?.displayName,
          url: item.url,
          enriched: true,
        },
      };
      this.store.upsertNode(node);
      if (existing) {
        enriched++;
      } else {
        created++;
      }
    }
    this.store.save();
    return { enriched, created };
  }

  /** Collect work-item IDs from Feature placeholders plus an optional WIQL query. */
  private async collectWorkItemIds(pat: string): Promise<number[]> {
    const ids = new Set<number>();
    for (const f of this.store.nodesByType("Feature")) {
      if (f.properties.source === "azure-devops" && f.properties.workItemId) {
        ids.add(parseInt(String(f.properties.workItemId), 10));
      }
    }

    if (this.config.wiql) {
      const wiqlIds = await this.runWiql(this.config.wiql, pat);
      for (const id of wiqlIds) {
        ids.add(id);
      }
    }
    return Array.from(ids).filter((n) => !isNaN(n));
  }

  private async runWiql(query: string, pat: string): Promise<number[]> {
    const url = `https://dev.azure.com/${this.config.org}/${this.config.project}/_apis/wit/wiql?api-version=6.0`;
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Basic ${btoa(":" + pat)}`,
        },
        body: JSON.stringify({ query }),
      });
      if (!res.ok) return [];
      const data = (await res.json()) as { workItems?: { id: number }[] };
      return (data.workItems || []).map((w) => w.id);
    } catch {
      return [];
    }
  }

  private async fetchWorkItems(ids: number[], pat: string): Promise<AdoWorkItem[]> {
    // ADO caps work-items batch at 200; chunk to be safe
    const out: AdoWorkItem[] = [];
    for (let i = 0; i < ids.length; i += 200) {
      const chunk = ids.slice(i, i + 200);
      const idList = chunk.join(",");
      const url = `https://dev.azure.com/${this.config.org}/${this.config.project}/_apis/wit/workitems?ids=${idList}&api-version=6.0`;
      try {
        const res = await fetch(url, {
          headers: { Authorization: `Basic ${btoa(":" + pat)}` },
        });
        if (!res.ok) continue;
        const data = (await res.json()) as { value?: AdoWorkItem[] };
        out.push(...(data.value || []));
      } catch {
        // skip failed chunk
      }
    }
    return out;
  }
}

interface AdoWorkItem {
  id: number;
  url: string;
  fields: {
    "System.Title": string;
    "System.State": string;
    "System.WorkItemType": string;
    "System.AreaPath": string;
    "System.AssignedTo"?: { displayName: string };
  };
}
