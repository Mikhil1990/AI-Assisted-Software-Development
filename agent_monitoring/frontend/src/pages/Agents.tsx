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
import { agentLabel } from "../copy";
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
      toast(`${agentLabel(agent.name)} ${updated.enabled ? "turned on" : "turned off"}`, updated.enabled ? "success" : "info");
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
          <Link to={`/orgs/${identity.org_id}/agents/${agent.name}`}>{agentLabel(agent.name)}</Link>
        </h2>
        <label className="agent-toggle">
          <span className="toggle">
            <input type="checkbox" checked={agent.enabled} disabled={busy} onChange={handleToggle} />
            <span className="toggle-track" />
          </span>
          {agent.enabled ? "On" : "Off"}
        </label>
      </div>
      <p className="hint">
        Runs on <code>{agent.provider}{agent.model ? ` / ${agent.model}` : ""}</code>
      </p>
      <div className="agent-tile-links">
        {agent.architecture_blocks_link && (
          <span className="hint">
            What it reads and writes: <code>{agent.architecture_blocks_link}</code>
          </span>
        )}
        {agent.hitl_rows.length > 0 && (
          <span className="hint">
            Asks a person to decide in {agent.hitl_rows.length}{" "}
            {agent.hitl_rows.length === 1 ? "situation" : "situations"}
          </span>
        )}
        <Link to={`/orgs/${identity.org_id}/?agent=${agent.name}`} className="hint">
          Recent work →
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
        description="The agents working on your product. Turning one off stops it running — anything that asks for it is refused rather than queued."
      />
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : agents.length === 0 ? (
        <EmptyState title="No agents" message="No agents are set up for this deployment yet." icon={<Bot size={18} />} />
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
            <span>{agentLabel(agent.name)}</span>
          </>
        }
        description={
          <>
            Model: <code>{agent.provider}{agent.model ? ` / ${agent.model}` : ""}</code>
            {" · "}
            {agent.enabled ? "On" : "Off"}
            {/* The HITL row numbers index docs/product/hitl-decision-model.md — a
                reference for us, meaningless to a reader, so only the count shows. */}
            {agent.hitl_rows.length > 0 && (
              <>
                {" · asks a person to decide in "}
                {agent.hitl_rows.length} {agent.hitl_rows.length === 1 ? "situation" : "situations"}
              </>
            )}
          </>
        }
      />

      <h2>
        Recent work <span className="count-pill">{agent.recent_runs.length}</span>
      </h2>
      <div className="table-card">
        {agent.recent_runs.length === 0 ? (
          <EmptyState message="This agent has not done anything yet." />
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
