// User-facing vocabulary, in one place.
//
// Two reasons this file exists rather than string literals at the call sites:
//
// 1. Everything here is read by someone who did not build this system. Five of the nine
//    personas in docs/product/personas.md are explicitly non-technical, and they are the
//    ones these strings are for. Wire values (`business_stakeholder`, `approve_with_
//    conditions`, arc42 section keys) are sent to the API and never change; only the
//    labels below do.
// 2. Tests assert on rendered copy. Asserting the constant instead of the literal is what
//    lets the copy move without a test edit — the pattern `ConnectCloud/copy.ts` already
//    proves (CloudGrantCard.test.tsx imports CLOUD_REVOCATION_STEP and asserts against it).
//
// House rule for anything added here: no ADR numbers, no unit IDs, no `§NN`, no
// snake_case, no "ratify"/"seam"/"packet"/"tier-1b". Those belong in code comments.

/** Persona keys → display names. Source of truth: docs/product/personas.md § roster. */
export const PERSONA_LABEL: Record<string, string> = {
  business_stakeholder: "Business stakeholder",
  product_manager: "Product manager",
  domain_expert: "Domain expert",
  tech_lead: "Tech lead",
  qa_test_owner: "QA / test owner",
  architect: "Architect",
  ux_designer: "UX designer",
  sre_ops: "SRE / ops",
  security_compliance: "Security / compliance",
};

/**
 * A persona key as a person should read it. Falls back to a humanised form for a key the
 * map has not caught up with — never the raw key, and never a bare `_`→space replace,
 * which renders "ux designer" and "security compliance".
 */
export function personaLabel(key: string | null | undefined, fallback = "Unassigned"): string {
  if (!key) return fallback;
  return PERSONA_LABEL[key] ?? humaniseKey(key);
}

/**
 * What each persona is being asked for when a feature names them as required.
 * Replaces the wire-shaped `feature_scope (ratifies §01)` form: a question the signer can
 * answer, not the name of the row it writes.
 */
export const REQUIRED_PERSONA_GATE: Record<string, string> = {
  business_stakeholder: "Is this worth building? — sign off on what the product does",
  product_manager: "Does the plan match the intent? — sign off on the change",
  qa_test_owner: "Are the tests good enough? — sign off on the evidence",
  ux_designer: "Sign off on the intended look and behaviour",
  security_compliance: "Sign off on the security and compliance rules",
  tech_lead: "Sign off on the risks",
  domain_expert: "Sign off on the business terms",
  architect: "Sign off on the building blocks",
};

/**
 * The five sections a Feature Dossier amends. `key` is sent to the API unchanged; `name`
 * leads and `ref` is demoted to a chip, so the arc42 numbering stays available to the
 * people who use it without being the first thing everyone else reads.
 */
export const DOSSIER_SECTION_LABEL: Record<string, { label: string; ref: string }> = {
  "01": { label: "What this product does", ref: "arc42 §01" },
  "03": { label: "What this change affects", ref: "arc42 §03" },
  "10": { label: "Test results", ref: "arc42 §10" },
  "11": { label: "Risks", ref: "arc42 §11" },
  "12": { label: "Business terms", ref: "arc42 §12" },
};

/**
 * The twelve arc42 sections on the product baseline. Distinct from DOSSIER_SECTION_LABEL:
 * a dossier's §01 is the feature's own scope, the baseline's §01 is the product's
 * introduction. Same keys, different documents — do not merge these two maps.
 */
export const ARC42_SECTION_LABEL: Record<string, string> = {
  "01": "Introduction & goals",
  "02": "Constraints",
  "03": "Context & scope",
  "04": "Solution strategy",
  "05": "Building blocks",
  "06": "How it runs",
  "07": "How it is deployed",
  "08": "Cross-cutting concepts",
  "09": "Decisions on record",
  "10": "Quality requirements",
  "11": "Risks & technical debt",
  "12": "Glossary",
};

/** The Tech Lead's "ready to build" click on a plan. Nothing is built here: marking it
 * ready lets the developer's own coding tool pick it up. */
export const PLAN_READY = {
  approveLabel: "Mark ready to build",
  explainer:
    "Nothing builds here: the developer's own coding tool picks up plans marked ready.",
};

/** Inbox card titles, by approval type. Each states the ask, not the mechanism. */
export const APPROVAL_TITLE: Record<string, string> = {
  code_correction_patch: "A code fix is waiting for your OK",
  feature_spec_build: "A plan is waiting — is it ready to build?",
  seam_change: "This change affects a shared interface",
  drift_check: "Did the code do what we predicted?",
  planning_question: "There's a question before planning can finish",
  security_review: "Security sign-off — the rules this feature must not break",
  ui_review: "Does the change look and behave as intended?",
  cloud_change: "Is this plan sanctioned to run?",
  pr_review: "Is this change good to go?",
  section_ratification: "Is this part of the write-up accurate?",
  profile_ratification: "Is this a fair description of your product?",
  policy_guardrail: "Should this become a standing rule?",
};

/**
 * Fallback title for an approval type with no entry above. Deliberately says nothing about
 * what kind of gate it is: the previous fallback named one specific gate ("a change is ready
 * to merge"), so four types with no entry announced themselves as a merge gate and the gap
 * was invisible on screen. A vague title is a visible bug; a confident wrong one is not.
 */
export const APPROVAL_TITLE_DEFAULT = "This needs your decision";

/**
 * `planning_question` headline, by the stage that opened it (unit U16, ADR 0197 §6). A
 * stage with no entry here — including a legacy row with no `stage` key at all — falls
 * back to the `plan`-stage copy. The two live stages read identically today: ADR 0197 §2's
 * routing table distinguishes them for persona/kind permissioning, not phrasing.
 */
export const PLANNING_QUESTION_TITLE_BY_STAGE: Record<string, string> = {
  plan: APPROVAL_TITLE.planning_question,
  "level-2": APPROVAL_TITLE.planning_question,
};

/**
 * The six decision verbs. `label` is the button; `consequence` is a visible sentence
 * beside it, in the future tense — these were `title=` tooltips, which are unreachable on
 * touch and unreliable under a screen reader, so the semantics of four of the six verbs
 * were effectively invisible. Keys are the wire values and must not change.
 */
export const DECISION: Record<
  string,
  { label: string; consequence: string; tone: "primary" | "normal" | "destructive" }
> = {
  approve: {
    label: "Approve",
    consequence: "Goes ahead now.",
    tone: "primary",
  },
  approve_with_conditions: {
    label: "Approve with a note",
    consequence:
      "Goes ahead. Your note travels with the work for the next person to read — nothing checks it.",
    tone: "normal",
  },
  reject: {
    label: "Send back",
    consequence: "Stops here. Your reason is recorded and the work is returned.",
    tone: "normal",
  },
  hold: {
    label: "Not right now",
    consequence: "Stays in your inbox and keeps counting days. Nothing is decided.",
    tone: "normal",
  },
  recycle: {
    label: "Ask for another attempt",
    consequence: "Runs the work again using your reason. Uses one more AI run.",
    tone: "normal",
  },
  kill: {
    label: "Close for good",
    consequence: "Not now and not later. Nothing will be regenerated. This cannot be undone.",
    tone: "destructive",
  },
};

/** An open request with no card waiting: it stays in Pending, with nothing to decide. */
export const INBOX_IN_PROGRESS = {
  badge: "In progress",
  note: "In progress — nothing to decide right now",
} as const;

/** A refresh failed but the page still shows what it had (ADR 0264 §1). */
export const RECONNECTING = "Reconnecting… showing what we had a moment ago.";

/** How long an item has waited. Replaces `fresh` / `aging` / `stalled`. */
export const AGE_BAND_LABEL = {
  fresh: "new",
  aging: "waiting a few days",
  stalled: "overdue",
} as const;

/**
 * Shared fallback for every lookup below. A key the maps have not caught up with still
 * has to render as words, and a bare `_`→space replace is not good enough: it produced
 * "ux designer", "security compliance" and "sre" in front of the people least equipped to
 * decode them. Sentence case, with the acronyms this product actually uses preserved.
 */
const ACRONYMS = new Set([
  "ux", "ui", "qa", "sre", "pr", "api", "cli", "sdk", "ado", "iam", "aws", "gcp",
  "id", "ci", "cd", "hitl", "url", "sso", "adr",
]);

export function humaniseKey(key: string): string {
  const words = key
    .split(/[_\-\s]+/)
    .filter(Boolean)
    .map((w) => (ACRONYMS.has(w.toLowerCase()) ? w.toUpperCase() : w.toLowerCase()));
  if (words.length === 0) return key;
  const [first, ...rest] = words;
  const lead = ACRONYMS.has(first.toLowerCase()) ? first : first.charAt(0).toUpperCase() + first.slice(1);
  return [lead, ...rest].join(" ");
}

/**
 * Agent / action names as a person should read them. The wire value is whatever `runs`
 * and `jobs` carry in `action` — an open set, in both `snake_case` and `kebab-case` (see
 * db_sqlite.py::list_activity: "agent here just means the same `action` value"), so this
 * normalises before looking up and leans on `humaniseKey` for anything unmapped.
 */
export const AGENT_LABEL: Record<string, string> = {
  product_understanding: "Product understanding",
  change_impact: "Change impact",
  incident_learning: "Incident learning",
  code_correction: "Code correction",
  feature_planning: "Feature planning",
  feature_build: "Feature build",
  infrastructure: "Infrastructure",
  devops: "DevOps",
  sre: "Reliability",
  infra_audit: "Infrastructure audit",
  audit: "Audit",
  onboarding: "Onboarding",
  onboard: "Onboarding",
  product_import: "Product import",
  pr_review: "Pull request review",
  impact_pr: "Pull request impact review",
  session_digest: "Session digest",
  reindex: "Re-index",
  reindex_push: "Re-index after a push",
  // The `agent-cli` command names runs and jobs actually carry in `action`.
  impact: "Change impact",
  correct: "Code correction",
  plan: "Feature planning",
  build: "Feature build",
  understand_product: "Product understanding",
  onboard_repo: "Onboarding",
  infra_audit_live: "Infrastructure audit",
  infra_propose: "Infrastructure proposal",
  pipeline_audit: "Pipeline audit",
  pipeline_author: "Pipeline authoring",
  pipeline_rerun_proposal: "Pipeline re-run proposal",
  sre_digest: "Reliability digest",
  write_session_digest: "Session digest",
  review: "Review",
};

export function agentLabel(key: string | null | undefined, fallback = "Unknown"): string {
  if (!key) return fallback;
  const normalised = key.replace(/-/g, "_").toLowerCase();
  return AGENT_LABEL[normalised] ?? humaniseKey(key);
}

/**
 * Run / job status values as a person should read them. `rejected` deliberately reads as
 * "Sent back" to match the decision verb that produces it (`DECISION.reject.label`) —
 * the same event should not have two names depending on which screen you are on.
 * Keys are wire values (`Activity.tsx` sends them as `?status=`) and must not change.
 */
export const STATUS_LABEL: Record<string, string> = {
  queued: "Queued",
  pending: "Waiting to start",
  running: "Running",
  waiting_on_human: "Waiting for a decision",
  paused: "Paused",
  succeeded: "Done",
  failed: "Failed",
  cancelled: "Cancelled",
  cancel_requested: "Cancelling",
  timed_out: "Timed out",
  rejected: "Sent back",
};

export function statusLabel(key: string | null | undefined, fallback = "Unknown"): string {
  if (!key) return fallback;
  return STATUS_LABEL[key] ?? humaniseKey(key);
}

/**
 * The state word on a piece of work on Home, Activity and a run's page (ADR 0162/0163).
 * Finer than STATUS_LABEL where the reader needs it: a queued job with no run yet is
 * *Queued*, one whose run exists is *Starting*; a run waiting on a person says whether
 * that person is the viewer. A finished run leads with its outcome, and a cancelled one
 * reads *Stopped*. Keys are derived in `WorkRow.tsx::workState`, not wire values.
 */
export const WORK_STATE_LABEL = {
  queued: "Queued",
  starting: "Starting",
  running: "Running",
  paused: "Paused",
  waiting_on_you: "Waiting on you",
  waiting_on_person: "Waiting on a person",
  waiting_on_decision: "Waiting for a decision",
  done: "Done",
  failed: "Failed",
  stopped: "Stopped",
  sent_back: "Sent back",
  unknown: "Unknown",
} as const;

/**
 * The connector failure taxonomy as a badge a customer can read. These are the short
 * forms that sit beside a failed check; the full explanation of what to do about each is
 * `CLOUD_FAILURE_CLASS_COPY` in `components/ConnectCloud/copy.ts` and stays there.
 * Keys are the frozen classes of agent_core/connector_failures.py::FailureClass.
 */
export const FAILURE_CLASS_LABEL: Record<string, string> = {
  not_propagated: "Not ready yet",
  service_disabled: "A service is switched off",
  permission_denied: "Access refused",
  principal_not_found: "Identity not found",
  resource_conflict: "Name already taken",
  scope_mismatch: "Wrong scope",
  over_privileged: "More access than needed",
  input_invalid: "A value is wrong",
  platform_error: "Our problem, not yours",
  unclassified: "Unrecognised failure",
};

export function failureClassLabel(key: string | null | undefined, fallback = ""): string {
  if (!key) return fallback;
  return FAILURE_CLASS_LABEL[key] ?? humaniseKey(key);
}

/**
 * How we know a given part of the product depends on a shared interface. The wire values
 * (`derived` / `declared` / `unknown`, validated by db_sqlite.py's `_SEAM_EVIDENCE_VALUES`)
 * were being rendered straight into the inbox as the word "evidence"; the reader deciding
 * whether a breaking change is acceptable needs to know how much to trust the list.
 */
export const DEPENDENCY_EVIDENCE_LABEL: Record<string, string> = {
  derived: "found in the code",
  declared: "declared by its owner",
  unknown: "not confirmed",
};

/**
 * The `ui_review` card (unit D17 Stage A). This gate asks a non-technical reviewer
 * whether a change looks right and used to answer with a list of repository paths; these
 * are the words that replace them. The paths themselves are still on the card, demoted
 * behind a disclosure — nothing is hidden, only reordered.
 */
/**
 * The `cloud_change` card (unit S7, ADR 0113). The signer is asked to sanction a Track C
 * proposal — the platform never runs a command (ADR 0057) — and these are the words
 * around that story.
 */
export const CLOUD_CHANGE = {
  rationaleHeading: "Why",
  commandsHeading: "Commands to run",
  neverRun: "We never run these. You run them in your own terminal.",
  checksHeading: "What we'll check afterwards (read-only)",
  iacHeading: "Infrastructure change",
  rollbackHeading: "Rollback",
  verificationHeading: "Verification",
  verificationOk: "Passed",
  verificationFailed: "Failed",
  checkPass: "passed",
  checkFail: "failed",
  checkUnverified: "not verified",
  approveLabel: "Approve — sanctioned to run",
  reasonHint: "Required to send back or ask again. Say what's wrong with the plan.",
  rawProposalSummary: "Raw data",
} as const;

/**
 * `PacketContents` (unit S7, ADR 0113 §1/VD7) — the words around a packet's payload,
 * shown before every Sign control.
 */
export const PACKET_CONTENTS = {
  noneGiven: "none given",
  unknownType: "We don't have a reading view for this document yet. Its raw data is below.",
  rawPayloadSummary: "Raw data",
  // unit A7 (ADR 0114 §2/§3, VD7): the summary is optional and its absence is stated
  // plainly, never hidden — the detail below (never collapsed) is the artifact.
  plainSummaryLabel: "Plain-language summary",
  noSummaryProduced: "No summary was written. The detail below is the whole thing.",
  alternativesLabel: "Alternatives considered",
  // unit U13 (ADR 0190 §1/§3): the decision ledger on a `feature_spec` packet.
  decisionsVerifiedLabel: "Verified decisions",
  decisionsRequiredLabel: "Decisions required before build",
  // spec phase-b/92 VD9 (ADR 0252 §1): the Design run's evidence page.
  evidenceLabel: "Evidence page — not checked against code",
  evidenceFailed: "The evidence page could not be written:",
  evidenceEmpty: "No brain or repo-docs statement is touched by this design.",
  // ADR 0259: some batches of sources could not be read; the reader is told which parts
  evidenceNotRead: "Not checked — these parts could not be read:",
  evidencePartialEmpty: "No statement was found in the parts that were read.",
  evidenceSourceBrain: "Product brain §",
  evidenceSourceRepoDocs: "Repo docs: ",
  evidenceAlsoIn: "Also stated in",
} as const;

/**
 * unit U17 (ADR 0200/0201): the QE agent's drafted `test_plan` — or its failure marker —
 * on the `test_coverage` gate's own card and the request page's §10 view.
 */
export const TEST_PLAN = {
  // ADR 0207 2026-10-03 note: approving QA's sign-off also signs the current test plan.
  approveLabel: "Approve and sign test plan",
  panelLabel: "Test plan drafted by the QE agent",
  coverageNotesLabel: "Coverage notes",
  casesLabel: "Cases",
  caseSourceLabel: "Tests",
  errorPrefix: "Test plan NOT drafted:",
  // unit U46 (ADR 0240): the cases grouped under the spec's acceptance criteria.
  criterionLabel: (n: number) => `Criterion ${n}`,
  noCaseYet: "no test case yet",
  otherCases: "Other cases",
  // F7 / ADR 0201: the QE draft needs a signed spec — said in plain words, never as an error code.
  unsignedSpec:
    "No test plan was drafted because this request's spec isn't signed yet. QA can still review the build below and sign off.",
  errorNote:
    "The QE agent could not draft a test plan for this build. Sign this gate from your own read of the diff.",
  noneYet: "No test plan has been drafted yet for this build.",
} as const;

/**
 * unit A7 (ADR 0114 §4, VD9/VD10): the one-click controls both DecisionActions (recycle
 * reason suggestions) and the `planning_question` card (answer-option chips) use —
 * neither ever submits anything, both only fill a text field the reviewer still owns.
 */
export const AGENT_OPTIONS = {
  alternativesHeading: "The agent considered other approaches — click one to start your reason:",
  recommendedTag: "recommended",
} as const;

/**
 * The `section_ratification` card's text (unit S7, ADR 0113 §5/VD8) — a first
 * ratification leads with the section text; a superseding one keeps the delta as its
 * lead and the text behind a disclosure.
 */
/**
 * Dossier section statuses, as a person reads them. "Ratified" is the wire word and the
 * house rule bans it on screen; what the reader wants to know is that someone signed it.
 */
export const SECTION_STATUS_LABEL: Record<string, string> = {
  ratified: "Signed off",
  pending_review: "Pending review",
  waiting_for_pr: "Waiting for a PR",
  waiting_for_build: "Waiting for a Feature Build run",
};

/** The button that sends an agent-written vision section to its persona for sign-off. */
export const VISION_SECTION_SUBMIT = "Send for sign-off";

export const SECTION_RATIFICATION = {
  versionMismatch: "This section changed after you were asked, so this request can no longer be signed.",
  loadFailed: "We could not load the section text. This does not stop you from deciding.",
  checkingVersion: "Checking the section is still the version you were asked to sign…",
  // Who a request waits on (2026-09-19): "Waiting for <name> (<Persona>)" for the persona's
  // slot holder, "Waiting for <name>, standing in for <Persona>" only when the server
  // recorded `assignee_is_substitute` — the earliest admin, because the slot is empty.
  waitingFor: "Waiting for",
  standingInFor: "standing in for",
  // ADR 0151 §2: an org admin may sign any section, whoever it waits on.
  adminCanSign: "You can sign this as an org admin",
} as const;

// spec phase-b/95 VD7: when a brain section was last checked against code (the owner's wording, R13).
export const CODE_CHECKED = {
  never: "Never checked against code",
  since: "Not checked against code since",
};

// spec phase-b/86 VD13: a sign-off card that holds a proposal from a shipped request.
export const CLOSE_PROPOSAL = {
  proposedAfter: "Proposed after",
  shipped: "shipped",
  evidence: "What the request's record says",
  // spec phase-b/95 VD4: each change, tagged by what backs it.
  opsHeading: "Why each change is proposed",
  behaviour: "Behaviour change",
  correction: "Correction",
  behaviourEvidence: "The merged code:",
  correctionEvidence: "Found wrong against the code:",
  change: "Before → after",
  noTextYet: "No text yet",
  proposedText: "The text you would sign",
  hint: "Nothing changes until you sign. Rejecting leaves the section as it is.",
};

export const UI_REVIEW = {
  screensHeading: "What this changes",
  screensNone: "We could not tell which screens this affects. The changed files are listed below.",
  wordingHeading: "Wording that changed",
  wordingNone: "No visible wording changed.",
  becomes: "becomes",
  wordingAdded: "New text:",
  wordingRemoved: "Text no longer shown:",
  wordingTruncated: "Only the first few wording changes are listed — the draft has the rest.",
  pathsSummary: "Files that changed",
  captureFailed: "We could not summarise this change. The files below are what changed.",
} as const;

// unit U15 (ADR 0194–0196, spec phase-b/65): the Feature Brief on the level-1 card —
// the feature's own scope, the computed dispatch and its staleness, in place of the
// PM signing "the scope" without seeing it.
export const FEATURE_BRIEF = {
  briefHeading: "Feature brief",
  briefVersion: (version: number) => `v${version}`,
  briefDraftedBy: "drafted by the product understanding pass",
  decisionsHeading: "Decisions this feature needs",
  decisionsNone: "No open decisions.",
  // spec phase-b/69 VD11: the §01/§03 card counts the questions instead of listing them.
  questionCounts: (open: number, answered: number) =>
    `${open} ${open === 1 ? "question" : "questions"} open · ${answered} answered`,
  questionsView: "view",
  briefAbsent: "The brief appears once the intake pass finishes.",
  briefFailed: "The brief could not be drafted:",
  dispatchHeading: "What this touches",
  dispatchBlocksHeading: "Blocks",
  dispatchSeamsHeading: "Seams",
  dispatchReposHeading: "Repos",
  dispatchNone: "Nothing matched yet.",
  unknownConsumers: "unknown consumers — human check",
  stalenessHeading: "Staleness",
  stalenessNone: "No sourced sections to compare.",
  // tasks/04: the §01/§03 brief lead and the shared "what happened so far" log, reusing
  // this same copy home rather than a second one.
  leadHeading: (version: number) => `Feature brief v${version}`,
  leadDraftedBy: "drafted by the product understanding pass",
  logHeading: "What happened so far",
  logEmpty: "Nothing has happened on this request yet.",
  logFailed: "This log is incomplete — showing what could be read.",
} as const;

// unit U21 (ADR 0208): the §11 Risks card's three layers — product incidents, risks
// found while writing the spec, and risks found after the build.
export const FEATURE_RISKS = {
  productEmpty: "No incidents recorded for this product yet.",
  bothEmpty: "Risks for this feature are filled in when its spec is written, and again after it is built.",
  layerEmpty: "None found yet.",
  specHeading: "Risks found while writing the spec",
  buildHeading: "Risks found after the build",
  // unit U46 (ADR 0240): which acceptance criterion checks a spec-writing risk.
  checkedBy: (n: number) => `checked by criterion ${n}`,
  noCriterion: "no criterion",
} as const;

// unit U21 (ADR 0208 §1), reworded unit U30 (ADR 0187 §3, spec phase-b/73 `tasks/08`):
// names the actor (an org admin, re-running understanding) — the link sits beside it in
// the card, same as every other empty state's "actor + link" shape.
export const BUSINESS_TERMS_EMPTY =
  "Drafted when an org admin re-runs understanding on Product.";

// unit U24 (ADR 0212 §4, spec phase-b/73 VD3): §12's two feature-terms layers — the spec
// call's terms lead when a spec exists, the intake call's terms sit beneath as history.
export const FEATURE_TERMS = {
  specHeading: "Terms the spec uses",
  intakeHeading: "Terms this request uses",
  layerEmpty: "None named yet.",
  productHeading: (version: number | string) => `From the product's §12 — version ${version}`,
} as const;

// unit U26 (ADR 0213 §1, spec phase-b/73 VD9): every product-scoped block on a dossier
// card names itself as the product's, with version — never interleaved unlabelled with
// feature content beside it. `FEATURE_TERMS.productHeading` above is §12's per-entry
// variant (2026-09-25, session A); this is the section-level heading `BaselineArtifact`
// itself carries for §01/§11 (session C, `tasks/06`).
export const productSectionHeading = (section: string, version: number | string) =>
  `From the product's §${section} — version ${version}`;

// unit U25 (ADR 0212 §1/§3, spec phase-b/73 VD6/VD7): four gates that today show a
// static sentence or nothing at all — each now renders its real content, or an ADR
// 0187 §3 empty state naming the producer (who can move it forward, and where).
export const SECURITY_REVIEW = {
  heading: "Non-negotiable constraints",
  empty:
    "Product Understanding produces this when the request opens.",
} as const;
export const UX_INTENT = {
  heading: "Intended look and behaviour",
  empty:
    "Product Understanding produces this when the request opens.",
} as const;
export const POLICY_GUARDRAIL = {
  categoryLabel: {
    always_do: "Always do",
    ask_first: "Ask first",
    never_do: "Never do",
  } as Record<string, string>,
  filesHeading: "Files this touches",
  empty: "A Claude Code session reasoning about an incident proposes this — none has yet.",
} as const;
export const PROFILE_RATIFICATION = {
  heading: "Answers to sign off",
  empty: "The onboarding interview produces this.",
  loadFailed: "Could not load the product's answers.",
} as const;

// unit U26 (ADR 0212 §1, spec phase-b/73 VD8): `pr_review`/`feature_build_pr` — render
// only, no producer change. `feature_build_pr` is historical (ADR 0230 §1).
export const PR_REVIEW = {
  empty: "The hosted PR review job produces this — none is stored on this gate.",
} as const;
// ADR 0230 §2/§4/§5: the app's review of each PR against the request — advice, never a gate.
export const PR_GOAL_REVIEW = {
  heading: "The app's review of each pull request",
  lead: "Checked against the request and its acceptance criteria. This is advice: merging happens in GitHub, and it never holds the close.",
  none: "Each pull request is reviewed here once Verification has passed.",
  noLinks: "There is no pull request on this request to review.",
  ready: "Ready to merge",
  notReady: "Not ready — fix these first",
  queued: "Review queued…",
  running: "Reviewing…",
  failed: "The review didn't finish",
  draftCriteria: "Reviewed against draft acceptance criteria (not yet signed).",
  noCriteria: "This request has no acceptance criteria — reviewed against the request itself.",
  changes: "What I'd change",
  notRead: "Not read (too large to include)",
  commentPosted: "Also posted on the pull request",
  commentFailed: "Not posted on the pull request",
  reviewAgain: "Review again",
  verdict: { met: "Met", partly_met: "Partly met", not_met: "Not met", cant_tell: "Can't tell" },
} as const;

export const FEATURE_BUILD_PR = {
  diffHeading: "What the UX review covered",
  outcomeHeading: "UX review outcome",
  loadFailed: "Could not load the request this gate belongs to.",
} as const;

// unit U30 (ADR 0214 §1/§3, spec phase-b/73 `tasks/08`): the "changed since" lead-in — a
// gate is never withdrawn or requeued when its artifact moves; the card just says so.
export const ARTIFACT_CHANGED = {
  kindLabel: {
    build_evidence: "the build evidence",
    test_plan: "the test plan",
    feature_spec: "the spec",
    ui_review_evidence: "the UX diff",
  } as Record<string, string>,
  lead: "Changed since this sign-off was asked:",
} as const;

// spec phase-b/88 VD4 (ADR 0239 §2): the line under an answered question naming its source,
// which the server sets (`patch_data.answer_sources`). A row with no sources shows no line.
// ADR 0246 (D4): "AI can decide" on a question — recorded as a delegation; the AI's actual pick
// is shown wherever the decision is shown, never as a person's answer. `AI_DECIDES_ANSWER` is
// the text the button fills and the server reads back (`_helpers.AI_DECIDES_ANSWER`).
export const AI_DECISION = {
  button: "AI can decide",
  buttonAnswer: "AI can decide",
  choice: (pick: string) => `decided by the AI — its choice: ${pick}`,
  notStated: "decided by the AI — its choice was not stated",
  condition: (said: string) => ` · the person asked: ${said}`,
} as const;

// spec phase-b/98 VD5 (ADR 0263 §6): the muted line under a spec decision's question.
export const SPEC_DECISION_WHY = (why: string) => `Why this blocks the build: ${why}`;

/** ADR 0248 §2: what a person typed after "AI can decide" ("" for the bare button answer). */
function delegationCondition(answer: string): string {
  return answer
    .replace(/\s*— the AI picks and states which option it chose\s*$/, "")
    .replace(/^\s*AI can decide\W*/i, "")
    .trim();
}

/** One decision-ledger row as a line — a delegated one leads with the AI's choice. */
export function decisionRowLine(r: Record<string, unknown>): string {
  const plain = String(r.answer ?? "").replace(/[^\w\s]/g, " ").trim().toLowerCase();
  if (r.delegated_to_ai || plain.startsWith("ai can decide")) {
    const said = delegationCondition(String(r.answer ?? ""));
    return `Question: ${r.question} · ${r.ai_choice ? AI_DECISION.choice(String(r.ai_choice)) : AI_DECISION.notStated}${said ? AI_DECISION.condition(said) : ""}`;
  }
  return Object.entries(r)
    .map(([k, v]) => `${humaniseKey(k)}: ${v}`)
    .join(" · ");
}

export const ANSWER_SOURCE = {
  delegated_to_ai: (name: string, when: string) => `Left to the AI — ${name}, ${when}`,
  recommendation: (name: string, when: string) => `Recommendation accepted — ${name}, ${when}`,
  other_option: (name: string, when: string) => `Picked an option — ${name}, ${when}`,
  own_words: () => "Own words",
  substituteSuffix: " (as substitute)",
} as const;

// spec phase-b/90 (ADR 0241): the level-1 card's repo list says why each repo is ticked or not, and
// shows what the brief named that the card cannot tick (a note, never a checkbox).
export const LEVEL_1_REPOS = {
  notInBrief: (blocks: string) => `not in the brief — proposed because the request text matched ${blocks}`,
  notInBriefShort: "not in the brief",
  briefNamedNone: "the brief named no repos",
  briefOtherRepo: (repo: string) => `the brief also names ${repo} — not proposed, not added`,
  briefUnmatched: (name: string) => `the brief names "${name}" — no connected repo has that name`,
} as const;

// unit U40 (ADR 0222): plain words for why the request's one live item isn't this tab yet —
// the server names the reason (`Dossier.waiting`), this file only supplies its wording.
export const WAITING_REASON = {
  jobRunning: {
    "open-dossier": "Waiting for the request to finish being prepared.",
    plan: "Waiting for the planning run to finish.",
    "level-2": "Waiting for the planning run to finish.",
    "qe-draft": "Waiting for the QA draft to finish.",
    "qa-check": "Waiting for the QA check to finish.",
  } as Record<string, string>,
  jobRunningDefault: "Waiting for background work on this request to finish.",
  artifactMissing: {
    "12": "Waiting for the requirements and acceptance criteria to be written.",
    "11": "Waiting for the spec and task file to be written.",
    "10": "Waiting for the test plan and results to be recorded.",
  } as Record<string, string>,
  artifactMissingDefault: "Waiting for its content to be written.",
  notYourTurn: "Waiting for an earlier item on this request to be answered first.",
  // An item whose stage comes after the live one — the request hasn't reached it yet.
  notLiveYet: (stage: string) => `This waits for the ${stage} stage.`,
} as const;

// The request page's "Waiting on you" card when nothing on it is clickable for the viewer.
export const WAITING_ON_YOU_NONE = "Nothing is waiting on you right now.";

/**
 * Fallback plain words for a stored option value, for a screen with no ontology field at
 * hand to read `option_labels` from — only what a person reads.
 */
export const OPTION_LABEL: Record<string, Record<string, string>> = {};

/**
 * A stored option value as a person should read it (unit U3, ADR 0140 §1). `labels` is
 * an ontology field's own `option_labels` (`OntologyField.option_labels`) where one is at
 * hand — the source of truth, since the wording lives with the question that offers the
 * option — falling back to `OPTION_LABEL` above, then to the raw value.
 */
export function optionLabel(
  value: string,
  labels?: Record<string, string> | null,
  fieldKey?: string,
): string {
  return labels?.[value] ?? (fieldKey ? OPTION_LABEL[fieldKey]?.[value] : undefined) ?? value;
}
