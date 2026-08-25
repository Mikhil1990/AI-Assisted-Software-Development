import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bot } from "lucide-react";
import { fetchAgent, fetchAgents, setAgentEnabled } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import StatusBadge from "../components/StatusBadge";
import { PageHeader } from "../components/ui";
import { useToast } from "../components/Toast";
import { relativeTime } from "../format";
import { useIdentity } from "../identity";
import type { AgentCard, AgentDetail } from "../types";

// No prose description is rendered here (D1) — every card links out to the
// architecture-blocks narrative page and the HITL doc rather than restating what an
// agent does.
function AgentTile({ agent, onToggled }: { agent: AgentCard; onToggled: (a: AgentCard) => void }) {
  const identity = useIdentity();
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  async function handleToggle() {
    setBusy(true);
    try {
      const updated = await setAgentEnabled(identity.org_id, agent.name, !agent.enabled);
      toast(`${agent.name.replace(/_/g, " ")} ${updated.enabled ? "enabled" : "disabled"}`, updated.enabled ? "success" : "info");
      onToggled(updated);
    } catch (e) {
      toast(String(e instanceof Error ? e.message : e), "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card agent-tile">
      <div className="agent-tile-header">
        <h2>
          <span className="agent-icon">
            <Bot size={14} />
          </span>
          <Link to={`/orgs/${identity.org_id}/agents/${agent.name}`}>{agent.name.replace(/_/g, " ")}</Link>
        </h2>
        <label className="agent-toggle">
          <span className="toggle">
            <input type="checkbox" checked={agent.enabled} disabled={busy} onChange={handleToggle} />
            <span className="toggle-track" />
          </span>
          {agent.enabled ? "Enabled" : "Disabled"}
        </label>
      </div>
      <p className="hint">
        Model: <code>{agent.provider}{agent.model ? ` / ${agent.model}` : ""}</code>
      </p>
      <div className="agent-tile-links">
        <span className="hint">
          What it reads/writes:{" "}
          {agent.architecture_blocks_link ? <code>{agent.architecture_blocks_link}</code> : "no architecture page yet"}
        </span>
        {agent.hitl_rows.length > 0 && <span className="hint">HITL rows: {agent.hitl_rows.join(", ")}</span>}
        <Link to={`/orgs/${identity.org_id}/?agent=${agent.name}`} className="hint">
          Recent runs →
        </Link>
      </div>
    </div>
  );
}

export default function Agents() {
  const [agents, setAgents] = useState<AgentCard[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchAgents()
      .then(setAgents)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  function handleToggled(updated: AgentCard) {
    setAgents((prev) => prev.map((a) => (a.name === updated.name ? { ...a, ...updated } : a)));
  }

  return (
    <div>
      <PageHeader
        title="Agents"
        description="The six-agent loop registered in this deployment. Disabling an agent makes its jobs fail fast with a 403."
      />
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : agents.length === 0 ? (
        <EmptyState title="No agents" message="No agents registered yet." icon={<Bot size={18} />} />
      ) : (
        <div className="agent-grid">
          {agents.map((a) => (
            <AgentTile key={a.name} agent={a} onToggled={handleToggled} />
          ))}
        </div>
      )}
    </div>
  );
}

export function AgentDetailPage() {
  const identity = useIdentity();
  const { name } = useParams<{ name: string }>();
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!name) return;
    setLoading(true);
    setError(null);
    fetchAgent(name)
      .then(setAgent)
      .catch(setError)
      .finally(() => setLoading(false));
  }, [name]);

  if (loading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  if (!agent) return null;

  return (
    <div>
      <PageHeader
        title={
          <>
            <span className="agent-icon">
              <Bot size={16} />
            </span>
            <span style={{ textTransform: "capitalize" }}>{agent.name.replace(/_/g, " ")}</span>
          </>
        }
        description={
          <>
            Model: <code>{agent.provider}{agent.model ? ` / ${agent.model}` : ""}</code>
            {" · "}
            {agent.enabled ? "Enabled" : "Disabled"}
            {agent.hitl_rows.length > 0 && <> · HITL rows: {agent.hitl_rows.join(", ")} (see {agent.hitl_doc})</>}
          </>
        }
      />

      <h2>
        Recent runs <span className="count-pill">{agent.recent_runs.length}</span>
      </h2>
      <div className="table-card">
        {agent.recent_runs.length === 0 ? (
          <EmptyState message="No runs recorded yet." />
        ) : (
          <table>
            <thead>
              <tr>
                <th>Repo</th>
                <th>PR</th>
                <th>Status</th>
                <th>Started</th>
              </tr>
            </thead>
            <tbody>
              {agent.recent_runs.map((run) => (
                <tr key={run.run_id}>
                  <td>
                    <Link to={`/orgs/${identity.org_id}/runs/${run.run_id}`} className="cell-primary">
                      {run.repo}
                    </Link>
                  </td>
                  <td className="cell-muted">{run.pr_number ? `#${run.pr_number}` : "—"}</td>
                  <td>
                    <StatusBadge status={run.status} />
                  </td>
                  <td className="cell-muted num" title={new Date(run.started_at).toLocaleString()}>
                    {relativeTime(run.started_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
