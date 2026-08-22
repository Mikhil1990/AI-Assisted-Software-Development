import { BrowserRouter, Route, Routes } from "react-router-dom";
import Nav from "./components/Nav";
import Dashboard from "./pages/Dashboard";
import RunList from "./pages/RunList";
import RunDetail from "./pages/RunDetail";
import Approvals from "./pages/Approvals";

export default function App() {
  return (
    // basename="/app" matches where agent_monitoring/api.py mounts this build
    // (StaticFiles at /app) — see vite.config.ts's `base` option for the asset-URL half
    // of the same requirement.
    <BrowserRouter basename="/app">
      <div className="app-shell">
        <Nav />
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/runs" element={<RunList />} />
          <Route path="/runs/:runId" element={<RunDetail />} />
          <Route path="/approvals" element={<Approvals />} />
        </Routes>
      </div>
    </BrowserRouter>
  );
}
