// Product page fixtures for the visual story (`?view=product&stage=empty|mid|done`), UI
// redesign session 4. Each is the set of responses the page's existing reads get, matched
// by URL — no route here that Product.tsx does not already call.
//   empty — no repository connected.
//   mid   — repos read; open questions (one critical, one with evidence), one `auto`
//           finding to confirm, a dismissed critical field; nothing drafted yet.
//   done  — §01/§03/§12/§05 drafted with text; §01 signed, §03 needs re-signing, §12 open
//           for sign-off; a suggestion on §03; connections and a rework tracker.

const ago = (m: number) => new Date(Date.now() - m * 60_000).toISOString();

const REPOS = [
  { id: "c1", org_id: "org-1", provider: "github", remote_url: "https://github.com/acme/billing-api.git", default_branch: "main", cache_mode: "none", cache_config: null, github_installation_id: 1, created_at: ago(9000) },
  { id: "c2", org_id: "org-1", provider: "github", remote_url: "https://github.com/acme/billing-web.git", default_branch: "main", cache_mode: "none", cache_config: null, github_installation_id: 1, created_at: ago(8000) },
];

const folders = (paths: string[]) => paths.map((p) => ({ path: p, depth: p.split("/").length }));
const CHECKLIST = (repo: string, paths: string[]) => ({
  repo_id: repo,
  status: "succeeded",
  steps: { map_built: { status: "succeeded", folders: folders(paths), folders_truncated: false, folders_total: paths.length } },
  error: null,
  has_repo_profile: true,
  last_push_seen_at: null,
  last_reindexed_at: ago(600),
  stale: false,
});

const ONTOLOGY = {
  version: 3,
  categories: [
    {
      key: "product",
      label: "Product",
      fields: [
        { key: "product_description", label: "What the product does", question: "", type: "text", required: true, consumed_by: "", critical: false },
        { key: "audience", label: "Who uses it", question: "", type: "text", required: false, consumed_by: "", critical: false },
      ],
    },
    {
      key: "integrations",
      label: "Integrations",
      fields: [
        { key: "cloud_provider", label: "Cloud provider", question: "", type: "enum", required: true, consumed_by: "", critical: true, enum_values: ["azure", "aws", "gcp", "other"], option_labels: { azure: "Microsoft Azure", aws: "Amazon Web Services", gcp: "Google Cloud", other: "Something else" } },
        { key: "observability_provider", label: "Error monitoring", question: "", type: "enum", required: false, consumed_by: "", critical: true, enum_values: ["datadog", "sentry", "app_insights"] },
        { key: "slack_workspace", label: "Slack workspace", question: "", type: "text", required: false, consumed_by: "", critical: true },
      ],
    },
  ],
};

const Q = (id: string, over: Record<string, unknown>) => ({
  id, product_id: "prod-1", moment: "cross_repo", question: "", options_json: "[]", fact_key: null,
  source_repo_ids_json: "[]", evidence: null, status: "open", answer_option: null, answer_text: null,
  answered_by: null, prompt_version: "3", created_at: ago(300), answered_at: null, ...over,
});

const MID_OPEN = [
  Q("q1", {
    question: "Which error-monitoring tool do you use?",
    fact_key: "observability_provider",
    options_json: JSON.stringify(["datadog", "sentry", "app_insights"]),
    evidence: "a Dockerfile that installs the Datadog agent, and a DD_API_KEY setting in the deploy workflow",
    source_repo_ids_json: JSON.stringify(["c1"]),
  }),
  Q("q2", {
    moment: "repo",
    question: "Who mainly uses the billing web app?",
    fact_key: "audience",
    options_json: JSON.stringify(["Finance teams at customer companies", "Our own support staff", "End customers paying invoices"]),
  }),
];
const MID_ALL = [
  ...MID_OPEN,
  Q("q0", { question: "Which Slack workspace should alerts go to?", fact_key: "slack_workspace", status: "dismissed", answered_at: ago(200), answered_by: "user-1" }),
];

const SECTION_TEXT: Record<string, string> = {
  "01": "## What Acme Billing is\n\nAcme Billing issues invoices for **mid-sized software companies** and collects card and bank payments against them.\n\n### Goals\n\n- Send an invoice within a minute of a plan change.\n- Keep failed payments under 2% by retrying on the customer's pay day.\n- Give finance teams one place to see what is owed.\n\n### Who it is for\n\nFinance teams at customer companies, and Acme's own support staff who answer billing questions.",
  "03": "## What it talks to\n\nThe **billing API** is the centre. The **billing web** app calls it for everything a finance user sees.\n\n| Outside system | Why |\n|---|---|\n| Stripe | Card payments and payouts |\n| GoCardless | Bank debits in Europe |\n| SendGrid | Invoice emails |\n\nNothing else calls the API directly.",
  "12": "## Glossary\n\n- **Invoice** — a request for payment for one billing period.\n- **Dunning** — the sequence of reminders after a payment fails.\n- **Pay day** — the day of the month a customer's account is usually funded.",
  "05": "## Building blocks\n\n- `billing-api/invoices` — creates and numbers invoices.\n- `billing-api/payments` — talks to Stripe and GoCardless.\n- `billing-web/app` — the finance user's screens.",
};

const ROW = (id: string, section: string, over: Record<string, unknown> = {}) => ({
  id, arc42_section: section, version: 2, status: "observed", produced_by: "product_understanding",
  ratified_against_version: null, has_stale_ratification: false, updated_at: ago(400), ...over,
});
const DONE_BASELINE = [
  ROW("b01", "01", { status: "ratified", ratified_against_version: 2 }),
  ROW("b03", "03", { status: "ratified", version: 3, ratified_against_version: 2, has_stale_ratification: true }),
  ROW("b12", "12"),
  ROW("b05", "05"),
];

const DONE_APPROVALS = [
  {
    id: "ap-12", run_id: null, type: "section_ratification", status: "pending", created_at: ago(90), resolved_at: null,
    persona: "domain_expert", assigned_to: "user-1", patch_data: JSON.stringify({ baseline_section_id: "b12", arc42_section: "12" }),
    reason: null, resolved_by: null,
  },
];

const DONE_ALL = [
  Q("q3", { question: "Which cloud do you deploy to?", fact_key: "cloud_provider", status: "answered", answer_option: "azure", answered_at: ago(900), answered_by: "user-1" }),
  Q("n1", { moment: "note", question: "", evidence: "arc42_section:03", status: "answered", answer_text: "SendGrid was replaced by Postmark last month.", answered_by: "user-2", answered_at: ago(1200) }),
];

const SEAMS = [
  { id: "s1", seam_key: "invoices-api", provider_block_key: "billing_api", contract_kind: "http", identifier: "POST /v1/invoices", owner_persona: null, stability: null, relationship: null, describing_section: "05", consumers: [{ consumer_block_key: "billing_web", evidence: "code" }], consumers_state: "known", consumers_message: null },
  { id: "s2", seam_key: "payment-events", provider_block_key: "billing_api", contract_kind: "event", identifier: "payment.succeeded webhook", owner_persona: null, stability: null, relationship: null, describing_section: "05", consumers: [{ consumer_block_key: "billing_web", evidence: "code" }, { consumer_block_key: "unknown", evidence: "unknown" }], consumers_state: "unknown", consumers_message: "unknown consumers — human check" },
];

const BENCHMARK = {
  product_id: "prod-1", computed_at_request_time: true, window: "Last 90 days", callbacks: 3, unknown_consumer_callbacks: 1, note: "",
  per_feature: [
    { dossier_id: "d1", callbacks: 2, unknown_consumer_callbacks: 1, matched: 4, unpredicted: 1, unreached: 0, human_classification: "not_classified", joint_reading: "callbacks and drift — both signals need attention" },
    { dossier_id: "d2", callbacks: 0, unknown_consumer_callbacks: 0, matched: 6, unpredicted: 0, unreached: 0, human_classification: "fine", joint_reading: "success — low callbacks and predicted matched actual" },
  ],
};

export function productResponse(url: string, stage: string): unknown | undefined {
  const done = stage === "done";
  const sectionMatch = url.match(/\/baseline\/(\d\d)$/);
  if (url.match(/\/orgs\/[^/]+\/repos$/)) return stage === "empty" ? [] : REPOS;
  if (url.includes("/product-profile")) return { id: "prod-1", name: "Acme Billing" };
  if (url.includes("/ontology")) return ONTOLOGY;
  if (url.includes("/profile/completeness")) {
    return done
      ? { overall: 1, by_category: {}, missing_required: [], unresolved_critical: [] }
      : { overall: 0.5, by_category: {}, missing_required: ["cloud_provider", "product_description"], unresolved_critical: ["slack_workspace"] };
  }
  if (url.match(/\/products\/[^/]+\/profile$/)) {
    return {
      answers: done
        ? [{ field_key: "cloud_provider", status: "answered", version: 1, produced_by: "interview", value_json: '"azure"' }]
        : [
            { field_key: "cloud_provider", status: "answered", version: 1, produced_by: "auto", value_json: '"azure"' },
            { field_key: "parts", status: "answered", version: 1, produced_by: "auto", value_json: JSON.stringify([{ repo_url: REPOS[0].remote_url, path: "", role: "backend", produced_by: "auto" }]) },
          ],
    };
  }
  if (url.includes("/runtime-config")) {
    return {
      cloud_provider: done ? "azure" : null, github_installation_id: 1, configured: true, expected_repo_count: 2,
      repos: { declared: 2, connected: 2, read: 2, all_read: true },
      last_understood_at: ago(done ? 60 : 500), code_changed_since_understood: !done,
    };
  }
  if (url.match(/\/repos\/c1\/onboarding$/)) return CHECKLIST("c1", ["src", "src/invoices", "src/payments", "src/payments/stripe", "tests", "deploy"]);
  if (url.match(/\/repos\/c2\/onboarding$/)) return CHECKLIST("c2", ["app", "app/routes", "app/components", "public"]);
  if (url.includes("/questions?status=")) return done ? [] : MID_OPEN;
  if (url.match(/\/questions$/)) return done ? DONE_ALL : MID_ALL;
  if (sectionMatch) return { ...(DONE_BASELINE.find((r) => r.arc42_section === sectionMatch[1]) ?? ROW("x", sectionMatch[1])), text: SECTION_TEXT[sectionMatch[1]] ?? "" };
  if (url.match(/\/baseline$/)) return done ? DONE_BASELINE : [];
  if (url.includes("/seams")) return done ? SEAMS : [];
  if (url.includes("/benchmark")) return done ? BENCHMARK : { ...BENCHMARK, per_feature: [] };
  if (url.includes("/approvals")) return done ? DONE_APPROVALS : [];
  return undefined;
}
