import type { Approval, ApprovalRequest } from "./types";

// Where a gate is decided (spec phase-b/56, ADR 0184 §2): on the request's page. One map, used
// by the Inbox card, Activity's waiting rows and Home, so a gate never links two places.
const GATE_ANCHOR: Record<string, string> = {
  level_1_decision: "scope",
  feature_scope: "section-01",
  feature_spec: "section-03",
  test_coverage: "section-10",
};

export function requestPath(orgId: string | undefined, dossierId: string, gateType?: string): string {
  const anchor = gateType ? (GATE_ANCHOR[gateType] ?? "decisions") : "";
  return `/orgs/${orgId}/dossiers/${dossierId}${anchor ? `#${anchor}` : ""}`;
}

// Gate types the request page decides in their own section card; every other request-bound
// gate is decided in the page's "Decisions" list.
export const SECTION_GATE_TYPES = new Set(Object.keys(GATE_ANCHOR));

// ADR 0211 §1/§6: the top level shows one item per request, never one per gate, section,
// persona or question. A gate tied to no request is an item of its own. Order is the list's
// own (a request sits where its first gate did). Shared by the Inbox and Home's "Needs you".
export type InboxItem = { key: string; request: ApprovalRequest | null; approvals: Approval[] };

export function groupByRequest(list: Approval[]): InboxItem[] {
  const items: InboxItem[] = [];
  const byRequest = new Map<string, InboxItem>();
  for (const a of list) {
    if (!a.request) {
      items.push({ key: a.id, request: null, approvals: [a] });
      continue;
    }
    let item = byRequest.get(a.request.dossier_id);
    if (!item) {
      item = { key: a.request.dossier_id, request: a.request, approvals: [] };
      byRequest.set(a.request.dossier_id, item);
      items.push(item);
    }
    item.approvals.push(a);
  }
  return items;
}

// Whether a gate is waiting on the viewer (2026-09-28): the server's `your_turn` — for a
// request's ordered gates, "it is the request's clickable item and the viewer may act" (the
// request page's own "Waiting on you" rule); for every other gate, direct assignment. A row
// without the field (an older payload) keeps direct assignment. Shared by the Inbox and Home.
export function isWaitingOnViewer(a: Approval, userId: string | null | undefined): boolean {
  return a.your_turn ?? (!!userId && a.assigned_to === userId);
}

// What one item says about itself at the top level: what is still open, whether any of it is
// the viewer's, how long the oldest has waited, whether anyone raised it as urgent.
export function itemState(item: InboxItem, userId: string | null | undefined) {
  const open = item.approvals.filter((a) => !a.resolved_at);
  return {
    open,
    mine: open.filter((a) => isWaitingOnViewer(a, userId)),
    oldest: Math.max(0, ...open.map((a) => a.age_days ?? 0)),
    urgent: open.some((a) => a.urgency_raised_by),
  };
}
