import { Suspense, lazy, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useParams } from "react-router-dom";
import { ApiError, fetchMe, loginUrl, switchOrg } from "./api";
import AppShell, { PAGE } from "./components/AppShell";
import ErrorState from "./components/ErrorState";
import Loading from "./components/Loading";
import { ToastProvider } from "./components/Toast";
import { BrandMark } from "./components/ui/brand-mark";
import { IdentityContext, SetIdentityContext, type OrgIdentity } from "./identity";
import Home from "./pages/Home";

// Code-split every route except the landing one (Home, ADR 0163). These were all eagerly
// imported, so a cold load downloaded and parsed every screen in the app — settings,
// dossiers, session detail — before it could paint the one the user asked for. Home
// stays eager on purpose: lazy-loading the default route would only move the waterfall.
const Activity = lazy(() => import("./pages/Activity"));
const Agents = lazy(() => import("./pages/Agents"));
const AgentDetailPage = lazy(() =>
  import("./pages/Agents").then((m) => ({ default: m.AgentDetailPage }))
);
const RunDetail = lazy(() => import("./pages/RunDetail"));
const Approvals = lazy(() => import("./pages/Approvals"));
const DossierPage = lazy(() => import("./pages/Dossier"));
const VisionSectionsPage = lazy(() => import("./pages/VisionSections"));
const Product = lazy(() => import("./pages/Product"));
const Settings = lazy(() => import("./pages/Settings"));
const Sessions = lazy(() => import("./pages/Sessions"));
const SessionDetail = lazy(() => import("./pages/SessionDetail"));
const Help = lazy(() => import("./pages/Help"));
const DelegatedConnect = lazy(() =>
  import("./components/ConnectCloud").then((m) => ({ default: m.DelegatedConnect }))
);
import type { Me } from "./types";

type BootStatus = "loading" | "ready" | "signed-out" | "error";

// unit R14 (ADR 0082 §3): a delegation link — `/app/?delegation_token=…&org=…&cloud=…` —
// carries a signed single-purpose capability for one cloud grant, opened by someone with
// no account. When it is present we render the delegate's view *instead of* the
// authenticated shell, before `fetchMe` ever runs, so a delegate never hits the sign-in
// screen (tasks/02 Step 5: no login funnel). `org`/`cloud` are not secret — the server
// re-checks them against the signed token; the token is the only credential.
function readDelegation(): { token: string; orgId: string; cloud: string } | null {
  const q = new URLSearchParams(window.location.search);
  const token = q.get("delegation_token");
  const orgId = q.get("org");
  const cloud = q.get("cloud");
  return token && orgId && cloud ? { token, orgId, cloud } : null;
}

// A founder-link consume with a verified email that doesn't match the token's target
// (unit P8, ADR 0091 §2, spec phase-b/36 tasks/02) falls through to an ordinary sign-in
// rather than founding anything — surfaced here so the signer knows to use the invited
// address instead of silently landing on the waiting screen with no explanation.
function readFounderError(): string | null {
  return new URLSearchParams(window.location.search).get("founder_error");
}

function FounderErrorNotice({ code }: { code: string }) {
  if (code !== "email_mismatch") return null;
  return (
    <p className="m-0 border-b border-danger-border bg-danger-soft px-4 py-2 text-center text-sm text-danger" role="alert">
      That founder link was sent to a different email address. Sign in with the address
      the invite was sent to.
    </p>
  );
}

// The sign-in and waiting screens share one card (they render before the shell exists).
const SCREEN =
  "grid min-h-screen place-items-center bg-[radial-gradient(600px_320px_at_50%_-80px,color-mix(in_srgb,var(--accent)_7%,transparent),transparent_70%),radial-gradient(520px_300px_at_82%_-60px,color-mix(in_srgb,var(--accent-2)_7%,transparent),transparent_70%)] bg-bg";
const CARD = "w-[min(400px,90vw)] rounded-lg border border-border bg-surface px-8 py-9 text-center shadow-3";
const TITLE = "m-0 mb-1.5 bg-[image:var(--brand-gradient)] bg-clip-text text-xl font-extrabold tracking-tight text-transparent";
const COPY = "m-0 mb-5 text-sm text-muted";
const SIGN_IN =
  "inline-flex w-full items-center justify-center gap-1.5 rounded-pill bg-accent px-5 py-2 text-base font-semibold text-on-accent no-underline transition-colors hover:bg-accent-hover hover:no-underline";

function SignInScreen() {
  return (
    <div className={SCREEN}>
      <div className={CARD}>
        <BrandMark size={22} className="mx-auto mb-4 size-10 rounded-[10px]" />
        <h1 className={TITLE}>VyomGrid</h1>
        <p className={COPY}>Sign in to see your organization&apos;s runs and approvals.</p>
        <a className={SIGN_IN} href={loginUrl()}>
          Sign in
        </a>
      </div>
    </div>
  );
}

// Org founding is founder-link-only (ADR 0091) — a sign-in with no founder-link token
// creates a user account with zero org memberships, and the only way in is for an
// existing org admin to add that email. This screen replaces the org-scoped app shell
// for exactly that state, ahead of App.tsx's boot-into-org routing (task 01 step 5), and
// short-polls `GET /api/me` so the user lands in the app the moment they're added,
// without a manual reload.
const WAITING_POLL_MS = 10_000;

function WaitingForOrgScreen({ onJoined }: { onJoined: (me: Me) => void }) {
  useEffect(() => {
    const interval = setInterval(() => {
      fetchMe()
        .then((me) => {
          if (me.orgs.length === 0) return;
          // `me.org_id` is still `null` here: the *cookie* only gains an org at mint
          // time (auth.py::create_session_token), and this poll is running the exact
          // session minted before any org existed. switch-org re-mints it against the
          // now-real membership so `identity.org_id` is non-null everywhere downstream,
          // the same re-mint `OrgShell` already relies on for a deep link (above).
          return switchOrg(me.orgs[0].id).then(onJoined);
        })
        .catch(() => {
          // A transient poll failure (offline, momentary 5xx) is not worth surfacing —
          // the next tick tries again.
        });
    }, WAITING_POLL_MS);
    return () => clearInterval(interval);
  }, [onJoined]);

  return (
    <div className={SCREEN}>
      <div className={CARD}>
        <BrandMark size={22} className="mx-auto mb-4 size-10 rounded-[10px]" />
        <h1 className={TITLE}>Waiting for an invite</h1>
        <p className={COPY}>You&apos;re signed in, but not on a team yet. Ask your team&apos;s admin to add you.</p>
      </div>
    </div>
  );
}

// The `:orgId` in the URL is a display/deep-link concern, never an independent
// authorization boundary (task 02 Before-you-start #2) — it must always be kept in
// sync with `identity.org_id`, the org the session is actually scoped to. A deep link
// minted for a different org silently switches the session (if the caller is a member)
// or renders permission-denied, rather than ever loading the wrong org's data.
//
// After a successful switch, a full reload (not a partial in-place refetch) picks up
// the new org everywhere — the nav's org switcher relies on this same path (Before-you-
// start #5).
function OrgShell({ me }: { me: OrgIdentity }) {
  const { orgId } = useParams<{ orgId: string }>();
  const mismatched = orgId !== undefined && orgId !== me.org_id;
  const [switchError, setSwitchError] = useState<unknown>(null);

  useEffect(() => {
    if (!mismatched || !orgId) return;
    switchOrg(orgId)
      .then(() => {
        window.location.href = `/app/orgs/${orgId}/`;
      })
      .catch(setSwitchError);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orgId, mismatched]);

  if (switchError) return <ErrorState error={switchError} />;
  if (mismatched) return <Loading />;

  return <Outlet />;
}

export default function App() {
  // Every page waits on the resolved identity before rendering (task 03 step 1). Every
  // `/api/*` request authenticates through the hosted boundary (phase-b/12); a request
  // with no valid session cookie gets a 401 and the SPA renders <SignInScreen />.
  const [me, setMe] = useState<Me | null>(null);
  const [status, setStatus] = useState<BootStatus>("loading");
  const [bootError, setBootError] = useState<unknown>(null);

  // unit R14 — resolved once, from the URL. A delegation link bypasses the whole
  // authenticated boot: there is no account to resolve.
  const [delegation] = useState(readDelegation);
  const [founderError] = useState(readFounderError);

  useEffect(() => {
    if (delegation) return;
    fetchMe()
      .then((identity) => {
        setMe(identity);
        setStatus("ready");
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) {
          setStatus("signed-out");
        } else {
          setBootError(e);
          setStatus("error");
        }
      });
  }, [delegation]);

  if (delegation) {
    return (
      <ToastProvider>
        <Suspense fallback={<Loading />}>
          <DelegatedConnect
            token={delegation.token}
            orgId={delegation.orgId}
            cloud={delegation.cloud}
          />
        </Suspense>
      </ToastProvider>
    );
  }

  if (status === "loading") {
    return (
      <div className={PAGE}>
        <Loading />
      </div>
    );
  }
  if (status === "signed-out") {
    return (
      <>
        {founderError && <FounderErrorNotice code={founderError} />}
        <SignInScreen />
      </>
    );
  }
  if (status === "error") {
    return (
      <div className={PAGE}>
        <ErrorState error={bootError} />
      </div>
    );
  }

  const identity = me as Me;

  // A waiting user (ADR 0091: zero org memberships) never reaches the org-scoped
  // routes below — `identity.org_id` is `null` here and `Navigate to={`/orgs/${identity.org_id}/`}`
  // would otherwise send them to a literal "/orgs/null/" route.
  if (identity.orgs.length === 0) {
    return (
      <>
        {founderError && <FounderErrorNotice code={founderError} />}
        <WaitingForOrgScreen onJoined={setMe} />
      </>
    );
  }
  // Safe past the check above: zero orgs is the only case where the server sends a
  // null org_id/role (ADR 0091), and `WaitingForOrgScreen` re-mints the session via
  // switch-org before ever handing back a non-empty `orgs` list.
  const orgIdentity = identity as OrgIdentity;

  return (
    // basename="/app" matches where agent_monitoring/api.py mounts this build
    // (StaticFiles at /app) — see vite.config.ts's `base` option for the asset-URL half
    // of the same requirement.
    <BrowserRouter basename="/app">
      <IdentityContext.Provider value={orgIdentity}>
        <SetIdentityContext.Provider value={setMe}>
        <ToastProvider>
          <AppShell>
<Suspense fallback={<Loading />}>
                <Routes>
                  <Route path="/" element={<Navigate to={`/orgs/${orgIdentity.org_id}/`} replace />} />
                  {/* Help sits OUTSIDE the /orgs/:orgId shell on purpose: it needs no org
                      role and must open for an org with nothing connected yet, which is
                      exactly the state someone is in when they go looking for help. */}
                  <Route path="/help" element={<Navigate to="/help/getting-started" replace />} />
                  <Route path="/help/:slug" element={<Help />} />
                  <Route path="/orgs/:orgId" element={<OrgShell me={orgIdentity} />}>
                    <Route index element={<Home />} />
                    <Route path="activity" element={<Activity />} />
                    <Route path="runs/:runId" element={<RunDetail />} />
                    <Route path="approvals" element={<Approvals />} />
                    <Route path="product" element={<Product />} />
                    <Route path="agents" element={<Agents />} />
                    <Route path="agents/:name" element={<AgentDetailPage />} />
                    <Route path="settings" element={<Settings />} />
                    <Route path="settings/:section" element={<Settings />} />
                    <Route path="dossiers/:dossierId" element={<DossierPage />} />
                    <Route path="repos/:repoId/vision-sections" element={<VisionSectionsPage />} />
                    <Route path="sessions" element={<Sessions />} />
                    <Route path="sessions/:sessionId" element={<SessionDetail />} />
                  </Route>
                  <Route path="*" element={<Navigate to={`/orgs/${orgIdentity.org_id}/`} replace />} />
                </Routes>
                </Suspense>
          </AppShell>
        </ToastProvider>
        </SetIdentityContext.Provider>
      </IdentityContext.Provider>
    </BrowserRouter>
  );
}
