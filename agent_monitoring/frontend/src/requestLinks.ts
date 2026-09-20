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
