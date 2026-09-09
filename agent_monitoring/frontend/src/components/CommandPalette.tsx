import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bot, FolderGit2, Inbox, Play, Search, Timer } from "lucide-react";
import { fetchActivity, fetchAgents, fetchRepoConnections, reindexRepo, startOnboarding } from "../api";
import { agentLabel, statusLabel } from "../copy";
import { useIdentity } from "../identity";
import type { ActivityItem, AgentCard, RepoConnection } from "../types";

type Entry = {
  key: string;
  group: "Runs" | "Repos" | "Agents" | "Approvals" | "Start a run";
  label: string;
  hint?: string;
  run: () => void;
};

// Phase D spec 05 task 02 step 8 — absorbs the search deferred from spec 04 scope item
// 8. Data sources are the same already-built reads the rest of the SPA uses (no new
// backend endpoint): the Activity feed for runs/approvals (an approval is just an
// in-flight row with an unresolved approval, per db_sqlite.py::list_activity's
// waiting_on_human case), plus a light /agents and /orgs/:orgId/repos fetch for the
// repo/agent lists. "Start a run" reuses the only job-enqueuing entry point this
// codebase already exposes to the frontend (onboard/reindex, Settings.tsx) rather than
// inventing a raw POST /api/jobs argv contract this task never defined.
export default function CommandPalette() {
  const identity = useIdentity();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [agents, setAgents] = useState<AgentCard[]>([]);
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [loaded, setLoaded] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function handleKeydown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    }
    // The sidebar's search button opens the palette through this event — the palette
    // owns its own state, so the trigger is a fire-and-forget signal, not lifted state.
    function handleOpenEvent() {
      setOpen(true);
    }
    window.addEventListener("keydown", handleKeydown);
    window.addEventListener("agent-platform:open-palette", handleOpenEvent);
    return () => {
      window.removeEventListener("keydown", handleKeydown);
      window.removeEventListener("agent-platform:open-palette", handleOpenEvent);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    inputRef.current?.focus();
    if (loaded) return;
    Promise.all([
      fetchActivity({}),
      fetchAgents(),
      fetchRepoConnections(identity.org_id),
    ])
      .then(([activityRows, agentRows, repoRows]) => {
        setActivity(activityRows);
        setAgents(agentRows);
        setRepos(repoRows);
        setLoaded(true);
      })
      .catch(() => {
        // Palette degrades to "no results" rather than blocking on a failed lookup —
        // the underlying pages (Activity/Agents/Settings) surface the real error.
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  function go(fn: () => void) {
    fn();
    setOpen(false);
  }

  const entries: Entry[] = [];
  for (const item of activity) {
    entries.push({
      key: `run-${item.kind}-${item.id}`,
      group: "Runs",
      label: `${agentLabel(item.action)} · ${item.repo ?? "no repo"}`,
      hint: item.unified_status,
      run: () => go(() => item.run_id && navigate(`/orgs/${identity.org_id}/runs/${item.run_id}`)),
    });
    if (item.unified_status === "waiting_on_human" && item.run_id) {
      entries.push({
        key: `approval-${item.id}`,
        group: "Approvals",
        label: `Waiting for a decision · ${agentLabel(item.action)} · ${item.repo ?? "no repo"}`,
        run: () => go(() => navigate(`/orgs/${identity.org_id}/approvals#run-${item.run_id}`)),
      });
    }
  }
  const seenRepos = new Set<string>();
  for (const item of activity) {
    if (!item.repo || seenRepos.has(item.repo)) continue;
    seenRepos.add(item.repo);
    entries.push({
      key: `repo-${item.repo}`,
      group: "Repos",
      label: item.repo,
      run: () => go(() => navigate(`/orgs/${identity.org_id}/?repo=${encodeURIComponent(item.repo!)}`)),
    });
  }
  for (const agent of agents) {
    entries.push({
      key: `agent-${agent.name}`,
      group: "Agents",
      label: agentLabel(agent.name),
      run: () => go(() => navigate(`/orgs/${identity.org_id}/agents/${agent.name}`)),
    });
  }
  // Onboard / re-index is an admin-only config mutation (ADR 0045 / spec phase-b/10) —
  // server-enforced by `_require_org_admin`; hidden here so a member isn't offered a 403.
  if (identity.role === "admin") {
    for (const repo of repos) {
      entries.push({
        key: `start-${repo.id}`,
        group: "Start a run",
        label: `Onboard / re-index ${repo.remote_url}`,
        run: () => go(() => startOnboarding(identity.org_id, repo.id).catch(() => reindexRepo(identity.org_id, repo.id))),
      });
    }
  }

  const q = query.trim().toLowerCase();
  const filtered = q ? entries.filter((e) => e.label.toLowerCase().includes(q)) : entries;

  const groups: Entry["group"][] = ["Runs", "Approvals", "Repos", "Agents", "Start a run"];
  const GROUP_ICONS: Record<Entry["group"], React.ReactNode> = {
    Runs: <Timer size={14} />,
    Approvals: <Inbox size={14} />,
    Repos: <FolderGit2 size={14} />,
    Agents: <Bot size={14} />,
    "Start a run": <Play size={14} />,
  };

  if (!open) return null;

  return (
    <div className="command-palette-overlay" onClick={() => setOpen(false)}>
      <div className="command-palette" onClick={(e) => e.stopPropagation()}>
        <div className="command-palette-input-wrap">
          <Search size={15} />
          <input
            ref={inputRef}
            className="command-palette-input"
            placeholder="Jump to a run, repo, agent, or approval…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <kbd>esc</kbd>
        </div>
        <div className="command-palette-list">
          {filtered.length === 0 ? (
            <div className="hint command-palette-empty">No matches.</div>
          ) : (
            groups.map((group) => {
              const rows = filtered.filter((e) => e.group === group);
              if (rows.length === 0) return null;
              return (
                <div key={group}>
                  <div className="command-palette-group">{group}</div>
                  {rows.map((entry) => (
                    <button key={entry.key} className="command-palette-item" onClick={entry.run}>
                      {GROUP_ICONS[group]}
                      <span>{entry.label}</span>
                      {entry.hint && <span className="item-hint">{statusLabel(entry.hint)}</span>}
                    </button>
                  ))}
                </div>
              );
            })
          )}
        </div>
        <div className="command-palette-footer">
          <span>
            <kbd>↵</kbd> open
          </span>
          <span>
            <kbd>esc</kbd> close
          </span>
        </div>
      </div>
    </div>
  );
}
