import type {
  ActivityItem,
  AgentCard,
  AgentDetail,
  ApiToken,
  Approval,
  InProgressRequest,
  CloudGrant,
  CloudGrantDeletion,
  CloudGrantDelegation,
  CloudGrantDelegationIssued,
  CloudGrantPreflight,
  CloudGrantTemplate,
  CloudGrantValidation,
  ApprovalDelta,
  CriticalClarificationResponse,
  Dossier,
  DossierHandoff,
  DossierTouch,
  FeatureScoreResponse,
  FileContextResponse,
  Me,
  MintedApiToken,
  NotificationPreference,
  OnboardingChecklist,
  Ontology,
  ProductBenchmark,
  ProductProfile,
  ProductQuestion,
  ProfileAnswer,
  ProfileCompleteness,
  Org,
  OrgMember,
  OrgPersona,
  Packet,
  RequiredPacketsResponse,
  Recommendation,
  RepoConnection,
  RepoDocsIndex,
  RepoDocsPage,
  RepoProfile,
  Run,
  RunContextResponse,
  RuntimeConfig,
  Schedule,
  Session,
  SessionDetail,
  Stats,
  WorkKind,
} from "./types";

// Relative paths only: in prod the SPA is served by the same FastAPI process (mounted
// at /app, API at /api — see agent_monitoring/api.py), and in dev vite.config.ts
// proxies /api to the backend port. Either way "/api/..." resolves correctly without
// hardcoding a host/port.
const BASE = "/api";

// The session is an HttpOnly cookie the JavaScript cannot read (ADR 0020) — the SPA
// never holds a token itself. `agent_platform_csrf` is the one cookie deliberately NOT
// HttpOnly, readable here only to echo back on state-changing requests (task 03 step 1).
const CSRF_COOKIE_NAME = "agent_platform_csrf";

function readCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

export class ApiError extends Error {
  status: number;
  // The parsed `detail` payload when it was a JSON object rather than a plain string
  // (unit D9, `tasks/04`) — the repo-profile `PUT`'s `409` hands back `{error, body,
  // version}` so the editor can show the caller's current state instead of a bare
  // message. `undefined` for every ordinary string-`detail` error, so no existing
  // catcher needs to change.
  data?: unknown;
  constructor(status: number, message: string, data?: unknown) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

// ADR 0264 §1: a refresh that fails this way may succeed on the next tick, so a page that
// already shows data keeps it. No response (0), a server error, a timeout or a rate limit.
export function isTransientError(e: unknown): boolean {
  return e instanceof ApiError && (e.status === 0 || e.status >= 500 || e.status === 408 || e.status === 429);
}

const STATE_CHANGING = new Set(["POST", "PUT", "PATCH", "DELETE"]);

// `fetch` has no default timeout. Without this, a backend that accepts the socket but
// never answers (the event-loop stalls ADR 0028 fixes) left App.tsx's boot `fetchMe()`
// pending forever and the whole SPA showed its spinner with no error and no retry —
// the "page stuck" report. A timeout turns that into an ApiError the existing
// ErrorState/Retry path already renders.
const REQUEST_TIMEOUT_MS = 20000;
// ADR 0264 §3: the four buttons that wait on a model inside the web request. Each model call is
// capped at 15–20 s on the server; this sits above that cap plus the database time.
const MODEL_CALL_TIMEOUT_MS = 45000;

async function request<T>(path: string, init?: RequestInit, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json", ...(init?.headers as Record<string, string> | undefined) };
  // Attach the CSRF token on state-changing calls. It's a no-op (and harmless) when the
  // caller authenticated via `local` mode or a bearer PAT — CSRF is only enforced for
  // cookie-authenticated requests (agent_monitoring/api.py::_check_csrf), and the cookie
  // itself is only ever set in `hosted` mode, so the header is simply absent otherwise.
  if (STATE_CHANGING.has(method) && !(init?.body instanceof FormData)) {
    const csrf = readCookie(CSRF_COOKIE_NAME);
    if (csrf) headers["X-CSRF-Token"] = csrf;
  } else if (STATE_CHANGING.has(method)) {
    const csrf = readCookie(CSRF_COOKIE_NAME);
    if (csrf) (init!.body as FormData).set("csrf_token", csrf);
  }

  let res: Response;
  try {
    // `...init` first, then the computed values: spreading it last put `init.headers`
    // back over the merged `headers` above, dropping both Accept and the X-CSRF-Token
    // this function had just attached — so every cookie-auth POST/PATCH/DELETE that
    // passes a Content-Type (i.e. all the JSON ones) 403'd on _check_csrf.
    res = await fetch(`${BASE}${path}`, {
      ...init,
      credentials: "include",
      headers,
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (e) {
    // AbortError (our timeout) and TypeError (offline / connection refused) both surface
    // as ApiError so callers have one error shape to handle. 0 = "never reached a
    // status", distinct from any real HTTP code.
    const timedOut = e instanceof DOMException && e.name === "TimeoutError";
    throw new ApiError(0, timedOut ? `Request timed out after ${timeoutMs / 1000}s` : "Network error — could not reach the server");
  }
  return handleResponse<T>(res);
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // response body wasn't JSON — keep statusText
    }
    const message = typeof detail === "string" ? detail : JSON.stringify(detail);
    throw new ApiError(res.status, message, typeof detail === "object" && detail !== null ? detail : undefined);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

// --- Identity / auth ---------------------------------------------------

// Adopts the in-flight GET /api/me that index.html's inline script started at parse
// time, so identity resolution overlaps the bundle download rather than following it.
// Single-use: a later fetchMe() (e.g. after switchOrg) issues a normal request. Falls
// back to a fresh request if the preload is absent (dev server, or it failed outright),
// and races the same timeout as request() so a hung preload can't strand the boot
// spinner the way the missing timeout used to.
export function fetchMe(): Promise<Me> {
  const boot = window.__meBoot;
  if (!boot) return request<Me>("/me");
  window.__meBoot = undefined;

  const timeout = new Promise<never>((_, reject) =>
    setTimeout(
      () => reject(new ApiError(0, `Request timed out after ${REQUEST_TIMEOUT_MS / 1000}s`)),
      REQUEST_TIMEOUT_MS
    )
  );
  return Promise.race([boot.then((res) => handleResponse<Me>(res)), timeout]).catch((e) => {
    if (e instanceof ApiError) throw e;
    // The preload itself failed (offline at parse time) — retry through the normal path.
    return request<Me>("/me");
  });
}

// /auth/* lives outside the /api prefix (agent_monitoring/api.py) — login is a full
// browser navigation (the OIDC redirect), not a fetch, so it's a plain URL, not a
// request() call.
export function loginUrl(): string {
  return "/auth/login";
}

export async function logout(): Promise<{ ok: boolean }> {
  const res = await fetch("/auth/logout", { method: "POST", credentials: "include", headers: { Accept: "application/json" } });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  return res.json();
}

// --- Orgs, members, invites --------------------------------------------

export function fetchOrgs(): Promise<Org[]> {
  return request<Org[]>("/orgs");
}

// Re-scopes the cookie session to a different org the caller is a member of
// (agent_monitoring/api.py::api_switch_org, phase-d/04 task 01) and returns the same
// shape as GET /me for the new org. Bearer-PAT sessions 403 here — a PAT is already
// minted per-org, matching spec 07's model.
export function switchOrg(orgId: string): Promise<Me> {
  return request<Me>("/session/switch-org", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ org_id: orgId }),
  });
}

export function createOrg(name: string): Promise<Org> {
  return request<Org>("/orgs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) });
}

export function renameOrg(orgId: string, name: string): Promise<Org> {
  return request<Org>(`/orgs/${orgId}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) });
}

export function fetchOrgMembers(orgId: string): Promise<OrgMember[]> {
  return request<OrgMember[]>(`/orgs/${orgId}/members`);
}

export function inviteMember(orgId: string, email: string): Promise<{ org_id: string; user_id: string; email: string }> {
  return request(`/orgs/${orgId}/invites`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email }) });
}

// unit R20 (ADR 0173 §2): read the connected cloud and pipelines, post §07 "How it is
// deployed". The org admin or the sre_ops holder starts it; the server gates it too.
export function runReadCloud(orgId: string, productId: string): Promise<{ job_id: string }> {
  return request(`/orgs/${orgId}/products/${productId}/read-cloud`, { method: "POST" });
}
// unit R20 (ADR 0173 §4): the Check deployment button — view only, any member presses.
export interface DeploymentCheckLine {
  pipeline_id: string;
  name: string;
  system: string;
  trigger: string | null;
  state: "running" | "passed" | "failed" | "no_run" | "not_merged";
  matched: "merge_commit" | "newest_on_branch" | null;
  run_id: string | null;
  url: string | null;
  label: string;
}
export interface DeploymentCheck {
  run_id: string;
  pending: boolean;
  result: {
    pr_number: number;
    pr_url: string;
    merged: boolean;
    merge_commit_sha: string | null;
    checked_at: string;
    lines: DeploymentCheckLine[];
  } | null;
}
export function checkDeployment(orgId: string, runId: string): Promise<DeploymentCheck & { job_id: string }> {
  return request(`/orgs/${orgId}/check-deployment`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_id: runId }),
  });
}
export function setMemberRole(orgId: string, userId: string, role: "admin" | "member"): Promise<{ user_id: string; role: string }> {
  return request(`/orgs/${orgId}/members/${userId}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ role }) });
}

// --- Repo connections ----------------------------------------------------

// ADR 0151 §2: org-level role slots. A step with no feature dossier (a PR review, a plan
// drafted without one, a product section) goes to whoever holds the slot, else an admin.
export function fetchOrgPersonas(orgId: string): Promise<OrgPersona[]> {
  return request<OrgPersona[]>(`/orgs/${orgId}/personas`);
}

export function assignOrgPersona(orgId: string, persona: string, userId: string): Promise<OrgPersona> {
  return request(`/orgs/${orgId}/personas`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ persona, user_id: userId }) });
}

export function fetchRepoConnections(orgId: string): Promise<RepoConnection[]> {
  return request<RepoConnection[]>(`/orgs/${orgId}/repos`);
}

export function createRepoConnection(
  orgId: string,
  body: {
    provider: string;
    remote_url: string;
    default_branch?: string;
    cache_mode?: string;
    cache_config_ref?: string;
    scan_root?: string;
  }
): Promise<RepoConnection> {
  return request<RepoConnection>(`/orgs/${orgId}/repos`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// unit X1 (ADR 0127 §4): GitHub's install URL with a signed 15-minute state. The caller
// navigates to it; calling again is how an unfinished install resumes.
export function startGithubInstall(orgId: string, repoId: string): Promise<{ install_url: string; expires_in_seconds: number }> {
  return request(`/orgs/${orgId}/repos/${repoId}/github-install`, { method: "POST" });
}

export function deleteRepoConnection(orgId: string, repoId: string): Promise<{ ok: boolean }> {
  return request(`/orgs/${orgId}/repos/${repoId}`, { method: "DELETE" });
}

// --- Runtime routing config (unit P7, ADR 0065) -------------------------

export function fetchRuntimeConfig(orgId: string): Promise<RuntimeConfig> {
  return request<RuntimeConfig>(`/orgs/${orgId}/runtime-config`);
}

export function updateRuntimeConfig(
  orgId: string,
  body: Record<string, string | number | null>
): Promise<RuntimeConfig> {
  return request<RuntimeConfig>(`/orgs/${orgId}/runtime-config`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// unit U3 (ADR 0139 VD1): its own route, not folded into `updateRuntimeConfig` — that
// PUT is a full replace submitted by the (separate) cloud runtime-config form, which
// doesn't carry this field and would null it out on every unrelated save.
export function updateExpectedRepoCount(orgId: string, count: number): Promise<RuntimeConfig> {
  return request<RuntimeConfig>(`/orgs/${orgId}/expected-repo-count`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expected_repo_count: count }),
  });
}

// --- Customer-granted cloud access (unit R12, spec phase-b/30, ADR 0078) ----------
//
// Six calls, one per route. Note the asymmetry that is NOT a mistake: listing grants
// needs org membership only, because a grant's state is something every member of the
// org should be able to see, while every mutation is admin-only (ADR 0045 gates
// configuration *mutation*, not reads). The SPA authenticates with a cookie, so all five
// state-changing calls carry the CSRF header `request()` attaches — a bearer PAT is
// CSRF-exempt by construction, but the SPA is not.

export function fetchCloudGrants(orgId: string): Promise<{ grants: CloudGrant[] }> {
  return request<{ grants: CloudGrant[] }>(`/orgs/${orgId}/cloud-grants`);
}

// --- The delegated cloud step (unit R14, ADR 0082 §3) -----------------------
//
// A delegate has no account and no session. Every call they make carries the signed
// single-purpose capability as `Authorization: Bearer <token>` — never a cookie. The
// server checks the capability first (agent_monitoring/api.py::_delegation_claims), and
// every route outside the closed four (read this grant / its template / paste-back /
// validate) refuses it. Passing `capabilityToken` here is what routes a call down the
// delegate path; omitting it is the ordinary admin (cookie) path.
function cloudAuthHeaders(capabilityToken?: string): Record<string, string> | undefined {
  return capabilityToken ? { Authorization: `Bearer ${capabilityToken}` } : undefined;
}

// One grant. An org member (cookie) or a delegation capability for exactly this
// `(org, cloud)`. The capability's first successful read is what flips the admin's wait
// state from "sent" to "opened".
export function fetchCloudGrant(
  orgId: string,
  cloud: string,
  capabilityToken?: string
): Promise<CloudGrant> {
  return request<CloudGrant>(`/orgs/${orgId}/cloud-grants/${cloud}`, {
    headers: cloudAuthHeaders(capabilityToken),
  });
}

// Admin-only. Mints the signed link; the admin copies it and sends it themselves (it is
// never mailed). Re-issuing overwrites the previous link and never re-mints the grant's
// audience (ADR 0082 §1).
export function issueCloudDelegation(
  orgId: string,
  cloud: string,
  recipient: string
): Promise<CloudGrantDelegationIssued> {
  return request<CloudGrantDelegationIssued>(`/orgs/${orgId}/cloud-grants/${cloud}/delegation`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ recipient }),
  });
}

// Admin-only. Immediate — the next request under the old link fails within the same
// cycle (no cached allow).
export function revokeCloudDelegation(
  orgId: string,
  cloud: string
): Promise<{ cloud: string; revoked: boolean; delegation: CloudGrantDelegation | null }> {
  return request(`/orgs/${orgId}/cloud-grants/${cloud}/delegation`, { method: "DELETE" });
}

export function createCloudGrant(
  orgId: string,
  cloud: string,
  featureScopes: string[],
  // The pre-flight readiness answer (unit R14, ADR 0082 §2). Asked before this call so it
  // is minted onto the grant at creation; `null` when the admin has not answered.
  preflightCanCreateIdentity: CloudGrantPreflight | null = null
): Promise<CloudGrant> {
  return request<CloudGrant>(`/orgs/${orgId}/cloud-grants`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      cloud,
      feature_scopes: featureScopes,
      preflight_can_create_identity: preflightCanCreateIdentity,
    }),
  });
}

// Read-merge-write on the server: a partial body never clobbers a field it did not
// mention, so the panel may PATCH one pasted-back reference at a time. `capabilityToken`
// routes it down the delegate path — which the server refuses if the body carries a
// scope or pre-flight change (ADR 0082 §3).
export function updateCloudGrant(
  orgId: string,
  cloud: string,
  body: Record<string, string | string[] | null>,
  capabilityToken?: string
): Promise<CloudGrant> {
  return request<CloudGrant>(`/orgs/${orgId}/cloud-grants/${cloud}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...cloudAuthHeaders(capabilityToken) },
    body: JSON.stringify(body),
  });
}

// Renders the artifact the customer runs in their own console. Rendering text is not
// execution — nothing in this call reaches anybody's cloud (ADR 0015 is not in tension).
export function fetchCloudGrantTemplate(
  orgId: string,
  cloud: string,
  capabilityToken?: string,
  // unit R17 (ADR 0090 §1): AWS's one branching question. Required for `cloud === "aws"`
  // — the route 400s with no default when it is omitted (VD2) — and ignored otherwise.
  accountState?: "new" | "existing"
): Promise<CloudGrantTemplate> {
  const query = accountState ? `?account_state=${accountState}` : "";
  return request<CloudGrantTemplate>(`/orgs/${orgId}/cloud-grants/${cloud}/template${query}`, {
    headers: cloudAuthHeaders(capabilityToken),
  });
}

// The ONLY path to `active` (VD4), and on demand only — there is deliberately no
// scheduled re-validation anywhere in this client, because a periodic sweep across every
// connected org is the poller ADR 0068 forbids. Do not add one.
export function validateCloudGrant(
  orgId: string,
  cloud: string,
  capabilityToken?: string
): Promise<CloudGrantValidation> {
  return request<CloudGrantValidation>(`/orgs/${orgId}/cloud-grants/${cloud}/validate`, {
    method: "POST",
    headers: cloudAuthHeaders(capabilityToken),
  }, MODEL_CALL_TIMEOUT_MS);
}

// Removes OUR record. It revokes nothing — see CLOUD_REVOCATION_STEP in components/ConnectCloud.tsx,
// which is why the confirm dialog names the customer-side action before this ever fires.
export function deleteCloudGrant(orgId: string, cloud: string): Promise<CloudGrantDeletion> {
  return request<CloudGrantDeletion>(`/orgs/${orgId}/cloud-grants/${cloud}`, {
    method: "DELETE",
  });
}

// --- Onboarding (Phase D spec 06, D1/D2/D3/D6) --------------------------

// Enqueues the onboarding job (agent-cli onboard-repo) and returns the job row; also
// used to re-onboard/reindex an already-connected repo (D6 — same endpoint, idempotent).
// `scanRoot` (G6 Layer 2) is persisted before the job is enqueued — a correction from
// the checklist sticks for next time too, not just this one run.
export function startOnboarding(orgId: string, repoId: string, scanRoot?: string): Promise<{ job_id: string; status: string }> {
  return request(`/orgs/${orgId}/repos/${repoId}/onboard`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scan_root: scanRoot || undefined }),
  });
}

export function fetchOnboarding(orgId: string, repoId: string): Promise<OnboardingChecklist> {
  return request<OnboardingChecklist>(`/orgs/${orgId}/repos/${repoId}/onboarding`);
}

// Unit D6 (phase-d/13, ADR 0071 + ADR 0077) — the onboarding interview's product
// profile. One per org (org ≡ tenant), get-or-created here; the checklist reads its
// completeness against the authored ontology.
export function ensureOrgProductProfile(orgId: string): Promise<ProductProfile> {
  return request<ProductProfile>(`/orgs/${orgId}/product-profile`, { method: "POST" });
}

// unit U5 (ADR 0146 §3, VD14/VD15): admin-only rename of the product's own name — mirrors
// `renameOrg`, but PATCHes the product and touches `product_profiles.name` only; the org
// name is a separate fact (session A's route, `_app.py::api_rename_product`).
export function renameProduct(productId: string, name: string): Promise<ProductProfile> {
  return request<ProductProfile>(`/products/${productId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

// unit S7 (ADR 0113 §5/VD8): the existing product-baseline read, reused so the
// `section_ratification` card can show the section text it asks a person to sign — no
// new route (VD1).
export function fetchProductBaselineSection(
  productId: string,
  arc42Section: string,
): Promise<BaselineSectionDetail> {
  return request<BaselineSectionDetail>(`/products/${productId}/baseline/${arc42Section}`);
}

export function fetchOntology(orgId: string, version?: number): Promise<Ontology> {
  const versionQuery = version != null ? `&version=${version}` : "";
  return request<Ontology>(`/ontology?org_id=${encodeURIComponent(orgId)}${versionQuery}`);
}
export function fetchProfileCompleteness(orgId: string, productId: string): Promise<ProfileCompleteness> {
  return request<ProfileCompleteness>(`/orgs/${orgId}/products/${productId}/profile/completeness`);
}
export function fetchProductProfile(
  orgId: string,
  productId: string,
): Promise<{ profile: ProductProfile; answers: ProfileAnswer[] }> {
  return request(`/orgs/${orgId}/products/${productId}/profile`);
}

// unit D8 (ADR 0094 §5, spec phase-d/17 tasks/09): the callback counter and the
// predicted-vs-actual comparison, computed at request time — never cached, never a gate.
// unit U2 (phase-b/40 VD5, ADR 0134 §3): one profile answer, given by a person on
// Product. `produced_by` is fixed here, never a parameter — "interview" is the value
// the server already counts as a human answer, and an `auto` guess a person *confirms*
// becomes their answer at the same value (Review Note 2: confirming approves nothing).
// `unknown: true` records "I don't know", a first-class terminal state, not an empty value.
export function postProfileAnswer(body: {
  product_profile_id: string;
  field_key: string;
  value?: unknown;
  unknown?: boolean;
}): Promise<{ field_key: string; version: number; status: string }> {
  return request("/profile/answers", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, produced_by: "interview" }),
  }, MODEL_CALL_TIMEOUT_MS);
}

// ADR 0155 — propose answers for the product's still-unresolved critical fields from
// one free-text note. Never writes; the person reviews and confirms each proposal
// through the existing `postProfileAnswer` above.
export function fetchCriticalClarificationProposals(
  orgId: string,
  productId: string,
  text: string,
): Promise<CriticalClarificationResponse> {
  return request(`/orgs/${orgId}/products/${productId}/profile/clarify-critical`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  }, MODEL_CALL_TIMEOUT_MS);
}

// unit U3 (ADR 0140 §2, VD9): the AI-led interview's open clarifying questions — the
// "Questions for you" queue on Product. Any org member may read (ADR 0037).
// unit U5 (VD5/VD9, spec phase-b/43 tasks/03): `status: null` omits the query
// parameter entirely, reading every question — open, answered and dismissed, the
// note rows among them — so the note box and the out-of-date signal can read them
// alongside the open queue. The default stays `"open"`, so every existing caller
// is unchanged.
export function fetchProductQuestions(
  productId: string,
  status: string | null = "open",
): Promise<ProductQuestion[]> {
  const suffix = status != null ? `?status=${encodeURIComponent(status)}` : "";
  return request<ProductQuestion[]>(`/products/${productId}/questions${suffix}`);
}

// unit U5 (ADR 0145 §2, VD5/VD7, spec phase-b/43 tasks/03): a note on a derived
// section — stored server-side as an already-answered `product_questions` row, so
// it reaches drafting through the existing `clarifications` path. `arc42Section`
// must be one of `01｜03｜12` (422 otherwise); `text` is 1-2000 characters.
export function createProductNote(
  productId: string,
  arc42Section: string,
  text: string,
): Promise<ProductQuestion> {
  return request<ProductQuestion>(`/products/${productId}/notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ arc42_section: arc42Section, text }),
  });
}

// unit U5 (VD7): withdraw one active note. `404` when no active note with that id
// exists for this product in the caller's org.
export function withdrawProductNote(productId: string, noteId: string): Promise<ProductQuestion> {
  return request<ProductQuestion>(`/products/${productId}/notes/${noteId}/withdraw`, {
    method: "POST",
  });
}

// unit U3 (VD8/VD9): answer or dismiss one question. A `fact_key` question writes
// through `ingest_profile_answer` server-side, so a member answering one that changes
// workspace settings still gets that route's 403 — the question stays `open` when it
// does (Review Note 5). `unknown` is "I don't know"; `dismiss` is a person's decision
// too, never the AI's. ADR 0148: an enum answer that lands on "other" resolves fine but
// comes back with a `warning` telling the person what will and won't read it.
export function answerProductQuestion(
  productId: string,
  questionId: string,
  body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
): Promise<ProductQuestion & { warning?: string }> {
  return request<ProductQuestion>(`/products/${productId}/questions/${questionId}/answer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// unit U3 (ADR 0141 §3, VD9/VD12): the click that re-runs the cross-repo pass and the
// product derivation. Admin-only on the server (403 otherwise); enqueues a job and
// reads nothing — a push never reaches this (ADR 0141 §2). Returns the full `jobs` row
// (`db.get_job`), whose id column is `job_id` — not `id` (unit U4, `0001_baseline.py`);
// the type was wrong until this session, which is the first caller to read the field.
export function startUnderstanding(productId: string): Promise<{ job_id: string; status: string }> {
  return request(`/products/${productId}/understand`, { method: "POST" });
}

// Spec phase-b/91 VD9: "Start fresh". Without `confirm` the server enqueues nothing and answers with
// what would be discarded; with it, the job (`understand-product --fresh`) is enqueued.
export interface StartFreshCounts {
  needs_confirm: true;
  edited_descriptions: number;
  declared_callers: number;
  parts: number;
}
export function startFreshAsk(productId: string): Promise<StartFreshCounts> {
  return request(`/products/${productId}/understand`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fresh: true }),
  });
}
export function startFreshConfirmed(productId: string): Promise<{ job_id: string; status: string }> {
  return request(`/products/${productId}/understand`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fresh: true, confirm: true }),
  });
}

// Spec phase-b/91 VD7: an admin confirms a caller of a seam; the server drops the seam's `unknown` row.
export function addSeamCaller(productId: string, seamKey: string, consumerBlockKey: string): Promise<ProductSeamConsumer> {
  return request(`/products/${productId}/seams/${encodeURIComponent(seamKey)}/consumers`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ consumer_block_key: consumerBlockKey, evidence: "declared" }),
  });
}

export function fetchProductBenchmark(productId: string): Promise<ProductBenchmark> {
  return request<ProductBenchmark>(`/products/${productId}/benchmark`);
}

// unit U1 (ADR 0129 VD3): the architecture description, read once for the whole product —
// never per repo. Same row shape as the per-repo baseline route, plus `has_stale_ratification`.
export function fetchProductBaseline(productId: string): Promise<BaselineSectionRow[]> {
  return request<BaselineSectionRow[]>(`/products/${productId}/baseline`);
}

// unit D8 (ADR 0093 §1/§2): the product's block/seam roster — unsigned rows, no version,
// no status (a roster row inherits its owning section's staleness for free). unit U2
// (`tasks/06`, VD10) reads these three existing routes read-only; nothing here writes.
export interface ProductBlock {
  id: string;
  block_key: string;
  name: string;
  purpose: string;
  kind: string;
  owner_persona: string | null;
  describing_section: string;
}
export interface ProductSeamConsumer {
  consumer_block_key: string;
  evidence: string;
}
export interface ProductSeam {
  id: string;
  seam_key: string;
  provider_block_key: string;
  contract_kind: string;
  identifier: string;
  owner_persona: string | null;
  stability: string | null;
  relationship: string | null;
  describing_section: string;
  consumers: ProductSeamConsumer[];
  // ADR 0093 §5: a seam whose consumers include any `evidence == "unknown"` row reports
  // `unknown` here, never rendered as "no consumers".
  consumers_state: "known" | "unknown";
  consumers_message: string | null;
}
export interface ProductBlockRealization {
  block_key: string;
  repo_connection_id: string;
  path: string;
  source: string;
}
export function fetchProductBlocks(productId: string): Promise<ProductBlock[]> {
  return request<ProductBlock[]>(`/products/${productId}/blocks`);
}
export function fetchProductSeams(productId: string): Promise<ProductSeam[]> {
  return request<ProductSeam[]>(`/products/${productId}/seams`);
}
export function fetchProductRealizations(productId: string): Promise<ProductBlockRealization[]> {
  return request<ProductBlockRealization[]>(`/products/${productId}/realizations`);
}

// unit D8 (ADR 0095 §2): the ordered, conflict-stopping first import that populates the
// roster. unit U2 (`tasks/06`, VD8): admin-only on the server (403 otherwise); the
// request stays synchronous — no job, no polling.
export interface ImportConflictRow {
  kind: "block" | "seam";
  block_key?: string;
  seam_key?: string;
  existing: Record<string, unknown>;
  proposed: Record<string, unknown>;
  options: string[];
  error?: string;
}
export interface ImportResult {
  product_id: string;
  suggested_order: string[];
  used_order: string[];
  order_matches_suggested: boolean;
  repos: Array<{ url: string; role?: string; status: string; error?: string }>;
  conflicts: ImportConflictRow[];
  existing_blocks?: ProductBlock[];
}
export function importProduct(
  productId: string,
  body: { order?: string[]; resolutions?: Record<string, { action: string; target_block_key?: string }> } = {},
): Promise<ImportResult> {
  return request<ImportResult>(`/products/${productId}/import`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// Unit D1 (ADR 0047): the Product Architecture Baseline for a repo connection — one row
// per arc42 section a built agent has derived, each with a version and observed/ratified
// status. Display-only here; the ratification gate is opened/resolved via the approval inbox.
export interface BaselineSectionRow {
  // `id`/`produced_by` added unit D5 `tasks/02` — the vision-section surface needs the
  // row id to open ratification and `produced_by` to tell an authored row (prefixed
  // "authored:") from a derived one.
  id: string;
  arc42_section: string;
  version: number;
  status: string;
  produced_by: string | null;
  ratified_against_version: number | null;
  updated_at: string;
  // spec phase-b/95 VD7: when the close last tested a statement of this section against code; null = never.
  code_checked_at?: string | null;
  // unit D3: true when a resolved ratification for this section has gone stale.
  has_stale_ratification?: boolean;
}

// The section's current text — only present once at least one write (derived or
// authored) has landed; a 404 means the slot is empty (unit D5 `tasks/02`).
export interface BaselineSectionDetail extends BaselineSectionRow {
  text: string;
}

// spec phase-b/86 VD11/VD13: a sign-off card that holds a proposal from a shipped request. The section
// is written only when someone signs. A card opened before ADR 0254 may still carry claim marks in its
// stored data; nothing reads it (spec phase-b/94 VD3).
export interface CloseProposal {
  dossier_id: string;
  request_title: string;
  product_id: string;
  proposed_text: string;
  before_text: string;
  diff: string;
  evidence: string[];
  // spec phase-b/95 VD4: each op the close kept, labelled by where its evidence was found.
  // Absent on a card opened before spec 95.
  ops?: CloseProposalOp[];
  dropped_ops: number;
}

export interface CloseProposalOp {
  label: "behaviour" | "correction";
  evidence: string;
  op: string;
  key: string;
}

export function fetchBaseline(orgId: string, repoId: string): Promise<BaselineSectionRow[]> {
  return request<BaselineSectionRow[]>(`/orgs/${orgId}/repos/${repoId}/baseline`);
}

export function fetchBaselineSection(
  orgId: string,
  repoId: string,
  arc42Section: string
): Promise<BaselineSectionDetail> {
  return request<BaselineSectionDetail>(`/orgs/${orgId}/repos/${repoId}/baseline/${arc42Section}`);
}

// Unit D5 (ADR 0076 §1): author or edit a vision section's prose. Cookie-authenticated
// from this surface, so the body never carries `produced_by`/`input_digest` — the
// backend stamps/strips those itself (`tasks/01`); sending them from here would be
// dishonest about what this surface actually does.
export function saveBaselineSection(
  repoId: string,
  arc42Section: string,
  text: string
): Promise<{ arc42_section: string; version: number; status: string }> {
  return request(`/baseline/sections`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_connection_id: repoId, arc42_section: arc42Section, text }),
  });
}

// Opens a `section_ratification` approval against the section's current version (unit
// D1 `tasks/02`, ADR 0047 §5) — the same self-service-persona call any baseline
// section's sign-off goes through; `Approvals.tsx` resolves it, unmodified.
export function openSectionRatification(
  sectionId: string,
  persona?: string
): Promise<{ id: string }> {
  return request(`/baseline/sections/${sectionId}/ratification`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ persona: persona ?? null }),
  });
}

// Manual re-index (Step 8) for an already-onboarded repo — its own route, distinct from
// `/onboard`'s first-run job, though both enqueue the same `onboard-repo` job
// (agent_monitoring/api.py::_enqueue_reindex_job). A push to the repo triggers the same
// job via `GitHubWebhookHandler` (D6) — this is the "plus manual" half of that policy.
export function reindexRepo(orgId: string, repoId: string, scanRoot?: string): Promise<{ job_id: string; status: string }> {
  return request(`/orgs/${orgId}/repos/${repoId}/reindex`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scan_root: scanRoot || undefined }),
  });
}

export function repoProfileAction(
  orgId: string,
  repoId: string,
  action: "template" | "skip"
): Promise<{ repo_id: string; action: string }> {
  return request(`/orgs/${orgId}/repos/${repoId}/repo-profile`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action }),
  });
}

// Unit D9, ADR 0096 §4/§5, `tasks/04` — the customer's free edit, no approval gate. A
// `PUT` whose `version` no longer matches what's stored throws `ApiError` with
// `status === 409` and `data` carrying `{error, body, version}` — the caller re-shows
// the current body rather than merging or overwriting.
export function getRepoProfile(orgId: string, repoId: string): Promise<RepoProfile> {
  return request(`/orgs/${orgId}/repos/${repoId}/repo-profile`);
}

export function putRepoProfile(orgId: string, repoId: string, body: string, version: string | null): Promise<RepoProfile> {
  return request(`/orgs/${orgId}/repos/${repoId}/repo-profile`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body, version }),
  });
}

// Unit U41 (ADR 0232 §4, phase-b/84 VD13) — the repo docs of one repository. Reads only.
export function getRepoDocs(orgId: string, repoId: string): Promise<RepoDocsIndex> {
  return request(`/orgs/${orgId}/repos/${repoId}/repo-docs`);
}

export function getRepoDocsPage(orgId: string, repoId: string, pageKey: string): Promise<RepoDocsPage> {
  return request(`/orgs/${orgId}/repos/${repoId}/repo-docs/pages/${pageKey.split("/").map(encodeURIComponent).join("/")}`);
}

// --- API tokens (PATs, ADR 0020) ----------------------------------------

export function fetchApiTokens(): Promise<ApiToken[]> {
  return request<ApiToken[]>("/tokens");
}

export function createApiToken(name: string, expiresInDays?: number): Promise<MintedApiToken> {
  return request<MintedApiToken>("/tokens", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, expires_in_days: expiresInDays ?? null }),
  });
}

export function revokeApiToken(tokenId: string): Promise<{ ok: boolean }> {
  return request(`/tokens/${tokenId}`, { method: "DELETE" });
}

// --- Runs / stats / approvals --------------------------------------------

export function fetchStats(): Promise<Stats> {
  return request<Stats>("/stats");
}

export function fetchRuns(params: { status?: string; actor?: string } = {}): Promise<Run[]> {
  const qs = new URLSearchParams();
  if (params.status) qs.set("status", params.status);
  if (params.actor) qs.set("actor", params.actor);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request<Run[]>(`/runs${suffix}`);
}

// --- Activity (Phase D spec 05, task 02) --------------------------------

export interface ActivityFilterParams {
  repo?: string;
  agent?: string;
  actor?: string;
  status?: string;
}

function activityQueryString(params: ActivityFilterParams): string {
  const qs = new URLSearchParams();
  if (params.repo) qs.set("repo", params.repo);
  if (params.agent) qs.set("agent", params.agent);
  if (params.actor) qs.set("actor", params.actor);
  if (params.status) qs.set("status", params.status);
  const suffix = qs.toString();
  return suffix ? `?${suffix}` : "";
}

export function fetchActivity(params: ActivityFilterParams = {}): Promise<ActivityItem[]> {
  return request<ActivityItem[]>(`/activity${activityQueryString(params)}`);
}

// A key (kind, id) the SSE stream is telling the client to drop — the row is gone from
// the server's source of truth (folded into another row, aged out of the window, or no
// longer matching the connection's filters), not merely unchanged this tick.
export interface ActivityRemovedKey {
  kind: string;
  id: string;
}

interface ActivitySubscriber {
  onEvent: (items: ActivityItem[]) => void;
  onError: () => void;
  onRemoved?: (keys: ActivityRemovedKey[]) => void;
}

interface ActivitySharedStream {
  source: EventSource;
  subscribers: Set<ActivitySubscriber>;
  closeTimer: ReturnType<typeof setTimeout> | null;
}

// Live-feed session 2, item 6: one `EventSource` per filter set, shared by every caller
// that asks for the same rows — `Home`, `Agents` and `Activity` each mount their own
// `useActivityFeed`, and without this a route change (which unmounts one and mounts the
// next) tore down and reopened the connection, paying the snapshot fetch again every
// time. Keyed on the exact query string, same as the server's own per-filter loop.
const _activityStreams = new Map<string, ActivitySharedStream>();
const ACTIVITY_STREAM_CLOSE_GRACE_MS = 5000;

function _openActivityStream(key: string): ActivitySharedStream {
  const source = new EventSource(`${BASE}/activity/stream${key}`);
  const shared: ActivitySharedStream = { source, subscribers: new Set(), closeTimer: null };
  source.onmessage = (ev) => {
    try {
      const items = JSON.parse(ev.data) as ActivityItem[];
      shared.subscribers.forEach((s) => s.onEvent(items));
    } catch {
      // a keep-alive comment or malformed payload — ignore, next message carries data
    }
  };
  source.addEventListener("removed", (ev) => {
    try {
      const keys = JSON.parse((ev as MessageEvent).data) as ActivityRemovedKey[];
      shared.subscribers.forEach((s) => s.onRemoved?.(keys));
    } catch {
      // malformed payload — ignore, the row stays until a later tick corrects it
    }
  });
  source.onerror = () => {
    shared.subscribers.forEach((s) => s.onError());
  };
  return shared;
}

// Takes the same filters as `fetchActivity` — the stream applies them in its own query,
// same as the plain GET route (spec-plan.md's Contracts section: "filtering happens in
// the query"). Returns an unsubscribe function; callers own falling back to polling
// `fetchActivity` on `onError` (the stream is an optimization, not the source of truth).
// `EventSource` itself remembers the server's `id:` and resends it as `Last-Event-ID` on
// its own automatic reconnect — no extra wiring needed for resume.
export function subscribeToActivity(
  onEvent: (items: ActivityItem[]) => void,
  onError: () => void,
  onRemoved?: (keys: ActivityRemovedKey[]) => void,
  filters: ActivityFilterParams = {}
): () => void {
  const key = activityQueryString(filters);
  let shared = _activityStreams.get(key);
  if (!shared) {
    shared = _openActivityStream(key);
    _activityStreams.set(key, shared);
  } else if (shared.closeTimer) {
    clearTimeout(shared.closeTimer);
    shared.closeTimer = null;
  }
  const subscriber: ActivitySubscriber = { onEvent, onError, onRemoved };
  shared.subscribers.add(subscriber);

  return () => {
    const current = _activityStreams.get(key);
    if (!current) return;
    current.subscribers.delete(subscriber);
    if (current.subscribers.size > 0 || current.closeTimer) return;
    // a short grace period so a route change (unmount + immediate remount) reuses the
    // connection instead of tearing it down and paying the snapshot fetch again.
    current.closeTimer = setTimeout(() => {
      if (current.subscribers.size === 0) {
        current.source.close();
        _activityStreams.delete(key);
      }
    }, ACTIVITY_STREAM_CLOSE_GRACE_MS);
  };
}

// Spec phase-b/99 (ADR 0265): the org change stream. A frame names what changed, never the
// row — the page re-reads through its own route. `"reset"` means "the stream cannot say what
// you missed": every subscriber treats it as a match.
export interface ChangeFrame {
  kind: "request" | "repo" | "job";
  key: string;
  version: number;
}
export type ChangeStreamState = "live" | "down";

interface ChangeSubscriber {
  onFrame: (frame: ChangeFrame | "reset") => void;
  onState: (state: ChangeStreamState) => void;
}

// One `EventSource` per tab, shared by every page that subscribes, closed 5 s after the last
// one leaves — the same shape as `subscribeToActivity` above.
interface ChangeSharedStream {
  source: EventSource | null;
  state: ChangeStreamState;
  subscribers: Set<ChangeSubscriber>;
  closeTimer: ReturnType<typeof setTimeout> | null;
  reopenTimer: ReturnType<typeof setTimeout> | null;
}
let _changeStream: ChangeSharedStream | null = null;

function _openChangeSource(shared: ChangeSharedStream): void {
  // No `EventSource` (jsdom in the unit tests): stay `down`, so every page keeps its poll.
  if (typeof EventSource === "undefined") return;
  const source = new EventSource(`${BASE}/changes/stream`);
  shared.source = source;
  const setState = (state: ChangeStreamState) => {
    if (shared.source !== source) return;
    shared.state = state;
    shared.subscribers.forEach((s) => s.onState(state));
  };
  source.onopen = () => setState("live");
  source.onerror = () => {
    setState("down");
    // A network drop reconnects on its own (`retry: 3000`); an HTTP error closes the source
    // for good, so open a new one after the same 3 s.
    if (source.readyState === EventSource.CLOSED && shared.source === source && !shared.reopenTimer) {
      shared.reopenTimer = setTimeout(() => {
        shared.reopenTimer = null;
        if (_changeStream === shared) _openChangeSource(shared);
      }, 3000);
    }
  };
  source.addEventListener("change", (ev) => {
    try {
      const frame = JSON.parse((ev as MessageEvent).data) as ChangeFrame;
      shared.subscribers.forEach((s) => s.onFrame(frame));
    } catch {
      // malformed payload — ignore, the next frame or the fallback poll catches up
    }
  });
  source.addEventListener("reset", () => {
    shared.subscribers.forEach((s) => s.onFrame("reset"));
  });
}

export function subscribeToChanges(
  onFrame: (frame: ChangeFrame | "reset") => void,
  onState: (state: ChangeStreamState) => void
): () => void {
  if (!_changeStream) {
    _changeStream = { source: null, state: "down", subscribers: new Set(), closeTimer: null, reopenTimer: null };
    _openChangeSource(_changeStream);
  } else if (_changeStream.closeTimer) {
    clearTimeout(_changeStream.closeTimer);
    _changeStream.closeTimer = null;
  }
  const shared = _changeStream;
  const subscriber: ChangeSubscriber = { onFrame, onState };
  shared.subscribers.add(subscriber);
  onState(shared.state);

  return () => {
    shared.subscribers.delete(subscriber);
    if (shared.subscribers.size > 0 || shared.closeTimer) return;
    shared.closeTimer = setTimeout(() => {
      if (shared.subscribers.size > 0 || _changeStream !== shared) return;
      shared.source?.close();
      if (shared.reopenTimer) clearTimeout(shared.reopenTimer);
      _changeStream = null;
    }, ACTIVITY_STREAM_CLOSE_GRACE_MS);
  };
}

// unit U4 (ADR 0142 §6, VD11): polled by `Product.tsx::handleRerunUnderstanding` while a
// job is `queued`/`running`. `job_id`/`error` are the `jobs` table's own column names
// (`0001_baseline.py`, `db_sqlite.py::complete_job`), not invented here.
export function fetchJob(jobId: string): Promise<{ job_id: string; status: string; error?: string | null }> {
  return request(`/jobs/${jobId}`);
}

export function pauseJob(jobId: string): Promise<{ status: string }> {
  return request(`/jobs/${jobId}/pause`, { method: "POST" });
}

export function resumeJob(jobId: string): Promise<{ status: string }> {
  return request(`/jobs/${jobId}/resume`, { method: "POST" });
}

export function cancelJob(jobId: string): Promise<{ status: string }> {
  return request(`/jobs/${jobId}/cancel`, { method: "POST" });
}

export function fetchRun(runId: string): Promise<Run> {
  return request<Run>(`/runs/${runId}`);
}

export function fetchRunContext(runId: string): Promise<RunContextResponse> {
  return request<RunContextResponse>(`/runs/${runId}/context`);
}

export function fetchApprovals(
  status?: string,
  opts?: { assignedTo?: "me"; stale?: boolean },
): Promise<Approval[]> {
  const qs = new URLSearchParams();
  if (status) qs.set("status", status);
  if (opts?.assignedTo) qs.set("assigned_to", opts.assignedTo);
  if (opts?.stale !== undefined) qs.set("stale", String(opts.stale));
  const suffix = qs.toString() ? `?${qs}` : "";
  return request<Approval[]>(`/approvals${suffix}`);
}

// Open requests with no pending card: the Inbox's Pending tab lists them after the cards.
export function fetchInProgressRequests(): Promise<InProgressRequest[]> {
  return request<InProgressRequest[]>("/requests/in-progress");
}

// unit D3 — the staleness delta for a section_ratification approval (stale resolved row
// or a superseding pending gate).
export function fetchApprovalDelta(id: string): Promise<ApprovalDelta> {
  return request(`/approvals/${id}/delta`);
}

// `ratifiedPersonas` is only meaningful on a `level_1_decision` gate (unit D10,
// ADR 0100 §3): the signer's edited required-persona set. Omit it and the computed set
// stands. `workKind` (unit D15, ADR 0104 §5, spec phase-d/23 `tasks/03` step 7) is the
// signer's corrected kind label — omit it and the requester's own kind stands. A
// correction never re-runs `compute_required_personas` (ADR 0015).
export function approveApproval(
  id: string,
  ratifiedPersonas?: string[],
  workKind?: WorkKind,
  ratifiedRepos?: string[],
  ratifiedStages?: string[],
): Promise<Approval> {
  const body: {
    ratified_personas?: string[];
    work_kind?: WorkKind;
    ratified_repos?: string[];
    ratified_stages?: string[];
  } = {};
  if (ratifiedPersonas) body.ratified_personas = ratifiedPersonas;
  if (workKind) body.work_kind = workKind;
  // ADR 0177 §1: only sent when the signer changed the repo set; absent ⇒ the computed set stands.
  if (ratifiedRepos) body.ratified_repos = ratifiedRepos;
  // ADR 0269: same rule for the stage path — absent ⇒ the intake pass's proposal stands.
  if (ratifiedStages) body.ratified_stages = ratifiedStages;
  return request<Approval>(`/approvals/${id}/approve`, {
    method: "POST",
    ...(Object.keys(body).length
      ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : {}),
  });
}

// unit S5 (ADR 0035 amendment): a stakeholder other than the item's assignee marks it
// urgent, with a written reason. 400 if the reason is empty, 403 if the caller is the
// assignee. Not a self-declared priority.
export function raiseUrgency(
  approvalId: string,
  reason: string
): Promise<{ approval_id: string; urgency_raised_by: string; urgency_reason: string }> {
  return request(`/approvals/${approvalId}/urgency`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
}

export function rejectApproval(id: string, reason: string): Promise<Approval> {
  const form = new FormData();
  form.set("reason", reason);
  return request<Approval>(`/approvals/${id}/reject`, { method: "POST", body: form });
}

// unit D12 (ADR 0102 §1): the one entry point for all six verbs — approve/reject above
// stay untouched (they hit their own routes). `reason` is required server-side for
// reject/kill/recycle; `conditions` only matters for `approve_with_conditions`;
// `packetId` names the packet to regenerate for `recycle` (omit it to let the server
// resolve the packet recorded on the approval itself).
export function resolveDecision(
  id: string,
  decision: "approve" | "approve_with_conditions" | "reject" | "kill" | "hold" | "recycle",
  opts?: { reason?: string; conditions?: string[]; packetId?: string; answers?: string[] },
): Promise<Approval> {
  return request<Approval>(`/approvals/${id}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      decision,
      reason: opts?.reason,
      conditions: opts?.conditions,
      packet_id: opts?.packetId,
      // unit D16 (ADR 0108 §3, VD5): the clarifying-question answers, one per question,
      // for `approve` / `approve_with_conditions` on a `planning_question` gate.
      answers: opts?.answers,
    }),
  });
}

// --- Sessions & digests (Phase D spec 09, task 02) ------------------------

export function fetchSessions(): Promise<Session[]> {
  return request<Session[]>("/sessions");
}

export function fetchSession(sessionId: string): Promise<SessionDetail> {
  return request<SessionDetail>(`/sessions/${sessionId}`);
}

export function closeSession(sessionId: string): Promise<Session> {
  return request<Session>(`/sessions/${sessionId}/close`, { method: "POST" });
}

export function updateSessionDigest(sessionId: string, digestMarkdown: string): Promise<Session> {
  return request<Session>(`/sessions/${sessionId}/digest`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ digest_markdown: digestMarkdown }),
  });
}

export function fetchFileContext(path: string): Promise<FileContextResponse> {
  return request<FileContextResponse>(`/files/context?path=${encodeURIComponent(path)}`);
}

// --- Feature Dossiers (Phase D spec 06 task 02, D5/ADR 0022) --------------

// unit D15 (ADR 0104 §1/§2, VD11, spec phase-d/23 `tasks/02`): the route now takes the
// work request — `requestText`/`workKind` required, `prUrl` optional (a bug report or
// incident write-up is not a pull request).
export function openDossier(
  orgId: string,
  params: { requestText: string; workKind: WorkKind; prUrl?: string }
): Promise<Dossier> {
  return request<Dossier>(`/orgs/${orgId}/dossiers`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      request_text: params.requestText,
      work_kind: params.workKind,
      pr_url: params.prUrl || null,
    }),
  });
}

export function fetchDossier(dossierId: string): Promise<Dossier> {
  return request<Dossier>(`/dossiers/${dossierId}`);
}

// unit D8 (ADR 0094 §2): the blocks / seams / sections a dossier touches, each stamped
// `predicted` (written by the level-1 gate) or `actual` (written at close). Read-only.
export function fetchDossierTouches(
  dossierId: string,
  kind?: "predicted" | "actual",
): Promise<{ dossier_id: string; touches: DossierTouch[] }> {
  const q = kind ? `?kind=${kind}` : "";
  return request(`/dossiers/${dossierId}/touches${q}`);
}

// unit D8 (ADR 0094 §2): open the level-1 dispatch gate on the front of the dossier flow.
// Always creates a gate — there is no self-answer path. On approval the `predicted` touches
// and the version-stamped per-repo hand-offs are written.
export function openLevel1Decision(dossierId: string): Promise<Approval> {
  // Spec phase-b/54 (ADR 0182): the server derives the description from the dossier's own
  // request text — the body is empty. Submission already opens the first gate; this is the
  // re-open (legacy dossiers, resolved gates).
  return request(`/dossiers/${dossierId}/level-1`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
}

// ADR 0186: an org admin closes a request by hand without shipping it (recorded as a kill).
// ADR 0188 §3: `owedEvidence` is the owed list the dialog showed, `acknowledged` the tick — recorded, never a block.
export function closeDossier(
  dossierId: string,
  reason: string,
  owedEvidence: string[] = [],
  acknowledged = false,
): Promise<Dossier> {
  return request(`/dossiers/${dossierId}/close`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      reason,
      owed_evidence: owedEvidence,
      acknowledged_missing_evidence: acknowledged,
    }),
  });
}

// unit D8 (ADR 0094 §3): the stored per-repo hand-off, returned verbatim with its §05
// version stamp. 404 until the level-1 gate resolves.
export function fetchDossierHandoff(
  dossierId: string,
  connectionId: string,
): Promise<DossierHandoff> {
  return request(`/dossiers/${dossierId}/handoffs/${connectionId}`);
}

// phase-b/15 (unit S3, ADR 0050): persona slots are admin-assigned from the org roster,
// not self-claimed. Replaces claimDossierPersona / POST /dossiers/{id}/claim.
export function assignDossierPersona(
  dossierId: string,
  persona: string,
  userId: string
): Promise<{ dossier_id: string; persona: string; assigned_to: string }> {
  return request(`/dossiers/${dossierId}/assignments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ persona, user_id: userId }),
  });
}

// phase-b/17 (unit S6, ADR 0053): an admin turns a persona slot to auto for one feature.
// A standing delegation — recorded, revocable, attributed to the admin.
export function setAutoDelegation(
  dossierId: string,
  persona: string,
  modelRef?: string | null
): Promise<{ dossier_id: string; persona: string; enabled_by: string; enabled_at: string }> {
  return request(`/dossiers/${dossierId}/auto-delegations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ persona, model_ref: modelRef ?? null }),
  });
}

export function clearAutoDelegation(
  dossierId: string,
  persona: string
): Promise<{ dossier_id: string; persona: string; disabled: true }> {
  return request(`/dossiers/${dossierId}/auto-delegations/${persona}`, { method: "DELETE" });
}

// unit S4 (ADR 0037 / ADR 0062), unit S7 tasks/02: read wrapper for the existing GET
// route — the Inbox has no dossier-detail map to draw recommendations from, so each
// card fetches its own.
export function fetchRecommendations(approvalId: string): Promise<Recommendation[]> {
  return request(`/approvals/${approvalId}/recommendations`);
}

// unit S4 (ADR 0037 / ADR 0062): any org member attaches advice to a pending decision.
// Input, never a signature — it cannot satisfy the gate.
export function addRecommendation(
  approvalId: string,
  body: string
): Promise<{ id: string; approval_id: string; author_user_id: string; body: string }> {
  return request(`/approvals/${approvalId}/recommendations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
  });
}

// spec phase-b/60 (ADR 0189 §2): copy a recommendation into the request's learnings. A verb for
// the owning persona / admin; the recommendation itself is untouched.
export function promoteRecommendation(dossierId: string, recommendationId: string): Promise<{ id: string }> {
  return request(`/dossiers/${dossierId}/recommendations/${recommendationId}/promote`, { method: "POST" });
}

export function ratifyDossierSection(dossierId: string, section: string): Promise<Dossier> {
  return request<Dossier>(`/dossiers/${dossierId}/sections/${section}/ratify`, { method: "POST" });
}

// ADR 0258 §3: "Restart this step" — re-runs the step the last passed gate starts, only while stalled.
export function restartStalledStage(dossierId: string): Promise<{ stage_key: string; queued: number }> {
  return request(`/dossiers/${dossierId}/restart-stage`, { method: "POST" });
}

export function sendBackDossierSection(dossierId: string, section: string, reason: string): Promise<Dossier> {
  return request<Dossier>(`/dossiers/${dossierId}/sections/${section}/send-back`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
}

// unit D12 tasks/03/04 (ADR 0102 §4/§5): the advisory RICE score at the `feature_scope`
// gate, and the separate risk-score object it partly reads Impact from. `GET
// /api/dossiers/{id}` already carries the same two keys — this is for a standalone
// re-fetch (e.g. right after an edit or a re-score).
export function fetchFeatureScore(dossierId: string): Promise<FeatureScoreResponse> {
  return request(`/dossiers/${dossierId}/feature-score`);
}

// Re-derive Effort/Confidence/Impact fresh; Reach carries forward unchanged. Inserts a
// new version — never overwrites (VD6).
export function rescoreFeatureScore(dossierId: string): Promise<FeatureScoreResponse> {
  return request(`/dossiers/${dossierId}/feature-score/rescore`, { method: "POST" });
}

// A human edits one or more inputs; only the given fields are recorded `*_source:
// 'human'`. Reach has no derived value ever — this is the only way it is ever set.
export function editFeatureScore(
  dossierId: string,
  fields: { reach?: number; impact?: number; confidence?: number; effort?: number },
): Promise<FeatureScoreResponse> {
  return request(`/dossiers/${dossierId}/feature-score`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(fields),
  });
}

// ADR 0216 correction 2026-09-30 / ADR 0229 §1: add, change (`replace` from `oldUrl`) or
// remove one of a request's pull request links by hand.
export function setDossierPrUrl(
  dossierId: string,
  prUrl: string,
  action: "add" | "remove" | "replace" = "add",
  oldUrl?: string,
): Promise<Dossier> {
  return request(`/dossiers/${dossierId}/pr-url`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pr_url: prUrl, action, old_url: oldUrl ?? null }),
  });
}

// ADR 0230 §5: review one of the request's PR links again (re-posts the PR comment).
// Changes no link and reopens nothing; 409 while that PR's review is still running.
export function reviewPrAgain(dossierId: string, prUrl: string): Promise<{ job_id: string }> {
  return request(`/dossiers/${dossierId}/pr-reviews`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pr_url: prUrl }),
  });
}

// unit D10 (ADR 0099 §1): every typed packet for one subject (a dossier, today) —
// type, version, producer, signer and status. Read-only in this task.
export function fetchPackets(subjectType: string, subjectId: string): Promise<Packet[]> {
  return request(`/packets?subject_type=${subjectType}&subject_id=${subjectId}`);
}

// unit D10 (ADR 0099 §4): the required packets for a dossier — declared shape, owing
// persona, assignee, current packet — and the derived yellow label.
export function fetchRequiredPackets(dossierId: string): Promise<RequiredPacketsResponse> {
  return request(`/dossiers/${dossierId}/required-packets`);
}

// unit D10 (ADR 0099 §4, spec phase-d/19 `tasks/03` Step 2): declare a required packet
// absent. `reason` is mandatory — a blank reason is rejected server-side (400).
export function declarePacketAbsent(
  type: string,
  subjectId: string,
  reason: string,
): Promise<Packet> {
  return request(`/packets/absent`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ type, subject_id: subjectId, reason }),
  });
}

// unit D10 (ADR 0099 §5, spec phase-d/19 `tasks/07`): upload a packet the customer
// produced themselves. Creates a `draft` `customer_upload` packet; a bounded review
// stores a `usable｜thin｜missing_fields` verdict on its payload. Never signs — see
// `signPacket`. A document past the size bound is a 413.
export function uploadPacket(
  type: string,
  subjectId: string,
  document: Record<string, unknown>,
): Promise<Packet> {
  return request(`/packets/upload`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ type, subject_id: subjectId, document }),
  }, MODEL_CALL_TIMEOUT_MS);
}

// unit D10 (ADR 0035, ADR 0099 §5): the only call that moves a packet to `signed` — a
// human action, visibly separate from the shape-review verdict.
export function signPacket(packetId: string): Promise<Packet> {
  return request(`/packets/${packetId}/sign`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
}

// --- Notification preferences (Phase D spec 08, task 02) -----------------

export function fetchNotificationPreferences(): Promise<NotificationPreference[]> {
  return request<NotificationPreference[]>("/me/notification-preferences");
}

// A person's own name and job title (ADR 0181). Returns the same shape as GET /api/me.
export function updateMyProfile(profile: {
  first_name: string | null;
  last_name: string | null;
  job_title: string | null;
}): Promise<Me> {
  return request<Me>("/me/profile", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
}

export function updateNotificationPreference(
  eventType: string,
  channel: string,
  frequency: string
): Promise<NotificationPreference[]> {
  return request<NotificationPreference[]>("/me/notification-preferences", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ event_type: eventType, channel, frequency }),
  });
}

// --- Schedules (Phase 4 spec 03, task 04) ---------------------------------

export function fetchSchedules(): Promise<Schedule[]> {
  return request<Schedule[]>("/schedules");
}

export function setScheduleEnabled(scheduleId: string, enabled: boolean): Promise<Schedule> {
  return request<Schedule>(`/schedules/${scheduleId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
}

// --- Agent registry (Phase D spec 02) -------------------------------------

export function fetchAgents(): Promise<AgentCard[]> {
  return request<AgentCard[]>("/agents");
}

export function fetchAgent(name: string): Promise<AgentDetail> {
  return request<AgentDetail>(`/agents/${name}`);
}

export function setAgentEnabled(orgId: string, name: string, enabled: boolean): Promise<AgentCard> {
  return request<AgentCard>(`/orgs/${orgId}/agents/${name}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
}

// phase-b/46 (ADR 0171): the whole-repo critical-promise audit. Admin runs it; any member reads.
export interface AuditFinding {
  id: string;
  document: string;
  code_anchor: string;
  claim: string;
  why_critical: string;
}
export interface AuditReportDelta {
  previous_report_id: string;
  new: AuditFinding[];
  still_broken: AuditFinding[];
  resolved: AuditFinding[];
}
export interface AuditReport {
  report_id: string;
  run_id: string | null;
  repo_connection_id: string | null;
  created_at: string;
  report: string;
  findings: AuditFinding[];
  delta: AuditReportDelta | null;
}
export function runProductAudit(orgId: string, productId: string): Promise<{ job_ids: string[] }> {
  return request(`/orgs/${orgId}/products/${productId}/audit`, { method: "POST" });
}
export function fetchAuditReports(orgId: string, productId: string): Promise<AuditReport[]> {
  return request(`/orgs/${orgId}/products/${productId}/audit/reports`);
}
export function auditReportMarkdownUrl(orgId: string, productId: string, reportId: string): string {
  return `${BASE}/orgs/${orgId}/products/${productId}/audit/reports/${reportId}?format=markdown`;
}

// Known noise vs incidents (unit U8, ADR 0174, spec phase-b/48 tasks/02). Marks, recorded
// incidents and the log profile are a person's calls from this browser session — a PAT is refused.
export interface LogSignal {
  id: string;
  signature_hash: string;
  masked_template: string;
  service: string | null;
  exception_type: string | null;
  top_frame: string | null;
  state: "shown" | "known" | "fixed";
  first_seen: string;
  last_seen: string;
  marked_by: string | null;
  fixed_reference: string | null;
}
export interface RecordedIncident {
  id: string;
  title: string;
  incident_date: string;
  severity: string | null;
  summary: string | null;
}
export interface LogProfile {
  watch_terms: { pattern: string; why: string }[];
  line_start_regex: string;
  json_keys: Record<string, string[]>;
  severity_map: Record<string, string>;
}
const JSON_HEADERS = { "Content-Type": "application/json" };
export function fetchLogSignals(productId: string): Promise<LogSignal[]> {
  return request(`/products/${productId}/signals`);
}
export function markLogSignal(
  productId: string,
  signalId: string,
  body: { state: "known" | "fixed"; fixed_reference?: string; echo_to_section_11?: boolean },
): Promise<LogSignal> {
  return request(`/products/${productId}/signals/${signalId}/state`, {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify(body),
  });
}
export function fetchIncidentCandidates(productId: string): Promise<LogSignal[]> {
  return request(`/products/${productId}/incident-candidates`);
}
export function recordIncident(
  productId: string,
  body: { title: string; severity?: string; summary?: string; files?: string[]; signal_id?: string },
): Promise<RecordedIncident> {
  return request(`/products/${productId}/incidents`, {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify(body),
  });
}
export function fetchFound(productId: string): Promise<{ candidates: LogSignal[]; incidents: RecordedIncident[] }> {
  return request(`/products/${productId}/found`);
}
export function fetchLogProfile(productId: string): Promise<{ profile: LogProfile | null }> {
  return request(`/products/${productId}/log-profile`);
}
export function draftLogProfile(productId: string): Promise<{ draft: LogProfile }> {
  return request(`/products/${productId}/log-profile/draft`, { method: "POST" });
}
export function confirmLogProfile(productId: string, profile: LogProfile): Promise<{ profile: LogProfile }> {
  return request(`/products/${productId}/log-profile`, {
    method: "PUT",
    headers: JSON_HEADERS,
    body: JSON.stringify({ profile }),
  });
}
