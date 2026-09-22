// Agents as visible actors (ADR 0162 principle 5): each card is the agent's identity, one line on
// what it does, whether it is running or what it last did, and its on/off switch. Provider, model
// and the doc links sit behind "Details". The switch is not admin-gated, exactly as before — the
// server only checks membership.
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ChevronDown } from "lucide-react";
import { fetchAgent, fetchAgents, setAgentEnabled } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { Reveal } from "../components/card-parts";
import { WorkRow, WorkStateBadge, elapsed, runAsWorkItem, workState } from "../components/WorkRow";
import { useToast } from "../components/Toast";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { AgentAvatar, agentIdentity, canonicalAgent } from "../agentIdentity";
import { useActivityFeed, useNow } from "../hooks/useActivityFeed";
import { relativeTime } from "../format";
import { useIdentity } from "../identity";
import type { ActivityItem, AgentCard, AgentDetail, UnifiedStatus } from "../types";

const IN_FLIGHT: UnifiedStatus[] = ["queued", "running", "waiting_on_human", "paused"];

// What an agent is doing now, or did last, from the feed the page already loaded. `null` when
// the feed has not loaded or failed — never "nothing", because a failed read is not a quiet agent.
function ActivityLine({ item, now }: { item: ActivityItem | undefined; now: number }) {
  if (!item) return <p className="m-0 text-sm text-faint">No recent runs.</p>;
  const running = IN_FLIGHT.includes(item.unified_status);
  const state = workState(item.unified_status, { hasRun: !!item.run_id });
  return (
    <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
      <WorkStateBadge state={state} />
      <span>
        {running ? `Started ${elapsed(item.started_at, now)} ago` : relativeTime(item.started_at)}
        {item.repo ? ` · on ${item.repo}` : ""}
      </span>
    </p>
  );
}

function AgentTile({
  agent,
  latest,
  feedReady,
  now,
  onToggled,
}: {
  agent: AgentCard;
  latest: ActivityItem | undefined;
  feedReady: boolean;
  now: number;
  onToggled: (a: AgentCard) => void;
}) {
  const identity = useIdentity();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const { name, does } = agentIdentity(agent.name);

  async function handleToggle() {
    setBusy(true);
    try {
      const updated = await setAgentEnabled(identity.org_id, agent.name, !agent.enabled);
      // The route returns the settings row (`agent_name`, `enabled`), not an agent card, so the
      // merge is keyed on this tile's own name.
      onToggled({ ...agent, enabled: updated.enabled });
      toast(`${name} turned ${updated.enabled ? "on" : "off"}`, updated.enabled ? "success" : "info");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not update this agent", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4 shadow-1">
      {/* Icon + identity are one group so the group (not the description alone) competes
          with the on/off note for width: below 640px the group takes a full line and the
          note wraps below it, instead of the note (shrink-0) starving the description into
          a ~10-character column. Desktop pixels are unchanged. */}
      <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
        <div className="flex min-w-0 flex-1 items-start gap-3 max-sm:basis-full">
          <AgentAvatar action={agent.name} />
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <h3 className="m-0 text-md font-semibold leading-tight text-fg">
              <Link to={`/orgs/${identity.org_id}/agents/${agent.name}`} className="no-underline hover:underline">
                {name}
              </Link>
            </h3>
            {does && <p className="m-0 text-sm text-muted">{does}</p>}
          </div>
        </div>
        {/* Turning an agent off is org configuration, so it is admin-only (ADR 0166, amending
            ADR 0045's scope list). A member sees the state in words, with no dead control.
            The server does not yet refuse a member's request (backlog.md), so this gate
            is not the boundary. */}
        {identity.role === "admin" ? (
          <label className="flex shrink-0 items-center gap-2 text-sm text-muted">
            <Switch
              aria-label={`${name} on or off`}
              checked={agent.enabled}
              disabled={busy}
              onChange={handleToggle}
            />
            {agent.enabled ? "On" : "Off"}
          </label>
        ) : (
          <span className="shrink-0 text-sm text-muted">
            {agent.enabled ? "On" : "Off"} · an admin can change this
          </span>
        )}
      </div>

      {feedReady && (agent.enabled || latest) ? (
        <ActivityLine item={latest} now={now} />
      ) : !agent.enabled ? (
        <p className="m-0 text-sm text-faint">Turned off — it will not be asked to run.</p>
      ) : null}

      <Reveal label="Details">
        <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
          <dt className="text-muted">Runs on</dt>
          <dd className="m-0 text-fg">
            <code>
              {agent.provider}
              {agent.model ? ` / ${agent.model}` : ""}
            </code>
          </dd>
          {agent.architecture_blocks_link && (
            <>
              <dt className="text-muted">Reads and writes</dt>
              <dd className="m-0 text-fg">
                <code>{agent.architecture_blocks_link}</code>
              </dd>
            </>
          )}
          {agent.hitl_rows.length > 0 && (
            <>
              <dt className="text-muted">Asks a person</dt>
              <dd className="m-0 text-fg">
                in {agent.hitl_rows.length} situation{agent.hitl_rows.length === 1 ? "" : "s"}
              </dd>
            </>
          )}
        </dl>
        <Link to={`/orgs/${identity.org_id}/activity?agent=${agent.name}`} className="text-sm">
          Recent work →
        </Link>
      </Reveal>
    </li>
  );
}

export default function Agents() {
  const [agents, setAgents] = useState<AgentCard[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const feed = useActivityFeed();
  const now = useNow();

  useEffect(() => {
    fetchAgents()
      .then(setAgents)
      .catch(setError)
      .finally(() => setLoading(false));
  }, []);

  // Newest run per agent, mapping each activity `action` to its registry agent.
  const latestByAgent = useMemo(() => {
    const out = new Map<string, ActivityItem>();
    for (const item of feed.items) {
      const key = canonicalAgent(item.action);
      if (!key) continue;
      const prev = out.get(key);
      if (!prev || item.started_at > prev.started_at) out.set(key, item);
    }
    return out;
  }, [feed.items]);

  const feedReady = !feed.loading && !feed.error;
  const running = agents.filter((a) => {
    const l = latestByAgent.get(a.name);
    return l?.unified_status === "running";
  }).length;
  const off = agents.filter((a) => !a.enabled).length;

  return (
    <div className="flex max-w-[1180px] flex-col gap-5">
      <h1 className="m-0 text-2xl font-semibold text-fg">Agents</h1>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : agents.length === 0 && !error ? (
        <p className="m-0 text-sm text-muted">No agents are registered.</p>
      ) : (
        <>
          <p className="m-0 text-sm text-muted">
            {agents.length} agents{feedReady ? ` · ${running} running now` : ""} · {off} turned off
          </p>
          <ul className="m-0 grid list-none grid-cols-1 gap-3 p-0 md:grid-cols-2 xl:grid-cols-3">
            {agents.map((a) => (
              <AgentTile
                key={a.name}
                agent={a}
                latest={latestByAgent.get(a.name)}
                feedReady={feedReady}
                now={now}
                onToggled={(u) => setAgents((prev) => prev.map((x) => (x.name === u.name ? { ...x, ...u } : x)))}
              />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

export function AgentDetailPage() {
  const { name } = useParams<{ name: string }>();
  const identity = useIdentity();
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  const now = useNow();

  useEffect(() => {
    if (!name) return;
    fetchAgent(name).then(setAgent).catch(setError);
  }, [name]);

  if (error) return <ErrorState error={error} />;
  if (!agent) return <Loading />;

  const { name: label, does } = agentIdentity(agent.name);
  const items = agent.recent_runs.map(runAsWorkItem);

  return (
    <div className="flex max-w-[960px] flex-col gap-5">
      <Link to={`/orgs/${identity.org_id}/agents`} className="inline-flex items-center gap-1 text-sm text-muted no-underline hover:text-fg hover:no-underline">
        <ChevronDown className="size-3.5 rotate-90" aria-hidden />
        Agents
      </Link>
      <header className="flex flex-wrap items-center gap-3">
        <AgentAvatar action={agent.name} />
        <h1 className="m-0 text-xl font-semibold text-fg">{label}</h1>
        <Badge tone={agent.enabled ? "success" : "neutral"}>{agent.enabled ? "On" : "Off"}</Badge>
      </header>
      {does && <p className="m-0 text-sm text-muted">{does}</p>}

      <section className="flex flex-col gap-2" aria-label="Recent results">
        <h2 className="m-0 text-md font-semibold text-fg">Recent results</h2>
        {items.length === 0 ? (
          <p className="m-0 text-sm text-muted">This agent has not done anything yet.</p>
        ) : (
          <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-lg border border-border bg-surface p-0 shadow-1">
            {items.map((item, i) => (
              <WorkRow
                key={item.id}
                item={item}
                orgId={identity.org_id}
                now={now}
                detail={agent.recent_runs[i].error ?? (agent.recent_runs[i].pr_number ? `Pull request #${agent.recent_runs[i].pr_number}` : null)}
              />
            ))}
          </ul>
        )}
      </section>

      <Reveal label="Details">
        <p className="m-0 text-sm text-fg">
          Runs on{" "}
          <code>
            {agent.provider}
            {agent.model ? ` / ${agent.model}` : ""}
          </code>
          {agent.hitl_rows.length > 0
            ? ` · asks a person in ${agent.hitl_rows.length} situation${agent.hitl_rows.length === 1 ? "" : "s"}`
            : ""}
        </p>
        {agent.architecture_blocks_link && (
          <p className="m-0 text-sm text-muted">
            Reads and writes: <code>{agent.architecture_blocks_link}</code>
          </p>
        )}
      </Reveal>
    </div>
  );
}
