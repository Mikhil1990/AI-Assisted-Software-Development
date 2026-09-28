import { DOSSIER_SECTION_LABEL, personaLabel, WAITING_REASON } from "../copy";
import { SECTION_GATE_TYPES } from "../requestLinks";
import type { Approval, Dossier, OrgMember } from "../types";
import { approvalTitle } from "./Approvals";

// Request 04 / unit U40 (ADR 0221 §1, spec phase-b/83 VD1-VD4): the one owner of "what can
// this viewer act on, and where" on a request page. Pure — no hooks, no fetches — and it reads
// only fields already on the `Dossier` payload. The corner pop-up, the page's read-only
// Decisions rows and the "Waiting on you" links all render from its `items`; nothing on the
// page keeps a private "is this mine" filter of its own.

// The dossier's ratifiable arc42 sections (01/03/12/11/10, D5) — never a generic Section
// graph. spec phase-b/74 (ADR 0216 §1-§2 VD3): who signs each section, and whether it
// ratifies by a plain status flip (`direct_ratify`, no approvals row, D5) or by resolving an
// `approvals`-backed gate, now comes from the server's `section_signers` — the one owner of
// that mapping, replacing this file's own hardcoded copy (the R19-orphan failure mode).
export type DossierSection = { key: string; label: string; ref: string; persona: string; personaLabel: string; stage: string };
export function dossierSections(dossier: Dossier): DossierSection[] {
  return (dossier.section_signers ?? []).map((s) => ({
    key: s.key,
    ...DOSSIER_SECTION_LABEL[s.key],
    persona: s.persona,
    personaLabel: personaLabel(s.persona),
    stage: s.stage,
  }));
}
export function directRatifySections(dossier: Dossier): Set<string> {
  return new Set((dossier.section_signers ?? []).filter((s) => s.direct_ratify).map((s) => s.key));
}

export function findGateApproval(approvals: Approval[], sectionKey: string): Approval | undefined {
  const typeForSection: Record<string, string> = { "01": "feature_scope", "03": "feature_spec", "10": "test_coverage" };
  const type = typeForSection[sectionKey];
  if (!type) return undefined;
  // The closing feature_scope gate (section 01's second approval) is matched by picking
  // the most recent pending one, then falling back to the most recent overall.
  const candidates = approvals.filter((a) => a.type === type);
  if (candidates.length === 0) return undefined;
  const pending = candidates.filter((a) => a.status === "pending");
  return (pending[pending.length - 1] ?? candidates[candidates.length - 1]);
}

// spec phase-b/57 (ADR 0185): the sequence payload is the one source. A grandfathered request
// (`sequenced: false`) has no order, so nothing is "not yet live" — it renders exactly as before.
export function sequenceStep(dossier: Dossier, persona: string) {
  const seq = dossier.request_sequence;
  return seq?.sequenced ? seq.steps.find((s) => s.persona === persona) : undefined;
}

export function isNotYetLive(dossier: Dossier, persona: string): boolean {
  // Mirrors the server's ratify guard: on a sequenced request only the live step decides.
  return !!dossier.request_sequence?.sequenced && sequenceStep(dossier, persona)?.state !== "live";
}

// The pending gates that are neither a section's own gate nor the scope decision.
export function pageDecisionGates(dossier: Dossier): Approval[] {
  return dossier.approvals.filter(
    (a) => a.status === "pending" && a.type !== "level_1_decision" && !SECTION_GATE_TYPES.has(a.type),
  );
}

// Request 04 (ADR 0216 §1-§2, ADR 0219 §1, S7 VD dated 2026-09-27): the page is keyed on the
// server's seven stages. The live stage is the first one the server says has not passed —
// read from the served `passed` flag, never a client-side stage list.
export function liveStageKey(dossier: Dossier): string | undefined {
  return dossier.stages?.find((s) => !s.passed)?.key;
}

export type RequestFlowViewer = { userId: string | null | undefined; assignedToMe: Set<string>; isAdmin: boolean };

type ItemBase = {
  // Stable across a poll (phase-b/81 VD2): `approval.id` for a question, `"section-" + key`
  // for a sign-off — the section anchor the page already carries.
  id: string;
  // The served stage this item holds up, or undefined when the payload does not say (VD4 —
  // never guessed).
  stageKey: string | undefined;
  persona: string;
  assignedTo: string | null;
  mine: boolean;
  canAct: boolean;
  // ADR 0222: plain words for why this item isn't clickable, when it isn't — undefined only
  // when `canAct` is true. Every request has at most one item without this set.
  waitingReason: string | undefined;
  label: string;
};
export type RequestFlowItem =
  | (ItemBase & { kind: "question"; approval: Approval })
  | (ItemBase & { kind: "signoff"; section: DossierSection });

// VD4: a planning question names its own stage (`patch_data.questions[].target_stage`, ADR
// 0218 VD2); any other gate belongs to the stage whose served `gate_types` lists its type.
function questionStageKey(dossier: Dossier, a: Approval): string | undefined {
  if (a.patch_data) {
    try {
      const target = JSON.parse(a.patch_data)?.questions?.[0]?.target_stage;
      if (typeof target === "string" && target) return target;
    } catch {
      // not JSON — fall through to the gate-type lookup
    }
  }
  return dossier.stages?.find((s) => (s.gate_types ?? []).includes(a.type))?.key;
}

export function requestFlowController(
  dossier: Dossier,
  viewer: RequestFlowViewer,
): { liveStageKey: string | undefined; items: RequestFlowItem[] } {
  const { userId, assignedToMe, isAdmin } = viewer;
  // VD2: the one rule for "may this viewer act" — the item is assigned to them, or they hold
  // its persona; an admin may act on anything. The server's ADR 0151 checks stay the authority.
  const isMine = (assignedTo: string | null, persona: string) =>
    (!!userId && assignedTo === userId) || (!!persona && assignedToMe.has(persona));

  const items: RequestFlowItem[] = [];
  const directRatify = directRatifySections(dossier);
  for (const s of dossierSections(dossier)) {
    const gate = findGateApproval(dossier.approvals, s.key);
    // unit U14 (ADR 0192 §4, VD4b): §11 alone also counts as open from `waiting_for_pr`
    // (an in-flight no-PR dossier's leftover status).
    const sectionLive =
      dossier.sections[s.key] === "pending_review" || (s.key === "11" && dossier.sections[s.key] === "waiting_for_pr");
    const open = directRatify.has(s.key) ? sectionLive && !isNotYetLive(dossier, s.persona) : gate?.status === "pending";
    if (!open) continue;
    const assignedTo = gate?.assigned_to ?? dossier.claims[s.persona] ?? null;
    const mine = isMine(assignedTo, s.persona);
    items.push({
      id: `section-${s.key}`,
      kind: "signoff",
      stageKey: s.stage || undefined,
      persona: s.persona,
      assignedTo,
      mine,
      canAct: isAdmin || mine, // narrowed below once next_action is known
      waitingReason: undefined,
      label: `${s.label} sign-off`,
      section: s,
    });
  }
  for (const a of pageDecisionGates(dossier)) {
    const persona = a.persona ?? "";
    const assignedTo = a.assigned_to ?? null;
    const mine = isMine(assignedTo, persona);
    items.push({
      id: a.id,
      kind: "question",
      stageKey: questionStageKey(dossier, a),
      persona,
      assignedTo,
      mine,
      canAct: isAdmin || mine, // narrowed below once next_action is known
      waitingReason: undefined,
      // request 04 (owner report 2026-09-28): several questions in the same stage share
      // `approvalTitle`'s generic per-stage text ("There's a question before planning can
      // finish") — the persona prefix is what tells otherwise-identical "Waiting on you"
      // links apart before a viewer opens one.
      label: persona ? `${personaLabel(persona)} — ${approvalTitle(a)}` : approvalTitle(a),
      approval: a,
    });
  }

  // ADR 0222: server-computed — at most one item is ever the request's live action, and
  // every other one says why in plain words. `next_action`/`waiting` absent entirely (not
  // just null — an older cached payload from before this shipped) keeps the old per-item
  // rule rather than hiding every button.
  if (dossier.next_action !== undefined || dossier.waiting !== undefined) {
    const nextId = dossier.next_action?.item_id;
    const waiting = dossier.waiting;
    const liveIndex = (dossier.stages ?? []).findIndex((s) => s.key === liveStageKey(dossier));
    for (const item of items) {
      if (item.id === nextId) {
        item.canAct = isAdmin || item.mine;
        item.waitingReason = undefined;
      } else if (waiting && waiting.item_id === item.id) {
        item.canAct = false;
        item.waitingReason = waitingReasonText(waiting);
      } else {
        item.canAct = false;
        // `waiting` only ever names the one candidate, so an item in a stage the request hasn't
        // reached yet says which stage it waits for rather than the generic line.
        const stageIndex = item.stageKey ? (dossier.stages ?? []).findIndex((s) => s.key === item.stageKey) : -1;
        const label = stageLabel(dossier, item.stageKey);
        item.waitingReason =
          liveIndex !== -1 && stageIndex > liveIndex && label ? WAITING_REASON.notLiveYet(label) : WAITING_REASON.notYourTurn;
      }
    }
  }

  const stageOrder = (key: string | undefined) => {
    const i = key ? (dossier.stages ?? []).findIndex((s) => s.key === key) : -1;
    return i === -1 ? Number.MAX_SAFE_INTEGER : i;
  };
  items.sort((x, y) => Number(y.mine) - Number(x.mine) || stageOrder(x.stageKey) - stageOrder(y.stageKey));
  return { liveStageKey: liveStageKey(dossier), items };
}

function waitingReasonText(waiting: NonNullable<Dossier["waiting"]>): string {
  if (waiting.reason_code === "job_running") {
    return WAITING_REASON.jobRunning[waiting.job_kind ?? ""] ?? WAITING_REASON.jobRunningDefault;
  }
  return WAITING_REASON.artifactMissing[waiting.section ?? ""] ?? WAITING_REASON.artifactMissingDefault;
}

// VD4: the served stage label for an item, or undefined — the caller omits the line then.
export function stageLabel(dossier: Dossier, stageKey: string | undefined): string | undefined {
  return stageKey ? dossier.stages?.find((s) => s.key === stageKey)?.label : undefined;
}

// ADR 0223 (request 04 statement #71): the org's earliest admin — the default assignee shown
// on a question card whose persona nobody has claimed. Display + default-assignment only; the
// server's own admin checks (ADR 0045) are the permission authority, unchanged by this.
export function orgAdminId(members: OrgMember[]): string | null {
  const admins = members.filter((m) => m.role === "admin").sort((a, b) => a.joined_at.localeCompare(b.joined_at));
  return admins[0]?.user_id ?? null;
}
