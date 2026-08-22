# Minimum Viable Cases — One Task Per Customer Type

Different customers trust different things. Each case below gives **one concrete task**, what they **refuse**, and the **minimum agents** to deliver it with human in the loop.

**Flow chart scope & diagram plan:** [diagrams/README.md](../diagrams/README.md) · **Current implementation:** [status/current-implementation.md](../status/current-implementation.md)

> **Near-term priority note:** these cases (and the "default recommendation" at the bottom of this file) predate the current build direction. The near-term wedge merges **Case 1/2 (Change Impact) + Case 3 (Incident Learning) + Case 9 (Code Correction)** into one closed-loop SKU, not CIA alone — see [status/current-implementation.md § Direction](../status/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority) for why. Cases below remain valid descriptions of individual customer archetypes and their access constraints; treat the "default recommendation" section as superseded.

**Always required (platform spine):**

| Agent | Role |
|-------|------|
| Agent Monitoring Platform | Run workflows, retries, timeouts |
| Agent Human Platform | **Client** approves / dismisses / overrides (tenant inbox only — see [platform-operations.md](components/platform-operations.md) for internal gates) |
| Agent History Engine | Audit trail — “show your work” |

Everything below = **spine + task-specific agents**.

---

## Case 1 — Skeptical eng lead

**Attitude:** “Don’t touch my repo. Prove value on PRs first.”

**Won’t use:** Feature Build, Code Correction, any production/cloud access.

**One task:** Pre-merge **change impact report** on every PR — human decides merge.

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Change Impact Analysis | Blast radius + risk from diff |
| PR Review *(thin)* | Format findings as PR comment / check |

**Access needed:** Read repo, PR webhook, comment on PR (optional).

**Pitch:** *“We comment on PRs with what might break. You merge when you want.”*

---

## Case 2 — Bold team (no PR bot)

**Attitude:** “PR bots are noise. Don’t comment on our PRs.”

**Won’t use:** PR Review Agent, anything that posts to GitHub/GitLab.

**One task:** **On-demand impact check** — engineer asks “what breaks if I ship this?” in your UI/CLI before merge.

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Change Impact Analysis | Same analysis, delivered to inbox/dashboard only |

**Skip:** PR Review — CIA output goes straight to Human Platform, not the PR thread.

**Access needed:** Read repo + branch/diff (manual trigger or API).

**Pitch:** *“No bot on your PRs. You pull the report when you want it.”*

---

## Case 3 — Ops / SRE (doesn’t care about code review)

**Attitude:** “Incidents hurt us. Code review is the dev team’s problem.”

**Won’t use:** PR Review, Feature Build, architecture agents on every PR.

**One task:** **Post-incident RCA** — after an alert, get root cause + linked deploy/PR + recommended guardrails (human approves policy updates).

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Incident Learning | Timeline, RCA, policy proposals |
| Product Understanding *(lite)* | Optional — store approved learnings as product memory |

**Access needed:** Read-only incident tool (PagerDuty, Azure Monitor), deploy history, repo read for code linkage.

**Pitch:** *“Every incident becomes a permanent fix proposal — you approve what gets adopted.”*

---

## Case 4 — Product manager (no code automation)

**Attitude:** “Help me think and spec. Don’t write or merge code.”

**Won’t use:** PR Review, Feature Build, Code Correction, runtime/infra agents.

**One task:** **PBI → clarified spec + task breakdown** — human approves spec before eng starts.

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Feature Planning | Questions, spec, tasks |
| Product Understanding *(lite)* | Business rules and customer context for the spec |

**Access needed:** Ticket system (Jira/ADO), docs/constitution (read), optional repo read for “what exists today.”

**Pitch:** *“Turn backlog items into implementation-ready plans — engineering stays in control of code.”*

---

## Case 5 — Move-fast startup (wants build, not review gate)

**Attitude:** “Review bots slow us down. Just help us ship.”

**Won’t use:** PR Review Agent as a merge gate; may skip Change Impact on every PR.

**One task:** **Approved plan → draft PR with tests** — human must approve before merge.

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Feature Planning | Spec + tasks from ticket |
| Feature Build | Code + tests + opens PR |

**Access needed:** Repo read/write (branch only), CI read, ticket read. Human Platform **required** — merge still human.

**Pitch:** *“We open draft PRs from your approved plan. You review and merge like any teammate.”*

---

## Case 6 — Security / compliance (audit, not automation)

**Attitude:** “Show me drift and violations on a schedule. No auto-fix.”

**Won’t use:** Feature Build, Code Correction, PR comments on every push.

**One task:** **Weekly architecture & dependency audit report** — violations list, human triages.

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Backend Architecture *(or Frontend Architecture)* | Service/API/deps vs constitution |
| Constitution Management *(lite)* | Rules the audit checks against |

**Skip PR Review — report lands in Human Platform inbox, not on PRs.

**Access needed:** Read repo, read constitution/rules file.

**Pitch:** *“Scheduled health check on your codebase against your rules — no changes without you.”*

---

## Case 7 — Platform team (cloud only)

**Attitude:** “App code is fine. Our pain is queues, deploys, and infra drift.”

**Won’t use:** PR Review, Feature Build, frontend/backend architecture on app repos.

**One task:** **Infra & messaging health digest** — dead letters, drift, reliability risks (human acts on recommendations).

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Infrastructure | Cloud + Event Hub/Service Bus + background jobs |
| DevOps *(optional)* | Add if they care about pipeline failures more than raw infra |

**Access needed:** Read-only cloud API, IaC repo read.

**Pitch:** *“Daily infra report — we don’t deploy; we tell you what’s unhealthy.”*

---

## Case 8 — Production UX owner

**Attitude:** “Customers feel bugs before we see tickets. Don’t touch our pipeline.”

**Won’t use:** PR Review, Feature Build, infra agents.

**One task:** **Production frontend error digest** — spikes, bad API calls, slow routes → human creates ticket or assigns fix.

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Frontend Runtime | RUM/errors/network from prod |

**Access needed:** Read-only observability (Sentry, Datadog RUM, gateway logs).

**Pitch:** *“We watch prod UX and alert you — we never change code or deploy.”*

---

## Case 9 — “Fix it for me” (but still human merge)

**Attitude:** “You found the problem — propose the patch, don’t merge it.”

**Won’t use:** PR Review as gate; may not want CIA on every PR if issue is already known.

**One task:** **Finding → patch PR** — from audit or runtime finding, open fix PR; human approves merge.

**Minimum agents:**

| Agent | Why |
|-------|-----|
| Code Correction | Generate patch + branch + PR |
| *(source)* Frontend Runtime **or** Backend Architecture | Whatever produced the finding |

**Minimum if finding is manual:** Code Correction + Human Platform only (human pastes finding).

**Pitch:** *“We open fix PRs. You merge when it looks right.”*

---

## Quick comparison

| Case | Customer type | Won’t use | One task | Task agents (+ spine) |
|------|---------------|-----------|----------|------------------------|
| 1 | Skeptical lead | Auto code/deploy | PR impact report | CIA + PR Review |
| 2 | Bold / anti-bot | PR bot | On-demand impact | CIA only |
| 3 | Ops / SRE | Code review | Post-incident RCA | Incident Learning (+ PU lite) |
| 4 | Product mgr | Code automation | PBI → spec | Feature Planning (+ PU lite) |
| 5 | Move-fast startup | Review gate | Plan → draft PR | Feature Planning + Feature Build |
| 6 | Security | Auto-fix | Scheduled audit | Architecture + Constitution |
| 7 | Platform team | App PR bots | Infra health digest | Infrastructure (+ DevOps) |
| 8 | UX owner | Pipeline/code | Prod error digest | Frontend Runtime |
| 9 | Fix-me-later | Auto-merge | Patch PR from finding | Code Correction + finding source |

---

## How to choose your first SKU

| If your first buyer is… | Ship case |
|---------------------------|-----------|
| Eng manager who fears breakage | **1** or **2** |
| SRE after a bad outage | **3** |
| PM drowning in vague tickets | **4** |
| Small team wanting speed | **5** |
| Compliance-driven org | **6** |
| Azure/platform-heavy shop | **7** |
| Customer-facing SaaS with prod pain | **8** |

**Superseded default recommendation** *(kept for history — see banner at top of file)*: Case **2** (bold, no PR bot) or Case **1** (skeptical) — both center on **Change Impact Analysis** alone.

**Current recommendation:** ship the merged loop — Change Impact Analysis (Case 1/2) + Incident Learning (Case 3) + Code Correction (Case 9) — as one Claude Code skill. It still centers on Change Impact Analysis as the entry point, but Change Impact now cites past incidents (Incident Learning) and Code Correction proposes the safeguard, instead of stopping at a warning.
