export interface Run {
  run_id: string;
  tenant_id: string;
  repo: string;
  pr_number: number;
  action: string;
  deployment_model: string;
  status: string;
  started_at: string;
  completed_at: string | null;
  error: string | null;
  report_chars: number | null;
  comment_action: string | null;
  initiated_by: string | null;
  // phase-b/11 (P6, VD12) — null on legacy-engine runs (cost) / native + pre-unit runs (all).
  cost_usd: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  prompt_hash: string | null;
}

// Phase D spec 09 (task 02): a session's DB row (agent_monitoring/db_sqlite.py
// `sessions` table) — `digest_markdown` is null until the session is closed;
// `reviewed_by`/`reviewed_at` stay null until a human PATCHes the digest (D3: optional,
// not a gate).
export interface Session {
  id: string;
  org_id: string;
  repo: string;
  title: string;
  opened_by: string | null;
  opened_at: string;
  closed_at: string | null;
  digest_markdown: string | null;
  digest_path: string | null;
  expires_at: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  dossier_id: string | null;
  // spec phase-b/55 (ADR 0184 §1): the request this session is bound to — null for a session
  // with no request. `waiting_on.user_ids` is who the pending step is assigned to (data, so the
  // "waiting on me" filter is the same list for every member).
  request: SessionRequest | null;
}

export type RequestStage = "request" | "scope" | "signoffs" | "built" | "closed";

export interface SessionRequest {
  dossier_id: string;
  heading?: string;
  heading_error: string | null;
  work_kind: string | null;
  kind_label: string;
  status: "open" | "closed";
  stage: RequestStage;
  signed: number;
  signed_of: number;
  note: string | null;
  // spec phase-b/82 (ADR 0220 §1): several signers of one stage can be live at once —
  // `personas` names them all, `user_ids` is their union, `persona` is the first.
  waiting_on: { persona: string; personas?: string[]; user_ids: string[] } | null;
}

export interface SessionDetail extends Session {
  runs: Run[];
  participants: string[];
}

export interface FileContextDigest {
  session_id: string;
  title: string;
  digest_markdown: string;
  reviewed: boolean;
}

export interface FileContextResponse {
  digests: FileContextDigest[];
  docs: string[];
}

// spec phase-b/56 (ADR 0184 §2): the request a gate belongs to, read fresh from the dossier.
export interface ApprovalRequest {
  dossier_id: string;
  heading: string;
  kind: string | null;
  requested_by: string | null;
  closed: boolean;
}

// An open request with no pending card — `GET /api/requests/in-progress` (ADR 0211,
// 2026-10-04 correction note). `stage_*` is the request page's own live stage.
export interface InProgressRequest extends ApprovalRequest {
  stage_key: string;
  stage_label: string;
}

export interface Approval {
  id: string;
  // `null` when the gate is not tied to a request (product-level gates, headless runs).
  request?: ApprovalRequest | null;
  run_id: string;
  type: string;
  status: string;
  pr_url: string | null;
  reason: string | null;
  patch_data: string | null;
  created_at: string;
  resolved_at: string | null;
  resolved_by: string | null;
  // Dossier persona gates (phase-d/06 / phase-b/14 / phase-b/15): which persona slot
  // owns the gate, and the user it is assigned to (denormalised from claims_json).
  persona?: string | null;
  assigned_to?: string | null;
  // `GET /api/approvals` only (2026-09-28): this row is its request's one clickable item
  // right now (ADR 0222) and the caller may resolve it — the request page's own rule.
  your_turn?: boolean;
  // Queue aging + urgency (phase-b/27 / unit S5, ADR 0035 amendment). `age_days` is
  // derived from `created_at` on read (no stored column); the SPA maps it to a colour
  // band. Urgency is raised by a stakeholder other than the assignee, with a reason.
  age_days?: number;
  urgency_raised_by?: string | null;
  urgency_reason?: string | null;
  urgency_raised_at?: string | null;
  // Staleness propagation (unit D3, phase-d/12). A `section_ratification` record goes
  // `stale` when its section's `version` moves past what was signed; the row is flagged
  // (never reopened) and a fresh gate is opened. Display-only — nothing enforces.
  stale?: number;
  stale_against_version?: number | null;
  section_snapshot_version?: number | null;
  // Decision verbs (unit D12, ADR 0102 §1): the verb actually invoked, alongside the
  // unchanged three-value `status`. `NULL` on any row resolved before this shipped, or
  // through the plain `/approve` / `/reject` routes those two keep working untouched.
  decision?: string | null;
  conditions?: string | null;
  // unit U30 (ADR 0214 §3, spec phase-b/73 `tasks/08`): the artifact's version as it
  // stands now, keyed by `artifact_refs[].kind` (that pointer itself lives on
  // `patch_data`, parsed client-side like every other gate-typed field) — attached at
  // GET time like `age_days`, absent for a gate carrying no `artifact_refs`. Compared
  // against the matching pointer entry to lead the card "changed since this sign-off was
  // asked" (VD11).
  current_artifact_versions?: Record<string, number | string>;
  // S4 P9 (ADR 0113): the request's spec, read-only, on the UX and security gates only —
  // those open before the spec exists so carry no `artifact_refs`; null until it does.
  linked_spec?: { packet_id: string; version: number; markdown: string } | null;
}

// unit D12 tasks/03/04 (ADR 0102 §4/§5): the advisory RICE score at the `feature_scope`
// gate. Deliberately a distinct shape from `RiskScore` — the two are never blended.
export interface FeatureScore {
  dossier_id: string;
  version: number;
  reach: number | null;
  reach_source: "human" | null;
  impact: number;
  impact_source: "derived" | "human";
  confidence: number;
  confidence_source: "derived" | "human";
  effort: number;
  effort_source: "derived" | "human";
  rice: number | null;
  created_by: string;
  created_at: string;
}

// The `BlastRadiusScore` snapshot Impact was partly derived from — Change Impact's risk
// score, rendered separately, never combined with `FeatureScore`.
export interface RiskScore {
  blast_radius: number;
  severity_score: number;
  severity_label: string;
  keystones_touched: { [key: string]: unknown }[];
  confidence_notes: string[];
}

export interface FeatureScoreResponse {
  feature_score: FeatureScore | null;
  risk_score: RiskScore | null;
}

// unit D3 — GET /api/approvals/{id}/delta: a prose diff of the signed section snapshot
// vs the section's current text, plus the artifacts realizing the section's describing
// blocks (unit D8, `block_realizations` — the product-scoped replacement for unit D2's
// unit D2's dropped per-connection edge table).
export interface ApprovalDelta {
  signed_version: number | null;
  current_version: number;
  prose_diff: string;
  current_artifacts: { artifact_path: string; source: string }[];
}

export interface PipelineStage {
  name: string;
  label: string;
  status: "reached" | "skipped" | "failed";
}

export interface RunContextResponse {
  context: Record<string, unknown> | null;
  pipeline_stages: PipelineStage[];
}

// Phase D spec 05: one merged row from GET /api/activity — a job with no run yet, or a
// run (job-produced or CLI-direct). `unified_status` collapses jobs.status/runs.status
// into one vocabulary (see agent_monitoring/db_sqlite.py::list_activity's docstring).
export type UnifiedStatus =
  | "queued"
  | "running"
  | "waiting_on_human"
  | "paused"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "rejected";

export interface ActivityItem {
  id: string;
  kind: "run" | "job";
  unified_status: UnifiedStatus;
  repo: string | null;
  action: string;
  actor: string | null;
  started_at: string;
  run_id: string | null;
  job_id: string | null;
  // unit R20 (VD7): set by the server's one eligibility helper — never derived here.
  can_check_deployment?: boolean;
  // spec phase-b/56 (ADR 0184 §5): the request this run is for, and its pending gate's type.
  request?: { dossier_id: string; heading: string; closed: boolean; gate_type: string | null } | null;
}

export interface Stats {
  total_runs: number;
  runs_by_status: Record<string, number>;
  runs_by_action: Record<string, number>;
  pass_fail_by_action: Record<string, { succeeded: number; failed: number }>;
  pending_approvals: number;
  // ADR 0211 §1: pending requests (plus gates tied to no request) — what the top level counts.
  pending_items?: number;
  avg_approval_turnaround_seconds: number | null;
  // phase-b/11 (P6, VD11) — SUM(cost_usd) over the org's runs; null when every run
  // predates the unit or ran on the legacy/native engine (no cost captured). "$0" is
  // never shown for null.
  total_cost_usd: number | null;
}

export interface OrgSummary {
  id: string;
  name: string;
  role: "admin" | "member";
}

export interface Me {
  user_id: string | null;
  // The caller's profile (ADR 0181). `display_name` is derived server-side from
  // first/last name — null when neither is set, so the SPA falls back to `email`.
  email: string | null;
  first_name: string | null;
  last_name: string | null;
  job_title: string | null;
  display_name: string | null;
  // `null` for a waiting user with no org membership (ADR 0091) — the SPA shows the
  // waiting screen instead of routing into an org-scoped page.
  org_id: string | null;
  // Caller's role in the current org (per-org, not global — ADR 0045, spec phase-b/10).
  // `null` alongside `org_id: null`.
  role: "admin" | "member" | null;
  orgs: OrgSummary[];
}

export interface Org {
  id: string;
  name: string;
  created_at: string;
}

export interface OrgMember {
  user_id: string;
  email: string;
  display_name: string | null;
  joined_at: string;
  role: "admin" | "member";
}

export interface OrgPersona {
  persona: string;
  user_id: string;
  assigned_by: string | null;
  assigned_at: string;
}

export interface RepoConnection {
  id: string;
  org_id: string;
  provider: string;
  remote_url: string;
  default_branch: string | null;
  cache_mode: string;
  cache_config: string | null;
  // unit X1 (ADR 0127 §2): the connection's own GitHub App install; null = org-level fallback.
  // Read-only here — only the install callback writes it.
  github_installation_id: number | null;
  created_at: string;
}

// unit P7 (ADR 0065) — the org's per-org runtime routing config. Every binding field is
// an ADR 0015 secret-store *reference*, never a credential.
export interface RuntimeConfig {
  cloud_provider: string | null;
  key_vault_uri: string | null;
  secrets_manager_arn: string | null;
  secret_manager_project: string | null;
  github_installation_id: number | null;
  ado_organization: string | null;
  ado_project: string | null;
  updated_at: string | null;
  updated_by: string | null;
  configured: boolean;
  // unit U3 (ADR 0139 VD1/VD2): how many repos make up this product (null until an
  // admin answers), and the server-computed readiness the SPA never recomputes.
  expected_repo_count: number | null;
  repos: RepoReadiness;
  // unit U3 tasks/04 (ADR 0141 §2-§3, VD14): when the product was last understood
  // (cross-repo pass + derivation), and whether any connection's code was re-read
  // since then — the banner input `tasks/05`'s Product page renders.
  last_understood_at: string | null;
  code_changed_since_understood: boolean;
}

export interface RepoReadiness {
  declared: number | null;
  connected: number;
  read: number;
  all_read: boolean;
}

// Phase D spec 06 (onboarding) — one checklist step's outcome. Fields beyond
// status/error vary per step (map_built carries counts, repo_profile carries `found` + `folder`,
// docs_bridge carries index counts) so this stays loosely typed rather than one variant
// per step name.
export interface OnboardingStep {
  status: string;
  error?: string;
  found?: boolean;
  files?: number;
  edges?: number;
  endpoints?: number;
  entities?: number;
  docs_indexed?: number;
  sections_indexed?: number;
  mentions_indexed?: number;
  // G2 (2026-09-15) — the best-effort steps `_saved_step_outcome`/`_derive_onboarding_
  // baseline_sections`/`run_and_report_onboarding_interview`/`_discover_and_report_docs_
  // mirror`/`_check_repo_profile_quality` (agent_core) actually emit; OnboardingPanel.tsx's
  // `stepDetail`/warning block read these.
  skipped?: boolean;
  reason?: string;
  not_saved?: string[];
  questions_asked?: number;
  auto_detected?: number;
  answered?: number;
  unknown?: number;
  sections?: Record<string, string>;
  reported?: boolean;
  spooled?: boolean | string[];
  materialized?: number;
  note?: string;
  contradictions?: { job: string; ours: string; theirs: string }[];
  repo_profile_version?: string | null;
  // unit U4 tasks/01 (ADR 0142 §1, VD1/VD2): `map_built`'s folder report — breadth-first
  // to depth 3, at most 800, hidden/vendored/build-output names skipped. The parts tree
  // (`tasks/02`) is its only reader; a repo read before commit `4c83154` simply has no
  // `folders` key — that absence is a distinct, displayed state, not `[]` (Review Note 5).
  // `folders_truncated`/`folders_total` are present only when the walk hit the budget.
  folders?: ProductFolder[];
  folders_truncated?: boolean;
  folders_total?: number;
}

export interface ProductFolder {
  path: string;
  depth: number;
}

// unit U3 (ADR 0140 §1, VD4); unit U4 (ADR 0142 §2, VD3) — one item of the v3 `parts`
// answer. `path: ""` is the whole repository. `produced_by` now lives on the *item*
// too, not only the answer: absent reads as `"auto"` (an AI proposal never confirmed by
// a person), and confirming one node in the tree writes that item `"human"` without
// touching any other item's `produced_by` (Review Note 1/2).
export interface PartItem {
  repo_url: string;
  path: string;
  role: string;
  build_command?: string;
  test_command?: string;
  produced_by?: "auto" | "human";
}

// unit U3 (ADR 0140 §2, VD7/VD9): one stored clarifying question. `GET
// /api/products/{id}/questions?status=open` returns the table row as-is, so this is
// the row's own shape — `options_json`/`source_repo_ids_json` arrive JSON-encoded.
export interface ProductQuestion {
  id: string;
  product_id: string;
  moment: "repo" | "cross_repo" | "new_repo" | string;
  question: string;
  options_json: string;
  fact_key: string | null;
  source_repo_ids_json: string;
  evidence: string | null;
  status: "open" | "answered" | "dismissed" | string;
  answer_option: string | null;
  answer_text: string | null;
  answered_by: string | null;
  prompt_version: string;
  created_at: string;
  answered_at: string | null;
}

// Unit D6 (phase-d/13 tasks/03 Step 3) — one hard prerequisite for a successful
// onboard + interview, in plain language. `status` ∈ ok | missing | warn | unknown.
export interface OnboardingPrerequisite {
  key: string;
  label: string;
  status: "ok" | "missing" | "warn" | "unknown";
  detail: string;
  action: string | null;
}

// Unit D9, ADR 0096 §4/§5, `tasks/04` — the customer's free edit. `version` is `null`
// until the first `PUT` (a fresh template/skip/drafted body has no content hash yet).
export interface RepoProfile {
  body: string;
  version: string | null;
}

// Unit U41 (ADR 0232 §4, phase-b/84 VD13) — one repository's repo docs, read-only.
export type RepoDocsKind = "overview" | "entry_points" | "contracts" | "folder" | "workflow" | "decisions";

export interface RepoDocsPageSummary {
  page_key: string;
  kind: RepoDocsKind;
  title: string;
  folder_path: string | null;
  summary: string | null;
  version: number;
  commit_sha: string | null; // close-written pages (decisions) have no commit
  status: "current" | "stale" | "failed";
  error: string | null;
}

export interface RepoDocsLink {
  line_no: number;
  target_kind: "file" | "route" | "class" | "name";
  target_path: string;
  target_name: string | null;
  status: "verified" | "unverified" | "stale";
}

export interface RepoDocsPage extends RepoDocsPageSummary {
  body_md: string;
  links: RepoDocsLink[];
}

export interface RepoDocsIndex {
  repo_id: string;
  remote_url: string | null;
  provider: string | null;
  read: boolean;
  status: string;
  step: { status: string; error?: string } | null;
  pages: RepoDocsPageSummary[];
  profile: { version: string | null } | null;
}

export interface OnboardingChecklist {
  repo_id: string;
  status: string;
  steps: Record<string, OnboardingStep>;
  error: string | null;
  has_repo_profile: boolean;
  // Phase D spec 06 task 02, Steps 8-9: webhook-triggered re-index + staleness.
  last_push_seen_at: string | null;
  last_reindexed_at: string | null;
  stale: boolean;
  // unit X3 / ADR 0070 §5: a stored remote_url still carrying an embedded PAT.
  credential_in_url?: boolean;
  // G6 Layer 2 — "where does your code live?", the connect form / checklist input's
  // current value.
  scan_root?: string;
  // unit D6 (phase-d/13 tasks/03 Step 3).
  prerequisites?: OnboardingPrerequisite[];
}

// Unit D6 (phase-d/13) — the authored product ontology and a profile's completeness.
// One item-field inside a `record_list` (unit D8, ADR 0095 §1) — the same shape as a
// top-level field minus `consumed_by`, which the parent already carries.
export interface OntologyItemField {
  key: string;
  label: string;
  question: string;
  type: string;
  required: boolean;
  enum_values?: string[] | null;
  help?: string | null;
}
export interface OntologyField {
  key: string;
  label: string;
  question: string;
  type: string;
  required: boolean;
  consumed_by: string;
  writes_through_to?: string | null;
  // Both have always been in `GET /api/ontology` (agent_core/ontology/loader.py
  // `Field.to_dict`); unit U2 `tasks/05` is the first surface that renders an input per
  // field type, so it is the first to need them declared.
  enum_values?: string[] | null;
  item_fields?: OntologyItemField[] | null;
  help?: string | null;
  detectable?: boolean;
  // unit U3 (ADR 0140 §1): the label `copy.ts::optionLabel` reads for each `enum_values`
  // option, and whether the interview may ask this field at all (false for the five
  // connect-flow fields — written only by the connect flows, never asked).
  option_labels?: Record<string, string> | null;
  asked?: boolean;
  // ADR 0155: feeds a live integration or org_runtime_config, not a cosmetic field —
  // dismissing/"I don't know" still counts as answered but warns (unresolved_critical)
  // instead of blocking.
  critical?: boolean;
}
export interface OntologyCategory {
  key: string;
  label: string;
  fields: OntologyField[];
}
export interface Ontology {
  version: number;
  categories: OntologyCategory[];
}
export interface ProfileCompletenessCategory {
  answered: number;
  total: number;
}
export interface ProfileCompleteness {
  overall: number;
  by_category: Record<string, ProfileCompletenessCategory>;
  missing_required: string[];
  // ADR 0155: critical fields resolved via "I don't know"/dismiss rather than a real
  // value — never blocks, but the UI warns for these (never for a good-to-have field).
  unresolved_critical: string[];
}

// ADR 0155 — one proposed answer for a still-unresolved critical field, from the
// free-text clarification box on the Product page.
export interface CriticalClarificationProposal {
  field_key: string;
  label: string;
  value: string;
}
export interface CriticalClarificationResponse {
  proposals: CriticalClarificationProposal[];
  unavailable: boolean;
}
export interface ProductProfile {
  id: string;
  name: string;
  ontology_version: number;
}

// unit D8 (ADR 0094 §5, spec phase-d/17 tasks/09): GET /api/products/{id}/benchmark.
// Computed at request time — no stored score, and it drives no UI gate.
export interface ProductBenchmarkFeature {
  dossier_id: string;
  // spec phase-b/56 (ADR 0184 §4): what Product → Features lists the closed request as.
  heading: string;
  work_kind: string | null;
  closed_at: string | null;
  digest_markdown: string | null;
  callbacks: number;
  unknown_consumer_callbacks: number;
  matched: number;
  unpredicted: number;
  unreached: number;
  human_classification: "fine" | "something_wrong" | "not_classified";
  joint_reading: string;
}
export interface ProductBenchmark {
  product_id: string;
  computed_at_request_time: boolean;
  window: string;
  callbacks: number;
  unknown_consumer_callbacks: number;
  per_feature: ProductBenchmarkFeature[];
  note: string;
}
export interface ProfileAnswer {
  field_key: string;
  status: string;
  version: number;
  produced_by: string | null;
  // `GET …/products/{id}/profile` returns the stored row, so the answer's own value has
  // always been on the wire — unit U2 (`tasks/05`) is the first surface that shows it,
  // which is why it is only declared now. JSON-encoded, as stored (ADR 0071 §5).
  value_json?: string | null;
}

// Feature Dossier (Phase D spec 06 task 02, D5/ADR 0022) — the five fixed arc42 sections
// a dossier amends: 01 Product Understanding, 03 Change Impact, 12 Glossary (Domain
// Expert), 11 Risks (Tech Lead), 10 Feature Build test-run evidence. Not the fuller
// spec-ontology.md Section/correspondence graph — D5 explicitly excludes that.
export type DossierSectionStatus =
  | "unstarted"
  | "waiting_for_pr"
  | "waiting_for_build"
  | "pending_review"
  | "ratified";

export type SequenceStepState = "resolved" | "live" | "upcoming" | "skipped";
export interface SequenceStep {
  key: string;
  persona: string;
  kind: string;
  // spec phase-b/74 (ADR 0216 §1-§2): which of the 7 stages this step belongs to.
  stage?: string;
  state: SequenceStepState;
  user_ids: (string | null)[];
  waiting_for?: string | null;
}

// spec phase-b/74 (ADR 0216 §1-§2, VD3): the server's one stage table — Intake, Triage,
// Analysis, Design, Implementation, Verification, Release readiness. Distinct from
// `RequestStage` above (the Sessions list's coarse 5-value pipeline stage). `passed`
// (unit U32, spec phase-b/75, ADR 0216 §4 VD3) and `gate_types` (the stage's section-less
// sign-off gates, derived from the same table) key the request page's stage blocks.
export interface RequestStageInfo {
  key: string;
  label: string;
  gate_question: string;
  passed: boolean;
  gate_types?: string[];
  // spec phase-b/82 (ADR 0220 §2): outside this request's stage path — passes, never live.
  skipped?: boolean;
  // ADR 0269: the intake pass picked this stage; it can never be skipped; the sequenced
  // signers whose turn it is.
  suggested?: boolean;
  fixed?: boolean;
  personas?: string[];
}

export interface RequestStall {
  stage_key: string;
  reason: string;
  can_restart: boolean;
}

// A dossier's ratifiable arc42 section and who signs it — replaces the SPA's own
// hardcoded `SECTIONS`/`DIRECT_RATIFY_SECTIONS`.
export interface RequestSectionSigner {
  key: string;
  persona: string;
  direct_ratify: boolean;
  stage: string;
}
export type LearningEvent = "sent_back" | "approved_with_conditions" | "rejected" | "recommendation_promoted";
export interface DossierLearning {
  id: string;
  event: LearningEvent;
  text: string;
  origin_kind: "gate" | "section" | "recommendation";
  origin_type: string;
  origin_id: string;
  author_persona: string | null;
  author_user_id: string | null;
  created_at: string;
}

export interface DossierNote {
  id: string;
  kind: "progress" | "blocker" | "note";
  text: string;
  author_email: string | null;
  auth_source: string;
  created_at: string;
}

export interface RequestSequence {
  sequenced: boolean;
  steps: SequenceStep[];
  live: SequenceStep | null;
  // spec phase-b/82 (ADR 0216 §4, ADR 0220 §1): every live signer of the live stage (any
  // order), and that stage's key — `live` is the first of `live_steps`.
  live_steps?: SequenceStep[];
  live_stage?: string | null;
}

export interface PrLinkEntry {
  url: string;
  repo: string;
  number: number;
  source: string;
  added_at: string;
}

// ADR 0230 §2/§3: the app's advisory goal review of one PR link (request meta `pr_reviews`).
export type PrReviewVerdict = "met" | "partly_met" | "not_met" | "cant_tell";
export interface PrReview {
  status: "queued" | "running" | "done" | "failed";
  trigger?: string;
  requested_at?: string;
  reviewed_at?: string;
  error?: string | null;
  recommendation?: "ready" | "not_ready";
  summary?: string;
  criteria?: { criterion: string; verdict: PrReviewVerdict; evidence: string }[];
  changes?: string[];
  criteria_source?: "signed" | "draft" | "none";
  not_read?: string[];
  comment?: { action: string | null; url: string | null; error: string | null };
}

export interface BuildEvidenceEntry {
  run_id?: string;
  status?: string;
  pr_number?: number;
  pr_url?: string;
  report?: string;
}

// spec phase-b/87 (VD7): what a planning run read — one row per input, in this order.
export interface ContextManifestRow {
  key: string;
  label: string;
  state: "included" | "trimmed" | "none";
  count: number;
  chars_kept: number | null;
  chars_total: number | null;
  pass_chars?: number | null; // ADR 0247: characters read in the separate reading pass
  version?: number | null;
  reason?: string | null;
  source?: string;
  // spec phase-b/96 (VD12): the repo-docs pages the run chose, and why; absent on older runs.
  chosen?: { key: string; reason: string }[];
  skipped?: string[];
  gone?: string[];
  ignored_asks?: { key: string; note: string }[];
  toc_chars?: number;
  pick_calls?: number;
  plan_calls?: number;
}

export interface ContextManifest {
  phase: string;
  source: string | null;
  context_version: string | null;
  inputs: ContextManifestRow[];
}

export interface Dossier {
  id: string;
  tenant_id: string;
  // Product-scoped since unit D8 (ADR 0094 §2): a dossier is a change proposal against
  // the product's baseline, not one repo's. `repo_connection_id` is gone.
  product_id: string;
  // ADR 0229 §2: the newest of `pr_links` — kept for single-link surfaces only.
  pr_url: string | null;
  // ADR 0229 §1: every pull request link on the request, oldest first; none is required.
  pr_links?: PrLinkEntry[];
  // ADR 0230 §3: the goal review of each current PR link, keyed by URL. Absent on older responses.
  pr_reviews?: Record<string, PrReview>;
  status: "open" | "closed";
  // spec phase-b/55 (ADR 0183): the system-written `<Kind>: …` heading, derived server-side
  // when the stored `title` is null; `heading_error` says why the model pass did not write it.
  heading?: string;
  // spec phase-b/56 (ADR 0184 §4): the ADR 0049 digest of the bound session — null until written.
  digest_markdown?: string | null;
  heading_error?: string | null;
  // spec phase-b/58 (ADR 0187): the bound session (transcript link) and where each section
  // card's artifact lives. §12/§11 carry the product baseline text and a delta against the
  // product's last signature. Both absent on older API responses.
  session_id?: string | null;
  section_artifacts?: Record<
    string,
    {
      source: "request" | "packet" | "baseline_section" | "build_evidence";
      text?: string;
      version?: number;
      last_signed?: { version: number; at: string; by: string } | null;
      prose_diff?: string;
      // unit U17 (ADR 0200/0201): on §10, the QE agent's drafted test_plan — or its
      // failure marker — beside the build evidence. Absent when neither exists yet.
      test_plan?: {
        packet_id?: string;
        status?: string;
        produced_by?: string;
        cases?: { name?: string; description?: string; source?: string }[];
        coverage_notes?: string | null;
        plain_summary?: string | null;
        test_plan_error?: string;
      };
      // ADR 0216 correction 2026-09-30 (b): on §10, the build's test run read live — for a
      // gate opened before its build, whose own patch_data carries none.
      build_evidence?: BuildEvidenceEntry;
      // ADR 0216 correction 2026-09-30 (c): this request's newest build per PR link.
      builds?: BuildEvidenceEntry[];
    }
  >;
  primary_run_id: string | null;
  sections: Record<string, DossierSectionStatus>;
  claims: Record<string, string>;
  approvals: Approval[];
  // phase-b/17 (unit S6, ADR 0053): persona slots turned to auto for this feature by an
  // admin. Member-open (read); only an admin mutates it.
  auto_delegations: Record<string, AutoDelegation>;
  // unit S4 (ADR 0037 / ADR 0062): recommendations attached to each gate, keyed by
  // approval id. Advice from anyone in the org — never a signature, never satisfies a gate.
  recommendations: Record<string, Recommendation[]>;
  // unit D8 (ADR 0094 §2/§3): the level-1 dispatch gate (the newest, if it was re-opened)
  // and — once it resolves — the per-repo hand-offs it cut. Absent on older API responses.
  level_1?: Approval | null;
  handoffs?: DossierHandoff[];
  // spec phase-b/57 (ADR 0185): which step is live and what is ahead. `sequenced: false` is a
  // request submitted before the sequence shipped — rendered exactly as before. Absent on older API responses.
  request_sequence?: RequestSequence;
  // spec phase-b/74 (ADR 0216 §1-§2 VD3): the server-owned stage table — the one source for the
  // stage strip and the section cards' grouping. Absent on older API responses.
  stages?: RequestStageInfo[];
  // ADR 0258 §2: the live stage stopped with nothing running and nobody to act — derived on
  // read. `null` on a request that is moving. Absent on older API responses.
  stall?: RequestStall | null;
  section_signers?: RequestSectionSigner[];
  // spec phase-b/60 (ADR 0189): the request's append-only learning ledger, newest first.
  // Absent on older API responses.
  learnings?: DossierLearning[];
  session_notes?: DossierNote[];
  // §11/§12 owner's send-back note, keyed by section key. Absent on older API responses.
  section_sent_back?: Record<string, { reason: string; by: string; at: string }>;
  // unit D10 (ADR 0100 §3): the per-feature required-persona set. `proposed` is what
  // Product Understanding computed (over-inclusively); `ratified` is the architect's set
  // at the level-1 gate — null until level-1 approves. Every persona gate is conditional
  // on `ratified` (ADR 0100 §4). Absent on older API responses.
  required_personas?: RequiredPersonas;
  // ADR 0185 §2 amendment: true while `open-dossier`'s LLM passes are still computing the
  // persona set / sign-off order. The scope screen greys out "Approve scope" and says so
  // while either is true, instead of showing a stale "ask 0 people" as ready to click.
  required_personas_pending?: boolean;
  signoff_order_pending?: boolean;
  // ADR 0222: the one item on this request that may ever be clickable right now — computed
  // server-side (`compute_request_action_state`), never derived in the SPA. Exactly one of
  // `next_action`/`waiting` is set, or both are null when nothing is pending.
  next_action?: { item_id: string; kind: "signoff" | "question" | "level_1_decision" | "build" } | null;
  // `waiting` names why the item that would otherwise be `next_action` isn't yet — every
  // OTHER open item's reason is simply "not this one" (derived client-side, no server field).
  waiting?: {
    item_id: string;
    reason_code: "job_running" | "artifact_missing";
    job_kind?: string;
    section?: string;
  } | null;
  // unit D10 (ADR 0099 §4): a derived label — any required packet absent, unsigned, or a
  // customer upload with a thin/missing shape review. Recomputed on every read, never
  // stored; blocks nothing (ADR 0039). Absent on older API responses.
  yellow?: YellowResult;
  opened_at: string;
  closed_at: string | null;
  job_id?: string;
  // unit D12 tasks/03/04 (ADR 0102 §4/§5): the advisory RICE score at the
  // `feature_scope` gate, and the separate risk-score object it partly reads Impact
  // from. Absent on older API responses (before this shipped).
  feature_score?: FeatureScore | null;
  risk_score?: RiskScore | null;
  // unit D15 (ADR 0104 §1/§2, spec phase-d/23 `tasks/02`): the work request. `null` on
  // every dossier opened before this shipped, and never backfilled.
  work_kind?: WorkKind | null;
  request_text?: string | null;
  requested_by?: string | null;
  // unit U15 (ADR 0194 §1, ADR 0196 §3): the living, dossier-scoped context document
  // drafted at intake and appended by later gates. `null` when intake has not drafted one
  // yet or the pass failed — `feature_brief_error` names why. Never signed, never
  // blocking (surfaced only, ADR 0039).
  feature_brief?: FeatureBrief | null;
  feature_brief_error?: string | null;
  // spec phase-b/87 (VD8): a planning run that could not read its inputs — the reason, in words.
  run_inputs_error?: { phase: string; reason: string; at: string } | null;
  // unit U15 (ADR 0195 §1): the composed "what happened so far" log — the brief's own
  // appends joined with the request's learning ledger and resolved gate decisions, in
  // timestamp order. A degraded read appends one "notice" entry rather than going silently
  // empty. Absent on older API responses.
  feature_brief_log?: FeatureBriefLogEntry[];
  // unit U24 (ADR 0212 §4, spec phase-b/73 VD1/VD3): the intake-layer terms a signer needs
  // defined for §12 — the spec-layer terms (once planning has run) ride the admitted
  // `feature_spec` packet's own payload instead, read where §12 reads that packet.
  // `terms_error` names why intake's pass produced none; absent on older API responses.
  terms?: FeatureTerm[];
  terms_error?: string | null;
  // unit U24 (ADR 0212 §4, spec phase-b/73 VD4): who signed a §11/§12 ratify and against
  // which artifact version, keyed by section. Absent on older API responses.
  section_signatures?: Record<
    string,
    { artifact_kind: string; artifact_id: string; version: number | string; signed_by: string; signed_at: string }
  >;
}

// unit U15 (ADR 0195 §1): one row of the composed log, read-only — nothing here is a
// control. `origin` picks which of the three joined sources this entry came from;
// "notice" is a degraded-read notice, not a fourth source.
export interface FeatureBriefLogEntry {
  origin: "brief" | "learning" | "approval" | "notice";
  gate: string | null;
  text: string;
  at: string;
  resolved_by?: string | null;
}

// unit U21 (ADR 0208 §2): a risk named by Feature Planning's spec call or the hosted QE
// call, each required to name its `source` (an incident, a touched block or a spec
// section) — a risk with no source is dropped server-side, never shown.
export interface FeatureRisk {
  risk: string;
  why: string;
  source: string;
  // unit U46 (ADR 0240): the 1-based number of the spec's acceptance criterion that checks it.
  criterion?: number;
}

// unit U24 (ADR 0212 §4, spec phase-b/73 VD1/VD2): a term named by Product Understanding's
// intake pass or Feature Planning's spec call, each required to name its `source` — either
// the product §12 glossary it already appears in, or the literal "new to this product". A
// term with no source is dropped server-side, never shown.
export interface FeatureTerm {
  term: string;
  meaning: string;
  source: string;
}

// unit U15 (ADR 0194 §1): the shape drafted by the intake persona pass and appended by
// later gates. `touches` names keys the dispatch already computes — a join at render
// time, never a duplicate list.
export interface FeatureBrief {
  version: number;
  drafted_at: string;
  drafted_run_id: string | null;
  meaning: string;
  touches: {
    block_keys: string[];
    seam_keys: string[];
    repos: string[];
    note: string;
  };
  // spec phase-b/88 VD2: intake options are `{text, recommended}`; a legacy row holds strings.
  decisions_needed: { question: string; options?: (string | { text: string; recommended: boolean })[]; for?: "requester" | "product_manager"; persona?: string }[];
  sources: { arc42_section: string; version_read: number | null }[];
  // unit U21 (ADR 0208 §2 VD5): the hosted QE call's `test_coverage` append may carry
  // `risks` alongside its `text` — informational, never signed (ADR 0196).
  appends: { gate: string; text: string; appended_at: string; risks?: FeatureRisk[] }[];
}

// unit D15 (ADR 0104 §2, VD4): the closed work-kind vocabulary — mirrors
// `agent_monitoring/api/_helpers.py::WORK_KINDS`. `other` is a real, working value, not
// a validation failure.
export type WorkKind =
  | "feature"
  | "enhancement"
  | "bug"
  | "incident"
  | "security"
  | "tech_debt"
  | "hotfix"
  | "compliance"
  | "other";

// unit D8 (ADR 0094 §3): the per-repo hand-off, cut ONCE at level-1 approval and stored
// verbatim. `section_05_version` records which `baseline_sections` version of "05" it was
// derived from; `document` is returned unchanged on every read.
export interface DossierHandoff {
  id: string;
  tenant_id: string;
  dossier_id: string;
  repo_connection_id: string;
  section_05_version: number;
  created_at: string;
  document: {
    feature_description: string | null;
    note: string | null;
    section_05_version: number;
    slice: { blocks: Array<Record<string, unknown> & { block_key: string; name?: string; paths?: string[] }> };
    seam_contracts: Array<
      Record<string, unknown> & {
        seam_key: string;
        identifier?: string;
        owner_persona?: string | null;
        consumers_state?: "known" | "unknown";
        consumers_message?: string | null;
      }
    >;
    unknown_consumer_seams: string[];
  };
}

// unit D10 (ADR 0099 §4, ADR 0039): the derived yellow label. `yellow` is true when
// `reasons` is non-empty; each reason names the packet type, the persona who owes it, and
// which of the three conditions fired. It is shown, never enforced.
export interface YellowReason {
  packet_type: string;
  persona: string | null;
  condition: "absent" | "unsigned" | "shape_review_thin_or_missing" | "unreviewed_upload";
}
export interface YellowResult {
  yellow: boolean;
  reasons: YellowReason[];
}

// unit D10 (ADR 0099 §4, spec phase-d/19 `tasks/03` Step 4): one required packet type for a
// dossier — its declared shape, the persona who owes it, that persona's assignee, and the
// current packet (or null). Until `tasks/06`, the required set is the full six types.
export interface RequiredPacket {
  type: string;
  shape: Record<string, unknown>;
  owing_persona: string;
  assignee: string | null;
  packet: Packet | null;
}
export interface RequiredPacketsResponse {
  dossier_id: string;
  // unit D13 (ADR 0103 §1): the ratified-set state — `no_ratified_set` and
  // `empty_ratified_set` both carry an empty `entries`, but mean opposite things.
  required_set_state: "no_ratified_set" | "empty_ratified_set" | "ratified";
  required_set_source: string;
  ratified_personas: string[] | null;
  required_types: string[];
  entries: RequiredPacket[];
  yellow: YellowResult;
}

// unit D8 (ADR 0094 §1): the level-1 dispatch, computed by a pure join over the roster and
// carried in the gate's `patch_data.dispatch`. Over-inclusive by design — level 2 filters.
export interface Level1Dispatch {
  over_inclusive: boolean;
  note: string;
  blocks: Array<{ block_key: string; name: string | null; describing_section: string | null; owner_persona: string | null }>;
  seams: Array<{
    seam_key: string;
    identifier: string | null;
    owner_persona: string | null;
    describing_section: string | null;
    consumers_state: "known" | "unknown";
    consumers_message: string | null;
  }>;
  sections: Array<{ arc42_section: string; accountable_persona: string | null }>;
  // already in the payload (`level_1.py::_realization_public`); the card names which touched blocks a
  // repo realizes (spec phase-b/90 VD6). Absent on an older gate.
  realizations?: Array<{ repo_connection_id: string; block_key: string }>;
  repos: string[];
  unknown_consumer_seams: string[];
  // unit D10 (ADR 0100 §3): the computed required-persona set the architect ratifies at
  // this gate. Absent on older gates.
  required_personas?: {
    proposed: RequiredPersonaEntry[];
    over_inclusive: boolean;
    over_inclusive_note: string | null;
    // spec phase-b/54 (ADR 0182 §3): why the persona suggestion pass produced nothing.
    suggestion_error?: string | null;
    previously_ratified: string[] | null;
  };
  // unit D15 (ADR 0104 §3/§5, spec phase-d/23 `tasks/03` step 7): the write-up IS the
  // level-1 approval — the requester's own text, kind and identity, carried alongside
  // the persona set above. Absent on a pre-D15 dossier.
  request_text?: string | null;
  work_kind?: WorkKind | null;
  requested_by?: string | null;
}

// spec phase-b/90 (ADR 0241): the level-1 gate's `patch_data` — the join's `dispatch` plus, once the
// `open-dossier` job has a brief, the brief's repos matched to connection ids and the names that matched
// none. Both keys are absent on an older gate or while the brief is still being computed.
export interface Level1GatePayload {
  dispatch: Level1Dispatch;
  brief_repos?: string[];
  brief_repos_unmatched?: string[];
}

// unit D10 (ADR 0100 §3): one proposed persona with its one-line reason.
export interface RequiredPersonaEntry {
  persona: string;
  reason: string;
  confidence_note?: string;
}
export interface RequiredPersonas {
  proposed: RequiredPersonaEntry[];
  over_inclusive: boolean;
  over_inclusive_note: string | null;
  ratified: string[] | null;
  ratified_at?: string | null;
  history?: Array<{ ratified: string[]; superseded_at: string; superseded_by_approval: string }>;
}

// unit D10 (ADR 0099 §1): one typed hand-off between agents. `producer` is the
// three-valued provenance triple; only a human `sign` moves `status` to `signed`.
export interface Packet {
  id: string;
  tenant_id: string;
  type: string;
  version: number;
  producer: "agent" | "customer_upload" | "absent";
  produced_by: string | null;
  signed_by: string | null;
  signed_at: string | null;
  signed_against: number | null;
  subject_type: string;
  subject_id: string;
  repo_connection_ids: string[];
  payload_json: Record<string, unknown>;
  supersedes: string | null;
  status: "draft" | "signed" | "superseded" | "withdrawn";
  created_at: string;
}

// unit D8 (ADR 0094 §2): one (block｜seam｜section) a dossier touches. `predicted` rows
// are written by the level-1 gate, `actual` rows at close; neither overwrites the other
// — the benchmark is exactly the comparison between them.
export interface DossierTouch {
  id: string;
  tenant_id: string;
  dossier_id: string;
  target_type: "block" | "seam" | "section";
  target_key: string;
  kind: "predicted" | "actual";
  source: string | null;
  created_at: string;
}

export interface Recommendation {
  id: string;
  approval_id: string;
  tenant_id: string;
  author_user_id: string;
  author_email: string | null;
  body: string;
  created_at: string;
}

export interface AutoDelegation {
  enabled_by: string;
  enabled_at: string;
  model_ref: string | null;
}

// The `patch_data` payload the auto-persona-decision job writes onto an auto-resolved
// gate (phase-b/17, ADR 0053 §5). `patch_data` is a JSON string — parse where used.
export interface AutoDecisionPayload {
  auto: true;
  enabled_by: string;
  model: string;
  verdict: "approve" | "reject";
  rationale: string;
  recommended_at: string;
}

export interface ApiToken {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
}

export interface MintedApiToken extends ApiToken {
  token: string;
}

export interface NotificationPreference {
  user_id: string;
  org_id: string;
  event_type: string;
  channel: string;
  frequency: string;
  created_at: string;
}

// Phase 4 spec 03 task 04 — the raw `schedules` row plus three fields the API computes
// server-side rather than the SPA re-deriving them: `next_fire_at` (same value
// SchedulerLoop itself acts on) and `last_job_status`/`last_run_id` (resolved from
// `last_job_id` so a scheduled run links through to the existing run-detail view).
export interface Schedule {
  schedule_id: string;
  tenant_id: string;
  name: string;
  cron: string;
  action: string;
  args_json: string;
  overlap_policy: string;
  timeout_seconds: number;
  enabled: boolean;
  last_fired_at: string | null;
  last_job_id: string | null;
  created_at: string;
  next_fire_at: string;
  last_job_status: string | null;
  last_run_id: string | null;
}

export interface AgentCard {
  name: string;
  skill_path: string | null;
  architecture_blocks_link: string | null;
  hitl_doc: string;
  hitl_rows: number[];
  provider: string;
  model: string | null;
  enabled: boolean;
}

export interface AgentDetail extends AgentCard {
  recent_runs: Run[];
}

// Reserved entity (phase-d/04 D3): the durable context a run leaves behind (spec 09).
// Placeholder shape only — no backing API route exists yet, so the fields beyond id/
// run_id/created_at are not named here until 09 defines them.
export interface Session {
  id: string;
  run_id: string;
  created_at: string;
}

// ---- unit R12 · customer-granted cloud access (spec phase-b/30, ADR 0078/0079/0080) ----
// One row per (org, cloud). Every field here is a **reference or an identifier** — under
// ADR 0078 no customer credential exists anywhere, which is why the whole row is safe to
// render. `audience` / `external_id` are NULL on Azure and only on Azure (VD6a): that leg
// federates through a managed identity in our own tenant on the fixed audience
// `api://AzureADTokenExchange`, so there is no minted value to show and a component that
// expects one will look broken.
// `checks` / `warnings` / `write_capable_roles` are the STORED validation evidence (unit
// R13, ADR 0081 §1) — the last outcome the customer's cloud actually answered, dated by
// `last_validated_at`. A `check_failed` grant keeps them from before the failed attempt
// (VD3): `last_check_attempted_at` moves on every attempt, `last_validated_at` only when
// there was real evidence to record. `validation_failure_class` stays `null` until
// `tasks/02` ships the classifier — this unit reserves the field, not the taxonomy.
// The pre-flight readiness answer (unit R14, ADR 0082 §2). `"unknown"` is the deliberate
// first-class *I don't know*; `null` is "not declared" (a grant made through the scripted
// API path, or before R14). Self-reported — the client never treats it as verified fact.
export type CloudGrantPreflight = "yes" | "no" | "unknown";

// The delegated-cloud-step wait state (unit R14, ADR 0082 §3). Derived from the grant row
// on the server, so the issuing admin sees it identically from any device. `null` until a
// link has been issued. Never carries the token or its `jti` — only who, when, opened-or-
// not, expiry, and whether the link is still live.
export interface CloudGrantDelegation {
  recipient: string | null;
  issued_by: string | null;
  issued_at: string | null;
  expires_at: string | null;
  opened_at: string | null;
  revoked_at: string | null;
  active: boolean;
}

// POST .../cloud-grants/{cloud}/delegation response — the freshly-minted link plus the
// wait state it produced. The link is copied and sent by the admin; it is never mailed.
export interface CloudGrantDelegationIssued {
  cloud: string;
  link: string;
  expires_in_seconds: number;
  delegation: CloudGrantDelegation | null;
}

export interface CloudGrant {
  cloud: string;
  audience: string | null;
  external_id: string | null;
  feature_scopes: string[];
  preflight_can_create_identity: CloudGrantPreflight | null;
  aws_role_arn: string | null;
  // unit R16, ADR 0087 §1: the AWS-only region list this grant reads from. `[]` when
  // unconfigured — the blocked state (VD2), never a substituted default.
  aws_regions: string[];
  // ADR 0084 §1: the per-grant CloudFormation stack name, derived server-side so the
  // revocation command names the stack that actually exists. `null` for a non-AWS grant
  // and for a pre-`external_id` one, whose deployed stack we cannot name. Never rebuilt
  // here from the base string — that is the drift ADR 0084 makes an ADR-level decision.
  aws_stack_name: string | null;
  gcp_workload_identity_provider: string | null;
  gcp_service_account_email: string | null;
  azure_tenant_id: string | null;
  azure_consent_status: string | null;
  azure_subscription_id: string | null;
  azure_resource_group: string | null;
  azure_log_analytics_workspace_id: string | null;
  // unit R17 tasks/03 (ADR 0090 §3): the exact `az role assignment delete` commands for
  // THIS org's own access — the primary revocation action, derived server-side so the
  // panel never rebuilds them from a base string here (same convention as
  // `aws_stack_name`). `[]` for a non-Azure grant, or one with no resolvable scope yet.
  azure_role_removal_commands: string[];
  status: "pending" | "active" | "invalid" | "check_failed" | "revoked";
  last_validated_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
  updated_by: string | null;
  checks: CloudGrantCheck[];
  warnings: string[];
  write_capable_roles: string[];
  validation_failure_class: string | null;
  // unit R14 tasks/03, ADR 0081 §5: `true` only when `validation_failure_class` is
  // `permission_denied` — the server-side `is_evidence_of_least_privilege`, exposed so the
  // evidence panel never re-derives "is this denial proof of a boundary?" in the client.
  // A `service_disabled` denial is `false` here (it is byte-identical on an over-privileged
  // account and proves nothing).
  validation_denial_is_evidence: boolean;
  validation_raw_error: string | null;
  validated_by: string | null;
  last_check_attempted_at: string | null;
  // unit R14, ADR 0082 §3 — the delegated-cloud-step wait state, or null if no link was
  // ever issued for this grant. Row-derived server-side; never carries the token.
  delegation: CloudGrantDelegation | null;
  // unit R17 tasks/03 (VD5, ADR 0090 §3): `true` only for an `active` Azure grant with at
  // least one OTHER org holding an `active` grant against the same `azure_tenant_id`.
  // `false` for every other cloud/status. A boolean only: never the count, never the
  // other org's id or name.
  other_orgs_share_tenant: boolean;
}

// The artifact the admin runs in their OWN console. Three shapes, one per cloud — they do
// not share a component, because they do not share a flow: AWS uploads a file, GCP runs a
// script, and Azure runs a shell block with no browser step at all (there is no working
// consent URL for a permission-free app — VD11).
// unit R13 tasks/03 / ADR 0084 §3: the CloudFormation quick-create link. The template is
// served at a short-lived signed URL (no audience in it — that is the isolation control,
// and it stays in the body); `console_url` opens CloudFormation with it pre-loaded.
// Download-and-upload stays the primary path — this is additive, never a replacement.
export interface CloudGrantQuickCreate {
  console_url: string;
  template_url: string;
  stack_name: string;
  expires_in_seconds: number;
}

export interface CloudGrantTemplate {
  cloud: string;
  format: string;
  filename: string;
  // aws — the CloudFormation template document, as an object
  template?: Record<string, unknown>;
  quick_create?: CloudGrantQuickCreate;
  // unit R17 (ADR 0090 §1): present only on the `account_state=existing` branch — the
  // role-only stack has no quick-create link, so these two commands are what the admin
  // runs by hand to find and extend the account's existing OIDC provider.
  add_client_id_command?: string;
  list_providers_command?: string;
  // gcp
  gcloud?: string;
  terraform?: string;
  apis?: string[];
  attribute_condition?: string;
  // azure
  commands?: string;
  // NOTE: the Azure template response also carries an admin-consent URL key. It is
  // deliberately NOT declared here and must never reach a screen — unit R14 / ADR 0082 §6
  // / spec Review Note 2: `/adminconsent` returns AADSTS1003031 for an app that requests
  // no API permissions, and our application requests none. That link is impossible, not
  // missing, so the client never names it.
  app_client_id?: string;
  assignments?: { role: string; scope?: string | null }[];
  roles?: string[];
  instructions: string[];
}

// One line of the validate report. THREE states, never two (AWS field record F6):
// `checked: false` is "not verifiable from here, and no role was widened to make it
// verifiable" — the *expected* answer on a correctly least-privileged grant. Rendering it
// green overstates what was checked; rendering it red sends an admin to fix a non-problem.
export interface CloudGrantCheck {
  check: string;
  ok: boolean | null;
  checked: boolean;
  detail: string;
  // unit R13 tasks/02, ADR 0081 §3: the deterministic connector failure class for a
  // FAILING check, and (only for `service_disabled`) the exact one-line fix. Both are
  // absent on a passing or `checked: false` entry, and on evidence stored before the
  // taxonomy shipped — hence optional.
  failure_class?: string | null;
  remediation?: string | null;
  // unit R14 tasks/03, ADR 0081 §5: server-derived — `true` only for a FAILING check whose
  // class is `permission_denied`. The evidence panel renders such a denial as a verified
  // boundary; every other denial (a `service_disabled`, an unclassified one) is `false`
  // here and is shown as inconclusive, in those words. Absent on evidence stored before
  // this shipped — treated as `false`.
  denial_is_evidence?: boolean;
  // unit R16 tasks/03, ADR 0087 §3: the AWS region this `read:<scope>` probe ran in. Only
  // the per-scope read checks carry it — the exchange, trust-policy and least-privilege
  // checks are properties of the role, not a region, and stay single (spec Review Note 3).
  // Absent for GCP/Azure and for any check before this shipped; the panel groups the AWS
  // check list by it when present, and renders a flat list when it is not.
  region?: string | null;
}

// unit R15 tasks/01, ADR 0083: T1 Guide. A typed result the surface renders — the model
// fills only `explanation` and (with no knowledge-base match) `command`; every other field
// is deterministic. `steps` is a per-class list authored by the backend, never the model,
// and there is no raw-model-text field here on purpose (VD11). Present on a validate
// response only for a non-`active` outcome; not persisted, so it is gone on the next page
// load (the classified evidence on the grant row is what persists — R13).
export interface CloudRemediationGuide {
  failure_class: string;
  explanation: string;
  command: string | null;
  retry_offered: boolean;
  provenance: "knowledge_base" | "model_proposal" | "unavailable";
  unrecognised: boolean;
  steps: string[];
}

// unit R15 tasks/03 — T2 re-render. The corrected artifact always comes from the same
// renderer that produced the one the customer ran (never model text — Review Note 3); the
// diff and message are shown, but nothing in the customer's cloud has changed yet (Step 3).
export interface CloudRendererCorrection {
  corrected_artifact: string | null;
  diff: string | null;
  message: string | null;
}

// unit R15 tasks/03 — T3 escalation. Ops-facing only: the sre_ops approver acts on it from
// the Approvals inbox (a `pr_review` row), not from this panel — present here only so a
// customer whose failure triggered one sees that it is being looked into.
export interface CloudRemediationEscalation {
  status: "escalated" | "already_open" | "rate_limited" | "pr_open_failed";
  pr_url?: string | null;
}

export interface CloudGrantValidation {
  cloud: string;
  status: "pending" | "active" | "invalid" | "check_failed" | "revoked";
  checks: CloudGrantCheck[];
  warnings: string[];
  last_error: string | null;
  // unit R15: the T1 Guide for this failure, or null (an `active`/`check_failed` outcome,
  // or the pass failed open with nothing to add).
  remediation?: CloudRemediationGuide | null;
  // unit R15 tasks/03: null unless T2/T3 triggered for this outcome.
  t2?: CloudRendererCorrection | null;
  t3?: CloudRemediationEscalation | null;
  // The one top-level connector failure class (unit R13, ADR 0081 §3). `null` on a clean
  // `active` grant; `"over_privileged"` when a grant activated but grants more than asked;
  // otherwise the class of the decisive failure. The UI keys its message on this, never on
  // `last_error` prose. The stored copy on the grant row is `validation_failure_class`.
  failure_class: string | null;
  // Azure only, and only when present: the validator repeats the write-capable roles in
  // their own field precisely so the UI can find them without parsing prose (VD5(d)).
  write_capable_roles?: string[];
  grant: CloudGrant;
}

export interface CloudGrantDeletion {
  ok: boolean;
  cloud: string;
  revocation_required: boolean;
  message: string;
  // unit R17 tasks/03 (VD5) — Azure only. Read AFTER the row was already deleted, so the
  // panel's pre-delete warning (from `grant.other_orgs_share_tenant`) is what a customer
  // actually sees before the irreversible click; this is a receipt, not the warning.
  other_orgs_share_tenant?: boolean;
}

// unit S7 (ADR 0113, spec phase-b/37 `tasks/02`) — the `cloud_change` gate's stored
// `patch_data`, exactly as `POST /api/cloud-proposals` writes it
// (`agent_monitoring/api/_app.py::api_ingest_cloud_proposal`) and
// `POST /api/cloud-proposals/{id}/verification` later merges `verification` into
// (`agent_core/cloud_ops/verify.py::CheckResult.to_dict`). `proposal` is
// `ChangeProposal.to_dict()` (`agent_core/cloud_ops/proposal.py`) — rendered as stored,
// never re-derived (VD5/VD11).
export interface CloudChangeCommand {
  cloud: string;
  argv: string[];
  purpose: string;
}
export interface CloudChangeExpectedCheck {
  argv: string[];
  expect: string;
}
export interface CloudChangeProposal {
  summary: string;
  rationale: string;
  risk: string;
  risk_level: "low" | "medium" | "high";
  commands: CloudChangeCommand[];
  expected_check: CloudChangeExpectedCheck[];
  iac_patch: string | null;
  rollback: string;
  kind: string;
}
export interface CloudChangeVerificationCheck {
  argv: string[];
  expect: string;
  status: "pass" | "fail" | "unverified";
  observed: string | null;
}
export interface CloudChangeVerification {
  ok: boolean;
  checks: CloudChangeVerificationCheck[];
}
export interface CloudChangePayload {
  summary: string;
  proposal: CloudChangeProposal;
  pr_url: string | null;
  assignee_is_substitute: boolean;
  verification?: CloudChangeVerification;
}

// unit D17 Stage A (ADR 0110) — the evidence ATTACHED to a `ui_review` approval's
// `patch_data`, beside (never instead of) `matched_paths`. Derived in the execution
// runtime from the diff `cmd_build` already holds (ADR 0110 §1), best-effort: when
// `capture_failed` is true the gate still opened and the card says so (§3). A row written
// before this shipped simply has no `ui_evidence` key, and the card falls back to paths.
export interface UiReviewEvidence {
  capture_failed: boolean;
  capture_error?: string;
  screens?: Array<{ screen: string; paths: string[] }>;
  text_changes?: Array<{ before: string | null; after: string | null }>;
  text_changes_truncated?: boolean;
  changed_file_count?: number;
}
