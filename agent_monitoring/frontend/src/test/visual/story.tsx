// Visual-regression harness (unit A6). NOT part of the vitest suite and not shipped: it
// exists so a screenshot diff can render the real Approvals page and a real
// DecisionActions against fixed data, in both themes, with no server.
//
// `window.fetch` is replaced before the app mounts — api.ts funnels every call through a
// single request(), so matching on the URL is enough.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { IdentityContext, type OrgIdentity } from "../../identity";
import { ToastProvider } from "../../components/Toast";
import { Route, Routes } from "react-router-dom";
import Approvals from "../../pages/Approvals";
import DossierPage from "../../pages/Dossier";
import DecisionActions from "../../components/DecisionActions";
import AppShell from "../../components/AppShell";
import Home from "../../pages/Home";
import Activity from "../../pages/Activity";
import RunDetail from "../../pages/RunDetail";
import Product from "../../pages/Product";
import VisionSections from "../../pages/VisionSections";
import Agents, { AgentDetailPage } from "../../pages/Agents";
import Sessions from "../../pages/Sessions";
import SessionDetail from "../../pages/SessionDetail";
import Help from "../../pages/Help";
import Settings from "../../pages/Settings";
import { productResponse } from "./productFixtures";
import { REPOS_STAGE, settingsResponse } from "./settingsFixtures";
import type { Approval } from "../../types";
import "../../styles.css";

// `&role=member` renders every screen as a member, to see gated controls hidden or disabled.
const ROLE = new URLSearchParams(location.search).get("role") === "member" ? "member" : "admin";
const ME = {
  user_id: "user-1",
  org_id: "org-1",
  role: ROLE,
  orgs: [{ id: "org-1", name: "Acme", role: ROLE }],
} as OrgIdentity;

const base = {
  org_id: "org-1",
  status: "pending",
  created_at: "2026-09-01T10:00:00Z",
  resolved_at: null,
  resolved_by: null,
  decision: null,
  assigned_to: "user-1",
  patch_data: null,
  pr_url: null,
};

const APPROVALS: Approval[] = [
  // Chip: each of the three age bands, so a pill change shows up.
  // The card from the 2026-09-18 redesign review (ADR 0162): a section sign-off on the
  // current version, then the same request after the section moved on.
  { ...base, id: "s1", run_id: null, type: "section_ratification", persona: "domain_expert", age_days: 0,
    patch_data: JSON.stringify({ arc42_section: "01", target_version: 2 }) },
  { ...base, id: "s2", run_id: null, type: "section_ratification", persona: "domain_expert", age_days: 0,
    patch_data: JSON.stringify({ arc42_section: "03", target_version: 1 }) },
  { ...base, id: "a1", run_id: "11111111-aaaa", type: "feature_build_pr", persona: "product_owner", age_days: 1,
    pr_url: "https://example.invalid/pr/1" },
  { ...base, id: "a2", run_id: "22222222-bbbb", type: "code_correction_patch", persona: "engineer", age_days: 4,
    patch_data: JSON.stringify({ explanation: "Null check on the resolver.",
      patch: "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1,3 +1,3 @@\n context\n-  return v\n+  return v or None\n context\ndiff --git a/y.py b/y.py\n--- a/y.py\n+++ b/y.py\n@@ -1,2 +1,2 @@\n-  old = 1\n+  new = 2\n" }) },
  { ...base, id: "a3", run_id: "33333333-cccc", type: "seam_change", persona: "architect", age_days: 9,
    patch_data: JSON.stringify({ seam_key: "cloud_credentials", breaks_existing_callers: true, consumers_state: "unknown",
      consumers: [{ consumer_block_key: "infra_audit", evidence: "static_call" }], proposed_change: { adds: ["scope"] },
      notified_connections: ["repo-a"], notification_incomplete: true }) },
  // Field + Disclosure live inside DecisionActions on every unresolved card.
  { ...base, id: "a4", run_id: "44444444-dddd", type: "feature_spec_build", persona: "product_owner", age_days: 2,
    patch_data: JSON.stringify({ request_summary: "Add a digest.", repo_root: "/srv/repo",
      plain_summary: "Adds a nightly digest that summarises each day's sessions for the team, sent at 07:00 in each person's timezone.",
      spec_markdown: "# Plan\n\n## Steps\n\n- Step one\n- Step two\n\n## Glossary\n\n| Term | Meaning |\n| --- | --- |\n| Digest | A per-session summary |\n| Baseline | The stored current state |\n",
      task_file_content: "1. do the thing" }) },
  { ...base, id: "a5", run_id: "55555555-eeee", type: "planning_question", persona: "product_owner", age_days: 3,
    assigned_to: null,
    patch_data: JSON.stringify({ round: 2, questions: [
      { question: "Which timezone should the digest use?",
        options: [{ text: "Each person's own timezone", recommended: true }, { text: "The org's timezone", recommended: false }] },
      { question: "Should an empty day still send a digest?" },
    ] }) },
  { ...base, id: "a6", run_id: "66666666-ffff", type: "ui_review", persona: "ux_designer", age_days: 6,
    patch_data: JSON.stringify({ matched_paths: ["src/pages/Approvals.tsx"],
      ui_evidence: { screens: [{ screen: "Inbox", paths: ["src/pages/Approvals.tsx"] }],
        text_changes: [{ before: "Deny", after: "Send back" }] } }) },
  { ...base, id: "a7", run_id: "77777777-0000", type: "section_ratification", persona: "architect", age_days: 8,
    stale: true, section_snapshot_version: 3, stale_against_version: 5,
    patch_data: JSON.stringify({ audit_report_narrative: "Error rate steady at 0.2%." }) },
  // Resolved + urgency-raised: the two branches that hide DecisionActions / the urgency row.
  { ...base, id: "a8", run_id: "88888888-1111", type: "feature_build_pr", persona: "engineer", age_days: 12,
    status: "approved", resolved_at: "2026-09-02T10:00:00Z", resolved_by: "Dana", decision: "approve" },
  { ...base, id: "a9", run_id: "99999999-2222", type: "drift_check", persona: "architect", age_days: 5,
    urgency_raised_by: "Dana", urgency_reason: "Blocks the release.", urgency_raised_at: "2026-09-02T10:00:00Z",
    patch_data: JSON.stringify({ predicted: [{ target_type: "block", target_key: "api" }], actual: [], classification: "benign" }) },
  // unit S7 tasks/02 (ADR 0113 VD5): two commands, an iac_patch, a recorded verification —
  // pending, so it also shows the recommendations add form.
  { ...base, id: "a10", run_id: "aaaaaaaa-3333", type: "cloud_change", persona: "sre_ops", age_days: 2,
    patch_data: JSON.stringify({
      summary: "Widen the nightly job's timeout",
      proposal: {
        summary: "Widen the nightly job's timeout",
        rationale: "The digest job now processes more sessions than the current 10m timeout allows.",
        risk: "Low — a config value on one scheduled job.",
        risk_level: "low",
        commands: [
          { cloud: "az", argv: ["az", "functionapp", "config", "appsettings", "set", "--name", "digest-job"], purpose: "Raise the timeout to 20m" },
          { cloud: "az", argv: ["az", "functionapp", "restart", "--name", "digest-job"], purpose: "Apply the new setting" },
        ],
        expected_check: [{ argv: ["az", "functionapp", "config", "appsettings", "list"], expect: "timeout=20m" }],
        iac_patch: "diff --git a/infra/digest-job.bicep b/infra/digest-job.bicep\n--- a/infra/digest-job.bicep\n+++ b/infra/digest-job.bicep\n@@ -4,3 +4,3 @@\n context\n-  timeout: '10m'\n+  timeout: '20m'\n context\n",
        rollback: "Set the timeout back to 10m and restart.",
        kind: "cloud_change",
      },
      pr_url: null,
      assignee_is_substitute: true,
      verification: { ok: false, checks: [{ argv: ["az", "functionapp", "config", "appsettings", "list"], expect: "timeout=20m", status: "fail", observed: "timeout=10m" }] },
    }) },
  { ...base, id: "a11", run_id: "bbbbbbbb-4444", type: "security_review", persona: "security_compliance", age_days: 1 },
] as unknown as Approval[];

// `?view=dossier`: one Feature page mid-flight — the scope is waiting on the viewer, one
// section is theirs to sign, the spec exists and one document is unsigned.
const DOSSIER = {
  id: "d1", tenant_id: "org-1", product_id: "prod-1", pr_url: null, status: "open", primary_run_id: null,
  opened_at: "2026-09-16T09:00:00Z", closed_at: null, work_kind: "feature",
  request_text: "Send each team a nightly digest of the day's sessions\n\nDispatchers asked for a morning summary.",
  requested_by: "sam@example.invalid",
  sections: { "01": "unstarted", "03": "pending_review", "12": "pending_review", "11": "unstarted", "10": "waiting_for_build" },
  claims: { product_manager: "user-1", domain_expert: "user-1", business_stakeholder: "user-2" },
  auto_delegations: { qa_test_owner: { persona: "qa_test_owner", enabled_by: "user-1", enabled_at: "2026-09-16T10:00:00Z" } },
  recommendations: {},
  approvals: [
    { ...base, id: "g1", run_id: null, type: "feature_spec", persona: "product_manager", assigned_to: "user-1" },
    { ...base, id: "g2", run_id: null, type: "security_review", persona: "security_compliance", assigned_to: "user-2" },
    // spec phase-b/97 fixture: one gate with three questions (diagram, wide diagram, no diagram) …
    { ...base, id: "q1", run_id: null, type: "planning_question", persona: "product_manager", assigned_to: "user-1",
      patch_data: JSON.stringify({ round: 1, stage: "plan", questions: [
        { question: "When should the digest go out?", options: [
          { text: "Every morning at 07:00 in each person's timezone. Best for dispatchers.", recommended: true,
            flow: "┌─ New digest job ───────────┐\n│  collects sessions   ◀ new │\n└────────────┬───────────────┘\n             ▼\n      email to each team", users: "Dispatchers read it before the first shift.", trade_off: "One job per timezone to run." },
          { text: "Once a day at 07:00 UTC for everyone.", recommended: false,
            flow: "Scheduler ──▶ Digest job ──▶ Email\n  (07:00 UTC)    ◀ one run", users: "Everyone, at the same moment.", trade_off: "Late for some timezones." },
          { text: "Weekly on Monday.", recommended: false,
            flow: "Scheduler ──▶ Weekly job ──▶ Email", users: "Managers.", trade_off: "Too late to act on." },
          { text: "Only when a team asks for it.", recommended: false,
            flow: "Button ──▶ Digest job ──▶ Email\n<b>x</b> literal text", users: "Team leads.", trade_off: "Nobody remembers to ask." },
        ] },
        { question: "Where does a long path through the system go?", options: [
          { text: "Through the queue, then the worker, then the mailer, then the audit log.", recommended: false,
            flow: "Web app ──▶ Queue ──▶ Worker ──▶ Mailer ──▶ Audit log ──▶ Archive ──▶ Report builder ──▶ Dashboard" },
          { text: "Straight from the web app.", recommended: false, flow: "Web app ──▶ Mailer" },
        ] },
        { question: "Anything else we should know before planning?", options: [
          { text: "No, go ahead.", recommended: false }, { text: "Ask me again after the first draft.", recommended: false },
        ] },
      ] }) },
    // … and one gate assigned to someone else (read-only for the viewer).
    { ...base, id: "q2", run_id: null, type: "planning_question", persona: "domain_expert", assigned_to: "user-2",
      patch_data: JSON.stringify({ round: 1, stage: "plan", questions: [
        { question: "Which teams are in scope?", options: [
          { text: "All teams.", recommended: true, flow: "All teams ──▶ Digest" }, { text: "Pilot teams only.", recommended: false, flow: "Pilot ──▶ Digest" },
        ] },
      ] }) },
  ],
  level_1: { ...base, id: "l1", run_id: null, type: "level_1_decision", persona: "product_manager", assigned_to: "user-1",
    patch_data: JSON.stringify({ dispatch: {
      over_inclusive: true, note: "A wide first pass; each repository narrows it.",
      blocks: [{ block_key: "session_digest", name: "Session digest", describing_section: "05", owner_persona: "tech_lead" },
        { block_key: "notifications", name: null, describing_section: "05", owner_persona: "tech_lead" }],
      seams: [{ seam_key: "email_sender", identifier: "send_mail()", owner_persona: "architect", describing_section: "05",
        consumers_state: "unknown", consumers_message: "Could not confirm every caller" }],
      sections: [{ arc42_section: "03", accountable_persona: "product_manager" }, { arc42_section: "11", accountable_persona: "tech_lead" }],
      repos: ["acme-api", "acme-web"],
      unknown_consumer_seams: ["email_sender"],
      required_personas: { over_inclusive: true, over_inclusive_note: "Remove anyone this feature doesn't need.", previously_ratified: null,
        proposed: [{ persona: "business_stakeholder", reason: "It changes what customers receive." },
          { persona: "qa_test_owner", reason: "New scheduled job." }, { persona: "security_compliance", reason: "Sends email." }] },
    } }) },
  handoffs: [],
  required_personas: null,
  yellow: { yellow: true, reasons: [
    { packet_type: "test_plan", persona: "qa_test_owner", condition: "unsigned" },
    { packet_type: "deployment_view", persona: "sre_ops", condition: "absent" },
  ] },
  feature_score: { dossier_id: "d1", version: 1, reach: null, reach_source: null, impact: 2, impact_source: "derived",
    confidence: 0.8, confidence_source: "derived", effort: 3, effort_source: "human", rice: null, created_by: "agent" },
  risk_score: { blast_radius: 4, severity_score: 2, severity_label: "moderate", keystones_touched: [], confidence_notes: [] },
};

const PACKETS = [
  { id: "p1", tenant_id: "org-1", type: "feature_spec", version: 2, producer: "agent", produced_by: "feature_planning",
    signed_by: null, signed_at: null, signed_against: null, subject_type: "dossier", subject_id: "d1", repo_connection_ids: [],
    supersedes: null, status: "draft", created_at: "2026-09-17T09:00:00Z",
    payload_json: { plain_summary: "A nightly job collects the day's sessions per team and emails one summary at 07:00 local time.",
      summary: "Nightly session digest",
      spec_markdown: "## Behaviour\n\n- Runs at 07:00 in each person's timezone\n- Skips a team with no sessions\n\n## Out of scope\n\nSlack delivery.",
      acceptance_criteria: ["A team with sessions gets exactly one email", "A team with none gets nothing"],
      alternatives_considered: [{ alternative: "Weekly digest", why_not: "Too late to act on" }] } },
  { id: "p2", tenant_id: "org-1", type: "test_plan", version: 1, producer: "customer_upload", produced_by: null,
    signed_by: null, signed_at: null, signed_against: null, subject_type: "dossier", subject_id: "d1", repo_connection_ids: [],
    supersedes: null, status: "draft", created_at: "2026-09-17T10:00:00Z",
    payload_json: { cases: [{ name: "empty day", expect: "no email" }, { name: "two teams", expect: "two emails" }],
      coverage_notes: "Timezone edge cases are manual.", shape_review: { verdict: "thin", fields: ["coverage_notes"] } } },
  { id: "p3", tenant_id: "org-1", type: "ux_intent", version: 1, producer: "absent", produced_by: null,
    signed_by: "Dana Reed", signed_at: null, signed_against: null, subject_type: "dossier", subject_id: "d1", repo_connection_ids: [],
    supersedes: null, status: "signed", created_at: "2026-09-17T10:00:00Z", payload_json: { reason: "No screen changes." } },
];

const REQUIRED = { dossier_id: "d1", required_set_state: "no_ratified_set", required_set_source: "proposed", ratified_personas: null,
  required_types: ["deployment_view"], yellow: DOSSIER.yellow,
  entries: [{ type: "deployment_view", shape: {}, owing_persona: "sre_ops", assignee: null, packet: null }] };

// unit S7 tasks/02: at least one pending and one resolved card show a recommendation —
// keyed by approval id so both `a1` (pending) and `a8` (resolved) render distinctly.
const RECOMMENDATIONS: Record<string, unknown[]> = {
  a1: [{ id: "r1", approval_id: "a1", author_user_id: "user-1", author_email: "dana@example.invalid", body: "Double-check the rollback plan before merging.", created_at: "2026-09-01T11:00:00Z" }],
  a8: [{ id: "r2", approval_id: "a8", author_user_id: "user-1", author_email: "dana@example.invalid", body: "Nice catch on the null check.", created_at: "2026-09-02T09:00:00Z" }],
};

const SECTIONS: Record<string, unknown> = {
  "01": { id: "b1", arc42_section: "01", version: 2, status: "observed", produced_by: "understand_product",
    ratified_against_version: null, updated_at: "2026-09-18T02:00:00Z",
    text: "## What Acme is\n\nAcme is a scheduling service for field-service teams. Dispatchers plan the day's jobs, and technicians receive them on a mobile app.\n\n## Who it is for\n\n- **Dispatchers** in regional offices, who plan and re-plan routes\n- **Technicians** in the field, who work through a job list\n- **Customers**, who get arrival windows by SMS\n\n## Goals\n\n1. Cut the time from a customer's call to a booked slot to under two minutes.\n2. Keep technicians' idle time between jobs below 15%.\n3. Never double-book a technician.\n\n## Quality goals\n\n| Goal | Why it matters |\n| --- | --- |\n| Availability | Dispatch stops without it |\n| Accuracy of ETAs | Customers plan their day around them |\n" },
  "03": { id: "b3", arc42_section: "03", version: 3, status: "observed", produced_by: "understand_product",
    ratified_against_version: null, updated_at: "2026-09-18T05:00:00Z",
    text: "Acme talks to three outside systems: an SMS gateway, a maps provider for routing, and the customer's CRM." },
};

// `?view=home|activity|run` (session 3): one of each kind of work — queued with no run,
// running with two stages reached, waiting on the viewer, paused, and three finished
// outcomes. Times are relative to now so elapsed times read sensibly.
const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();
const ACTIVITY = [
  { id: "j1", kind: "job", unified_status: "queued", repo: "acme-web", action: "plan", actor: "sam@example.invalid",
    started_at: ago(1), run_id: null, job_id: "j1" },
  { id: "r2", kind: "run", unified_status: "running", repo: "acme-api", action: "impact", actor: "dana@example.invalid",
    started_at: ago(12), run_id: "run-running", job_id: "j2" },
  { id: "r3", kind: "run", unified_status: "waiting_on_human", repo: "acme-api", action: "correct", actor: "dana@example.invalid",
    started_at: ago(95), run_id: "run-waiting", job_id: "j3" },
  { id: "j4", kind: "job", unified_status: "paused", repo: "acme-web", action: "onboard-repo", actor: "bob@example.invalid",
    started_at: ago(240), run_id: null, job_id: "j4" },
  { id: "r5", kind: "run", unified_status: "succeeded", repo: "acme-api", action: "impact", actor: "dana@example.invalid",
    started_at: ago(30), run_id: "run-done", job_id: null },
  { id: "r6", kind: "run", unified_status: "failed", repo: "acme-web", action: "understand-product", actor: "sam@example.invalid",
    started_at: ago(50), run_id: "run-failed", job_id: null },
  { id: "r7", kind: "run", unified_status: "cancelled", repo: "acme-web", action: "build", actor: "bob@example.invalid",
    started_at: ago(60 * 26), run_id: "run-stopped", job_id: null },
  { id: "r8", kind: "run", unified_status: "rejected", repo: "acme-api", action: "correct", actor: "dana@example.invalid",
    started_at: ago(60 * 50), run_id: "run-sent-back", job_id: null },
];
const MINE = [
  { ...base, id: "m1", run_id: "run-waiting", type: "code_correction_patch", persona: "tech_lead", age_days: 0 },
  { ...base, id: "m2", run_id: null, type: "section_ratification", persona: "domain_expert", age_days: 9 },
  { ...base, id: "m3", run_id: "33333333-cccc", type: "seam_change", persona: "architect", age_days: 2,
    urgency_raised_by: "Dana", urgency_reason: "Blocks the release.", urgency_raised_at: "2026-09-17T10:00:00Z" },
];
const IMPACT_REPORT =
  "## Summary\n\nThe resolver change touches **two** callers in the billing API; nothing outside it moves.\n\n" +
  "## What it affects\n\n- `billing/resolve.py` — returns `None` instead of an empty string\n- `billing/invoice.py` — reads the resolver's result\n\n" +
  "## Risk\n\nLow. Both callers already handle `None`.\n";
const STAGES = (reached: number, total: number, failedAt?: number) =>
  ["Product Understanding", "Incident Learning", "Change Impact Analysis", "Code Correction"].slice(0, total).map((label, i) => ({
    name: label.toLowerCase().replace(/ /g, "_"), label,
    status: i < reached ? "reached" : i === failedAt ? "failed" : "skipped",
  }));
const RUN_CONTEXT: Record<string, unknown> = {
  "run-running": { context: { product_understanding: { summary: "…" } }, pipeline_stages: STAGES(2, 3) },
  "run-waiting": { context: { change_impact_report: IMPACT_REPORT }, pipeline_stages: STAGES(3, 4) },
  "run-done": { context: {
      change_impact_report: IMPACT_REPORT,
      product_understanding: { summary: "Billing API", modified_files: [] },
      past_incidents: [{ title: "Null invoice total", when: "2026-08-02" }],
      metadata: { produced_by: { change_impact_report: "change_impact", product_understanding: "product_understanding" } },
    }, pipeline_stages: STAGES(3, 3) },
  "run-failed": { context: null, pipeline_stages: [] },
};
const RUN = {
  run_id: "run-done", tenant_id: "org-1", repo: "acme-api", pr_number: 42, action: "impact", deployment_model: "hosted",
  status: "succeeded", started_at: ago(30), completed_at: ago(26), error: null, report_chars: 400, comment_action: null,
  initiated_by: "dana@example.invalid", cost_usd: 0.0412, input_tokens: 18234, output_tokens: 2210,
  prompt_hash: "9f2c1ab0e7d34c55a1b2",
};

window.fetch = (async (input: RequestInfo | URL) => {
  const url = String(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
  // `?view=product&stage=…` (session 4): the Product page's own fixtures win over the rest.
  const qs = new URLSearchParams(location.search);
  const respond = (body: unknown) => ({ ok: true, status: 200, statusText: "OK", json: async () => body }) as Response;
  // `?view=product&stage=repos` (session 5): the Repositories tab with a failed read and an
  // unfinished install.
  if (qs.get("view") === "product" && qs.get("stage") === "repos") {
    if (url.match(/\/orgs\/[^/]+\/repos$/)) return respond(REPOS_STAGE.repos);
    if (url.includes("/runtime-config")) return respond(REPOS_STAGE.runtime);
    if (url.includes("/repo-profile")) return respond({ body: "", version: null });
    const onb = url.match(/\/repos\/(c\d)\/onboarding$/);
    if (onb) return respond(REPOS_STAGE.checklist[onb[1] as "c1" | "c2"]);
  }
  // The palette (mounted by AppShell on every view) also reads /agents.
  if (["settings", "agents", "agent", "sessions", "session", "help"].includes(qs.get("view") ?? "") || /\/agents(\?|$)/.test(url)) {
    const settingsBody = settingsResponse(url, qs);
    if (settingsBody !== undefined) return respond(settingsBody);
  }
  if (qs.get("view") === "product" || qs.get("view") === "writeup-route") {
    const productBody = productResponse(url, qs.get("stage") ?? "done");
    if (productBody !== undefined) {
      return { ok: true, status: 200, statusText: "OK", json: async () => productBody } as Response;
    }
  }
  const recMatch = url.match(/\/approvals\/([^/]+)\/recommendations/);
  const sectionMatch = url.match(/\/baseline\/(\d\d)/);
  const runCtx = url.match(/\/runs\/([^/?]+)\/context/);
  const body = runCtx
    ? (RUN_CONTEXT[runCtx[1]] ?? { context: null, pipeline_stages: [] })
    : url.match(/\/runs\/[^/?]+$/)
    ? RUN
    : url.match(/\/orgs\/[^/]+\/repos$/)
    ? (new URLSearchParams(location.search).get("empty") ? [] : [{ id: "c1", repo: "acme-api" }, { id: "c2", repo: "acme-web" }])
    : url.includes("/activity")
    ? ACTIVITY
    : url.includes("assigned_to=me")
    ? MINE
    : url.includes("/required-packets")
    ? REQUIRED
    : url.includes("/packets?")
    ? PACKETS
    : url.match(/\/dossiers\/[^/?]+$/)
    ? DOSSIER
    : sectionMatch
    ? SECTIONS[sectionMatch[1]]
    : url.includes("/product-profile")
      ? { id: "prod-1", name: "Acme" }
      : url.match(/\/products\/[^/]+\/found$/)
        ? { candidates: [], incidents: [] }
        : url.match(/\/products\/[^/]+\/audit\/reports$/)
          ? []
          : url.endsWith("/stats")
        ? { pending_approvals: 12, total_cost_usd: 18.42 }
        : recMatch
    ? (RECOMMENDATIONS[recMatch[1]] ?? [])
    : url.includes("/members")
      ? [{ user_id: "user-1", display_name: "Dana Reed", email: "dana@example.invalid", role: "admin" },
         { user_id: "user-2", display_name: "Bob Builder", email: "bob@example.invalid", role: "member" }]
      : url.includes("/delta")
        ? { signed_version: 3, current_version: 5, prose_diff: "- old\n+ new", current_artifacts: [] }
        : url.includes("/approvals")
          ? APPROVALS
          : {};
  return { ok: true, status: 200, statusText: "OK", json: async () => body } as Response;
}) as typeof fetch;

// Theme is an explicit attribute, never `prefers-color-scheme`, so the screenshot is
// deterministic regardless of what the runner's OS reports.
const theme = new URLSearchParams(location.search).get("theme") ?? "light";
const view = new URLSearchParams(location.search).get("view");
document.documentElement.setAttribute("data-theme", theme);
// Nav re-applies the saved preference on mount, so the shell view needs it saved too.
localStorage.setItem("vyomgrid-theme-v2", theme);

// There is no server, so the live stream never connects: a no-op EventSource that never
// errors. Activity's badge then reads *Checking* and no polling starts.
window.EventSource = class {
  onmessage: unknown = null;
  onerror: unknown = null;
  close() {}
} as unknown as typeof EventSource;

const PAGE_ROUTES: Record<string, string> = {
  home: "/orgs/org-1/",
  activity: `/orgs/org-1/activity${new URLSearchParams(location.search).get("filtered") ? "?repo=acme-api&status=running" : ""}`,
  run: "/orgs/org-1/runs/run-done",
  // `&tab=` / `&step=` pass straight through to the page's own URL state.
  product: `/orgs/org-1/product${(() => {
    const qs = new URLSearchParams(location.search);
    const out = new URLSearchParams();
    for (const k of ["tab", "step", "github_install", "repo"]) if (qs.get(k)) out.set(k, qs.get(k)!);
    return out.toString() ? `?${out}` : "";
  })()}`,
  "writeup-route": "/orgs/org-1/repos/c1/vision-sections",
  // session 5: `&section=` picks the Settings page; no section opens bare `/settings`.
  settings: (() => {
    const qs = new URLSearchParams(location.search);
    const fwd = new URLSearchParams();
    for (const k of ["github_install", "repo"]) if (qs.get(k)) fwd.set(k, qs.get(k)!);
    return `/orgs/org-1/settings${qs.get("section") ? `/${qs.get("section")}` : ""}${fwd.toString() ? `?${fwd}` : ""}`;
  })(),
  agents: "/orgs/org-1/agents",
  agent: "/orgs/org-1/agents/change_impact",
  sessions: "/orgs/org-1/sessions",
  session: `/orgs/org-1/sessions/${new URLSearchParams(location.search).get("id") ?? "s1"}`,
  help: "/help/getting-started",
};

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MemoryRouter
      initialEntries={[view === "dossier" ? "/orgs/org-1/dossiers/d1" : (view && PAGE_ROUTES[view]) || "/orgs/org-1/approvals"]}
    >
      <IdentityContext.Provider value={ME}>
        <ToastProvider>
          {/* `?view=shell` renders the real sidebar around the Inbox, as the app does. */}
          {view && PAGE_ROUTES[view] ? (
            <AppShell>
                  <Routes>
                    <Route path="/orgs/:orgId" element={<Home />} />
                    <Route path="/orgs/:orgId/activity" element={<Activity />} />
                    <Route path="/orgs/:orgId/runs/:runId" element={<RunDetail />} />
                    <Route path="/orgs/:orgId/product" element={<Product />} />
                    <Route path="/orgs/:orgId/repos/:repoId/vision-sections" element={<VisionSections />} />
                    <Route path="/orgs/:orgId/settings" element={<Settings />} />
                    <Route path="/orgs/:orgId/settings/:section" element={<Settings />} />
                    <Route path="/orgs/:orgId/agents" element={<Agents />} />
                    <Route path="/orgs/:orgId/agents/:name" element={<AgentDetailPage />} />
                    <Route path="/orgs/:orgId/sessions" element={<Sessions />} />
                    <Route path="/orgs/:orgId/sessions/:sessionId" element={<SessionDetail />} />
                    <Route path="/help/:slug" element={<Help />} />
                  </Routes>
                </AppShell>
          ) : view === "dossier" ? (
            <AppShell>
                  <Routes>
                    <Route path="/orgs/:orgId/dossiers/:dossierId" element={<DossierPage />} />
                  </Routes>
                </AppShell>
          ) : view === "shell" ? (
            <AppShell>
                  <Approvals />
                </AppShell>
          ) : (
            <div className="max-w-[900px] p-4">
              <Approvals />
              <hr />
              {/* A DecisionActions on its own, outside a card. */}
              <h2>DecisionActions story</h2>
              <DecisionActions approval={APPROVALS[2]} onResolved={() => {}} canDecide={true} />
            </div>
          )}
        </ToastProvider>
      </IdentityContext.Provider>
    </MemoryRouter>
  </StrictMode>,
);
