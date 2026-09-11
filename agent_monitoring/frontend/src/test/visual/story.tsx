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
import Approvals from "../../pages/Approvals";
import DecisionActions from "../../components/DecisionActions";
import type { Approval } from "../../types";
import "../../index.css";

const ME = {
  user_id: "user-1",
  org_id: "org-1",
  role: "admin",
  orgs: [{ id: "org-1", name: "Acme", role: "admin" }],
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
      spec_markdown: "# Plan\n\n## Steps\n\n- Step one\n- Step two\n\n## Glossary\n\n| Term | Meaning |\n| --- | --- |\n| Digest | A per-session summary |\n| Baseline | The stored current state |\n",
      task_file_content: "1. do the thing" }) },
  { ...base, id: "a5", run_id: "55555555-eeee", type: "planning_question", persona: "product_owner", age_days: 3,
    patch_data: JSON.stringify({ round: 2, questions: [{ question: "Which timezone should the digest use?" }] }) },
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
] as unknown as Approval[];

// unit S7 tasks/02: at least one pending and one resolved card show a recommendation —
// keyed by approval id so both `a1` (pending) and `a8` (resolved) render distinctly.
const RECOMMENDATIONS: Record<string, unknown[]> = {
  a1: [{ id: "r1", approval_id: "a1", author_user_id: "user-1", author_email: "dana@example.invalid", body: "Double-check the rollback plan before merging.", created_at: "2026-09-01T11:00:00Z" }],
  a8: [{ id: "r2", approval_id: "a8", author_user_id: "user-1", author_email: "dana@example.invalid", body: "Nice catch on the null check.", created_at: "2026-09-02T09:00:00Z" }],
};

window.fetch = (async (input: RequestInfo | URL) => {
  const url = String(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
  const recMatch = url.match(/\/approvals\/([^/]+)\/recommendations/);
  const body = recMatch
    ? (RECOMMENDATIONS[recMatch[1]] ?? [])
    : url.includes("/members")
      ? [{ user_id: "user-1", name: "Dana Reed", email: "dana@example.invalid", role: "admin" }]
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
document.documentElement.setAttribute("data-theme", theme);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MemoryRouter initialEntries={["/orgs/org-1/approvals"]}>
      <IdentityContext.Provider value={ME}>
        <ToastProvider>
          <div style={{ padding: 16, maxWidth: 900 }}>
            <Approvals />
            <hr />
            {/* A DecisionActions on its own, outside a card, so the primary row, both
                Fields and the disclosure are captured even if the list above changes. */}
            <h2>DecisionActions story</h2>
            <DecisionActions approval={APPROVALS[0]} onResolved={() => {}} />
          </div>
        </ToastProvider>
      </IdentityContext.Provider>
    </MemoryRouter>
  </StrictMode>,
);
