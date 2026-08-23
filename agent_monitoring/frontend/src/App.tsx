import { useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ApiError, fetchMe, loginUrl } from "./api";
import Nav from "./components/Nav";
import ErrorState from "./components/ErrorState";
import { IdentityContext } from "./identity";
import Agents, { AgentDetailPage } from "./pages/Agents";
import Dashboard from "./pages/Dashboard";
import RunList from "./pages/RunList";
import RunDetail from "./pages/RunDetail";
import Approvals from "./pages/Approvals";
import Settings from "./pages/Settings";
import type { Me } from "./types";

type BootStatus = "loading" | "ready" | "signed-out" | "error";

function SignInScreen() {
  return (
    <div className="app-shell">
      <div className="permission-state sign-in-screen">
        <h1>Agent Monitoring</h1>
        <p>Sign in to see your organization&apos;s runs and approvals.</p>
        <a className="sign-in-button" href={loginUrl()}>
          Sign in
        </a>
      </div>
    </div>
  );
}

export default function App() {
  // Every page waits on the resolved identity before rendering (task 03 step 1) — the
  // SPA never assumes a session exists just because it's `hosted` mode, and in `local`
  // mode this always resolves (agent_monitoring/auth.py never 401s there).
  const [me, setMe] = useState<Me | null>(null);
  const [status, setStatus] = useState<BootStatus>("loading");
  const [bootError, setBootError] = useState<unknown>(null);

  useEffect(() => {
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
  }, []);

  if (status === "loading") {
    return (
      <div className="app-shell">
        <p>Loading…</p>
      </div>
    );
  }
  if (status === "signed-out") {
    return <SignInScreen />;
  }
  if (status === "error") {
    return (
      <div className="app-shell">
        <ErrorState error={bootError} />
      </div>
    );
  }

  return (
    // basename="/app" matches where agent_monitoring/api.py mounts this build
    // (StaticFiles at /app) — see vite.config.ts's `base` option for the asset-URL half
    // of the same requirement.
    <BrowserRouter basename="/app">
      <IdentityContext.Provider value={me}>
        <div className="app-shell">
          <Nav />
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/runs" element={<RunList />} />
            <Route path="/runs/:runId" element={<RunDetail />} />
            <Route path="/approvals" element={<Approvals />} />
            <Route path="/agents" element={<Agents />} />
            <Route path="/agents/:name" element={<AgentDetailPage />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </div>
      </IdentityContext.Provider>
    </BrowserRouter>
  );
}
