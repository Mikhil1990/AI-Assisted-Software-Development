# Docs workflow review — do the docs explain the two real workflows, against ADR 0149?

**Date:** 2026-09-17 (session run after ADR 0149 landed) · **Mode:** review only — no code, no doc edits, no commits
**Target truth:** [ADR 0149](docs/decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) — read in full, including its corrections (§4 persona-gated drafting, §6 proposal-vs-workflow, the attribution note in Consequences, deferred item 3 on GitHub App scope). **Nothing in ADR 0149 is built yet**; its "Removed / Changed" lists are code work still owed.
**Prior work not re-derived:** `deployment-model-workflow-audit-report.md` (F1–F13, G1–G7) and `deployment-model-fix-brief.md` (D1–D5, superseded in part by ADR 0149).
**Code truth checked, not assumed:** the nine work kinds were verified against `agent_monitoring/api/_helpers.py:224` (`WORK_KINDS`), not read off a doc.

The two patterns:

- **Pattern A — the repo side.** A repo gets connected, our servers read it, build the product brain and repo docs from it, and keep them updated as the repo changes (push, re-read, manual refresh).
- **Pattern B — the work side.** Once a product is onboarded, work happens against it under different labels — feature, enhancement, bug, incident, security, tech_debt, hotfix, compliance, other — each running its own steps, gates and personas.

**Headline answer to the owner's question:** no. Neither pattern has an authored, standing explanation in one place. What exists is (a) help pages that teach the removed local-vs-hosted choice as today's product, (b) a dated ledger entry that states the new split correctly but is history, not documentation, and (c) scattered slices across ADRs, gate tables and status ledgers that each assume the reader already knows the rest. Worse, the docs disagree with each other *and with ADR 0149* about where work runs, and ADR 0149's code work has no owner in the planning layer at all.

---

## 1. The map — every doc that touches each pattern

### 1.1 Pattern A — the repo side

| Doc · section | Lines | What it currently says |
|---|---|---|
| [docs/help/onboarding.md](docs/help/onboarding.md) §0, "Two ways to connect your repo — pick one" | :68–76 | Local mode vs hosted mode as a **per-repository choice** ("pick one"), with a comparison table: local = code never leaves your machine; hosted = VyomGrid clones into a sandbox. |
| onboarding.md, "Fast Track for Startups" | :16–44 | The connect flow's step 2 is running `agent-cli onboard --repo-path . --org-id … --connection-id …` on your own machine — the local onboarding command ADR 0149 removes. |
| onboarding.md, §2 Step 2, "Option A: Local Mode … the default" / "Option B: Hosted Mode" | :202–226 | Same split, taught step by step; Option A is called *the default*. |
| onboarding.md, §1.1 Data Custody Matrix | :111–124 | Columns are "Local Execution Mode" / "Hosted Execution Mode" — the removed `execution_mode` is the organizing axis of the security story. |
| onboarding.md, front matter | :12 | "**Everything on this page describes what the product does today.**" — claims product-today status for the mechanism ADR 0149 removes. |
| [docs/help/connect-your-repo-and-cloud.md](docs/help/connect-your-repo-and-cloud.md), "Which mode should I pick?" / "What does local mode involve?" | :45–79 | "**Local mode is the default** … It's a per-repository choice", plus the local onboard command block. |
| connect-your-repo-and-cloud.md, "What happens after I connect?" | :118–138 | The one decent Pattern A *upkeep* description: "Set up runs the first time, **Re-read** after that", the reached/read checklist, the "N of M connected" flow. This is the closest thing to a written repo lifecycle, but only for the connect step, and only in the local/hosted frame. |
| [docs/architecture/07-deployment-view.md](docs/architecture/07-deployment-view.md), "Today — a hosted app over a local runtime" | :5–9 | "the **execution** is always local, because [ADR 0015] forbids the hosted app from running agents on its own compute against a durable clone." |
| 07-deployment-view.md, "Repo onboarding is local-first by default (unit X3, ADR 0070)" | :57–85 | Accurate description of the built mechanism (`execution_mode` default `'local'`, `awaiting_runtime`, sandboxed hosted opt-in) — with **no pointer to ADR 0149**, which supersedes exactly this. |
| [docs/architecture/06-runtime-view.md](docs/architecture/06-runtime-view.md), Scenario C "Repo onboarding (built)" | :99–115 | A *different* "repo onboarding": the internal guinea-pig substrate (hand-written `product-rules.md`, one-shot `sync-docs`), ending "Nothing re-runs step 1 automatically." |
| [docs/vision/the-product-brain.md](docs/vision/the-product-brain.md), "How repos arrive" | :236–244 | The target: several repos connected at once, one first import, HITL question on repo count/roles. Doesn't say *where the reading runs*; predates 0149. |
| [docs/vision/future-activities.md](docs/vision/future-activities.md) §B, §D | :79–182 | What connecting a repo should leave behind (hosted repo profile, product how-to, brain); §D's already-built/not table. §D:167–168 says the repo profile's staleness check runs "in the execution runtime (**never hosted** — ADR 0015)." |
| [docs/vision/product-vision.md](docs/vision/product-vision.md) §9 | :209–211 | "the plugin/CLI is what actually executes agents (the hosted app never does — [ADR 0015])" — stated as the standing arrangement, no 0149 pointer. |
| [docs/vision/objective.md](docs/vision/objective.md) | :35–53, 73, 119, 177, 369 | Model A/B as the distribution frame ("Agent runtime: Serverless deploy (Model B) or customer CI (Model A)"), with one 2026-09-07 update note conceding the serverless row was never built. |
| [docs/vision/item-list.md](docs/vision/item-list.md) | :16 | The same Model A/B path marked "⚠️ Legacy / deferred … not the near-term build." |
| [docs/architecture/12-glossary.md](docs/architecture/12-glossary.md) | :17 | "**Model A / Model B / Model A′** | Deployment trust models… See `../vision/objective.md`." Presented as current vocabulary, no 0149 note. |
| [CLAUDE.md](CLAUDE.md) §6 routing row; §8 "What is settled" | §6, §8 | Row: "How a customer onboards **today** (repo, cloud, local mode)". §8: "The plugin / `agent-cli` is the **execution runtime** (the hosted app never executes — [ADR 0015])" — carried as *settled*. |
| [docs/status/direction-wedge.md](docs/status/direction-wedge.md), 2026-09-17 entry | :2839–2841 | The **correct** statement of the new split — server does all reading and non-code work, Claude Code writes code, approvals stay in the app — as a dated direction entry. |
| [docs/status/deployment.md](docs/status/deployment.md), 2026-09-17 entry | :2407–2413 | The same, correctly, plus the supersede pointers that were added to ADRs 0147/0065/0070/0133/0015. |

### 1.2 Pattern B — the work side

| Doc · section | Lines | What it currently says |
|---|---|---|
| [docs/help/roles-and-reviews.md](docs/help/roles-and-reviews.md), "How work flows" / "What kinds of request can I raise?" | :14–26 | The plain-language flow: raise a request → agents read code, write a plan, "produce the change" → decisions land in the right person's Inbox. Names all **nine kinds** — matches `WORK_KINDS` exactly. |
| [docs/product/hitl-decision-model.md](docs/product/hitl-decision-model.md), gate table + dated updates | :19–34, :127–144 | The operational who-decides-what table: level-1 intake, the routed clarifying-question gate, spec/test/UX/security/merge gates, the six decision verbs. The 2026-09-07 update names all nine kinds and the level-1 widening. |
| [docs/product/approval-model.md](docs/product/approval-model.md), gate types table | :99–147 | The data structure behind those rows, incl. the `level_1_decision` row carrying `request_text`/`work_kind`/`requested_by`. |
| [docs/architecture/06-runtime-view.md](docs/architecture/06-runtime-view.md), Scenario B | :41–95 | The plan → build → approve → merge diagram: Feature Build "implements task file … opens DRAFT PR", dashboard approval → PR merge. Marked ⚠️ tail-only, but the *target shape it draws* is the one ADR 0149 changes (the app queuing `build`). |
| [docs/architecture/blocks/feature-build.md](docs/architecture/blocks/feature-build.md) | :44–59 | The per-agent build path: `feature_build_pr` merge gate, dashboard decision model. Same pre-0149 shape. |
| [claude_plugin/skills/feature-planning/SKILL.md](claude_plugin/skills/feature-planning/SKILL.md), Output | :185–192 | "this confirmation *is* the human approval gate before `feature-build` acts" — the in-chat "looks good" as approval, named verbatim in ADR 0149's Changed list as something that must stop. |
| ADRs [0094](docs/decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) / [0100](docs/decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) / [0104](docs/decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) / [0107](docs/decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) / [0108](docs/decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) / [0109](docs/decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) / [0112](docs/decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) | — | The work-side decisions: two-touchpoint cap, computed/ratified persona set, the work request and its kind, provenance, routed questions, security/UX gates, compiled skills. Correct layer (why), append-only. |
| [docs/constitution/product/map/01/03/04/05](docs/constitution/product/map/README.md) | — | The wiring: `WORK_KINDS` validation on the dossier route, level-1 dispatch, kind-correction path, `compile-skills`. Correct layer (where the code is). |

---

## 2. Findings

Ordered by how much they mislead a reader. Defect types: **stale-mechanism / missing / contradiction / wrong-layer / built-vs-decided confusion**.

### F1 · Pattern A · docs/help/onboarding.md · stale-mechanism (highest reach)

The page organizes the entire customer story around the per-repository local-vs-hosted choice — the comparison table (:68–76), the local onboarding command in the Fast Track (:24–40) and Option A (:202+), and a custody matrix whose two columns *are* the removed `execution_mode` (:113). ADR 0149 removes `repo_connections.execution_mode`, the connect form's choice, `local_onboard_command`, and the `awaiting_runtime` state — all, in its own words, "as code work (not yet done)."

Today's code still matches the page (the audit confirms the field is live), so the *facts* are true this afternoon. The defect is structural: the page asserts "**Everything on this page describes what the product does today**" (:12) with no decision marker, for a mechanism the product owner has already killed. The moment 0149's code work lands, every claim on this page about *where the code is read* goes false at once, and nothing in the page or its neighbors would tell a maintainer. Same defect, smaller blast radius: [connect-your-repo-and-cloud.md](docs/help/connect-your-repo-and-cloud.md) :45–79 ("**Local mode is the default** … It's a per-repository choice").

### F2 · Pattern A · docs/architecture/07-deployment-view.md · contradiction

"Today" (:5–9) justifies the local runtime with "**because [ADR 0015] forbids the hosted app from running agents on its own compute**." ADR 0149 amends 0015's default posture — the per-run read-only cache **on our infrastructure** is now the default, consented to at repo connection. The *behavioral* description (what the code does today) may stand in the architecture layer; the *rationale* clause and the total absence of an ADR 0149 pointer cannot. A reader following the "because" comes away believing the company-mode rule still governs. Same gap at :57–85, which presents local-first onboarding as the standing design without a supersede note.

### F3 · Pattern A · missing — no authored explanation of the repo-side pattern

No standing document says, in one place: a repo is connected → read access is granted at connect time → **our servers** read it against a per-run clone → the product brain, derived sections, generated repo docs and repo profile are built from those reads → push, re-read and manual refresh keep them updated → the only thing a local checkout is ever needed for is a developer writing code. The complete statements that exist are a dated ledger entry ([direction-wedge.md](docs/status/direction-wedge.md) :2839–2841 — history, by design not a standing doc) and ADR 0149 itself (the *why*, not the *how-it-works*). Everything else is a partial: help owns the button-clicks for the connect step only, 07-deployment-view owns today's machinery in the removed frame, vision owns the artifact wishlist.

**Where it belongs per ADR 0004:** `docs/architecture/` — the "how it works" layer, which must not inline build status. The standing explanation should be written to ADR 0149's target with an explicit decided-not-built marker, build state staying in `status/`, the how-to staying in `help/`. Why there: it is mechanism, not decision (that's the ADR), not status (dated ledger), not help (customer-facing how-to), not vision (this is the designed *and* eventually-built behavior, and vision is never written as though built).

### F4 · Pattern B · missing — no authored explanation of the work-side pattern

The full loop — a human raises a request with a kind label → the kind is a seed for the computed persona set → level-1 intake decision (any one of architect / PM / tech lead, admin substitute, requester barred) → ratified persona gates open on the dossier → non-code steps run on our servers, code is written only by a developer's Claude Code and submitted back → close/go-no-go, decision verbs, compiled skills — exists nowhere as prose. It is assembled from: the gate table ([hitl-decision-model.md](docs/product/hitl-decision-model.md), who-decides), the schema ([approval-model.md](docs/product/approval-model.md)), a plain-language three-sentence sketch ([roles-and-reviews.md](docs/help/roles-and-reviews.md) :16–20), a partially built diagram (06-runtime-view Scenario B), and eight ADRs. Each assumes the reader knows the rest; none says where work *runs*.

**Where it belongs per ADR 0004:** the flow (steps, gates, where each step runs) in `docs/architecture/06-runtime-view.md` — Scenario B rewritten to the 0149 shape; who-decides-what stays in `docs/product/hitl-decision-model.md`; the data structure stays in `approval-model.md`; the plain-language version stays in `help/roles-and-reviews.md`, cross-linked rather than restated. Why: architecture = how it works; product/ = who decides what; the current Scenario B diagram is the architecture-layer slot already reserved for this flow.

### F5 · Pattern B · docs/help/roles-and-reviews.md · built-vs-decided confusion

:18 — "The agents read your code, write a plan, and **produce the change**." Under ADR 0149 the app never writes code; and per the audit (F3), today's built behavior — a gate approval queueing `build` on the hosted worker against `/app` — is precisely the defect 0149 exists to remove. The sentence describes neither today's truth nor the target: it promises a hosted code-writing capability the audit shows is broken and the owner has decided to remove. One sentence, but it is the doc a new org member actually reads.

### F6 · Pattern B · claude_plugin/skills/feature-planning/SKILL.md · stale-mechanism

:185–192 makes the in-chat confirmation "**the human approval gate** before `feature-build` acts." ADR 0149 §Changed names this exact range: the skill "stops treating an in-chat 'looks good' as approval; it submits." Today's text contradicts a decided decision. It is a skill doc rather than `docs/`, but it is the workflow statement a Claude Code user sees, and the audit (F6) shows the packet it produces never reaches the app at all.

### F7 · Pattern A · vision + glossary · contradiction across layers

Three vision docs still carry the pre-0149 execution frame with no pointer: [product-vision.md](docs/vision/product-vision.md) §9 :209–211 ("the hosted app never does"), [objective.md](docs/vision/objective.md) :35–36/:50/:73/:119/:177 (Model A/B as the distribution frame), and [architecture/12-glossary.md](docs/architecture/12-glossary.md) :17 (Model A/B/A′ as current vocabulary). Meanwhile [item-list.md](docs/vision/item-list.md) :16 declares that same Model A/B path "Legacy / deferred." So the vision layer contradicts the newest decision *and* itself. The glossary entry is the worst of the three: it is architecture-layer reference material that normalizes the removed terms for every new reader. The vision layer may keep historical framing, but each passage needs a one-line "superseded by ADR 0149 for where work runs" pointer, and the glossary entry needs the retirement stated in place.

### F8 · cross-cutting · terminology collision (wrong-layer / confusion)

"Mode A" and "Mode B" in [the-product-brain.md](docs/vision/the-product-brain.md) :293 ("Mode A is closed — what is left is Mode B"), [future-activities.md](docs/vision/future-activities.md) :112/:175/:187, and [hitl-decision-model.md](docs/product/hitl-decision-model.md) :151 mean *decision session vs implementation session* — a constitutional process term. "Model A / Model B" is the retired deployment split (glossary :17, objective.md, status ledgers passim). And ADR 0149 §4's persona gating adds a third "mode"-shaped concept (who may draft vs who may approve). A glossary that defines the retired deployment Models but not the session modes guarantees the collision keeps being read wrong. Fix is a glossary disambiguation entry, not a rename campaign.

### F9 · both patterns · missing owner in the planning layer

[docs/roadmap/unit-catalog.md](docs/roadmap/unit-catalog.md) — "the only 'what's next' document" — has **no unit** owning ADR 0149's code work, and [docs/status/not-built.md](docs/status/not-built.md) has no row for it. The ADR's own Consequences section lists the removals and changes (drop `deployment_model`/`execution_mode`, per-run clone for every hosted read, stop queueing `build`, skill submissions land in the app, GitHub App scope consolidation from deferred item 3), and the audit's still-open findings (F2, F3, F5, F6, F8, F11) ride on it. None of it is tracked where a session picks up work. This is the finding that makes every other finding permanent: until a unit owns it, F1/F2/F6 stay frozen.

### F10 · Pattern A · docs/architecture/06-runtime-view.md Scenario C · stale internal doc / name collision

Scenario C "Repo onboarding (built)" (:99–115) describes the *internal* substrate flow — hand-written `product-rules.md`, one-shot `sync-docs`, "Nothing re-runs step 1 automatically" — while the help docs and the status ledger ([backend-ui.md](docs/status/backend-ui.md) :197–206) describe the *customer* flow, which has a built push→re-index webhook and a Re-read button. Two unrelated onboardings share one name in the same architecture file, and the "nothing re-runs automatically" sentence reads as a contradiction of the built push webhook unless a reader already knows they are different things. Needs one disambiguating sentence and a pointer, not a rewrite.

### F11 · both patterns · redundancy — the same fact in N places (the multi-truth problem)

The user asked for where redundancy and past conflicting text should collapse to a single truth. The current copies of the *same* fact:

| Fact | Copies today | Single home it should live in |
|---|---|---|
| Local-vs-hosted repo choice + the local onboard command | onboarding.md :24–40, :68–76, :202–226; connect-your-repo-and-cloud.md :45–79; 07-deployment-view.md :57–85; CLAUDE.md §6 row | One connect-flow how-to in help (onboarding.md); everything else links. After 0149's code work, the *choice* copy disappears entirely. |
| The custody story (what is stored where) | onboarding.md :76, :111–124; connect guide :103–110 | onboarding.md §1.1 only; connect guide links. |
| "The hosted app never executes" | CLAUDE.md §8 settled bullet; product-vision §9 :209–211; 07-deployment-view :5–9; objective.md :35–53 | Wherever ADR 0015's amended posture is restated — one place, in architecture/, with the amendment named. |
| The nine work kinds | roles-and-reviews.md :24; hitl-decision-model.md :131; map/04 :765; ADR 0104/0112; phase-d/23 | Code (`WORK_KINDS`) is the machine truth; the standing prose home is hitl-decision-model.md; help repeats it in plain language (acceptable — different audience); ADRs are history. |
| Model A/B definition | glossary :17; objective.md; ADR 0056/0060/0064 (historical, fine) | Glossary entry rewritten to past-tense + pointer; ADRs untouched. |

### F12 · Pattern A · future-activities.md §D :167–168 · unresolved tension (needs a decision note, not an edit)

The repo profile's staleness check "runs the commands the file names, in the execution runtime (**never hosted** — ADR 0015)." ADR 0149 moves all reading and non-code work onto our servers against a per-run clone but never decides whether *running the customer's build/test commands* counts as forbidden hosted code execution or as non-code work. The vision doc cites the pre-amendment ADR 0015 as if the rule still stood. This is deferred-item territory (0149's deferred list §1/§2), not something this review resolves — but the doc's confident "never hosted" is a fourth voice in a argument the ADR hasn't finished.

---

## 3. Recommended structure — where each pattern's authored explanation lives once written

Content is deliberately not written here; that is the next session.

**Pattern A — the repo side: one authored section in `docs/architecture/`**
- A single scenario in `06-runtime-view.md` (new, e.g. "Scenario — the repo lifecycle: connect → read → build the brain → keep updated") telling the whole chain to ADR 0149's target: read access granted at connect → our servers read against a per-run clone → brain, derived sections, generated repo docs, repo profile built there → push / re-read / manual refresh upkeep → the one thing a local checkout is for is a developer writing code.
- Written with an explicit **decided-not-built** marker and a status pointer, because ADR 0149's code work hasn't landed; the architecture layer says how it *works*, and the marker keeps it honest meanwhile.
- help/onboarding.md and connect-your-repo-and-cloud.md keep only the how-to (clicks, tokens, screens) and link to it; when the code work lands they lose the local-mode passages (F1) in the same session that ships it.
- vision keeps the why (future-activities §D, the-product-brain) and gains one supersede pointer each; no vision doc restates the mechanism.

**Pattern B — the work side: one authored flow in `06-runtime-view.md` + the existing who-decides table**
- Rewrite Scenario B to the 0149 shape: request with a kind → level-1 intake → ratified persona gates → non-code steps on our servers against the per-run clone → code written only by a developer's Claude Code and *submitted* to the app → close/go-no-go/compiled skills. Same decided-not-built discipline for the parts 0149 §4 says are not yet enforced (persona-gated drafting) vs the parts that are (the gates themselves).
- hitl-decision-model.md stays the who-decides-what table (correct layer); approval-model.md stays the schema; roles-and-reviews.md stays plain-language, with F5's one sentence fixed and everything else linked, not restated.
- The glossary gains one disambiguation entry (session Mode A/B vs the retired deployment Model A/B) (F8).

**Consolidation set (do with or after the code work, one pass):**
1. Delete the duplicate local-mode/A-B passages per F11's table, redirecting to the single homes.
2. Rewrite the glossary's Model A/B/A′ entry as retired, with the 0149 pointer.
3. Update CLAUDE.md §6's onboarding row ("repo, cloud, local mode") and the §8 "settled" bullet that still says "the hosted app never executes."
4. Add supersede pointers to product-vision §9, objective.md, item-list.md and future-activities §D where they assert the pre-0149 frame.
5. Add the ADR 0149 implementation unit to `docs/roadmap/unit-catalog.md` (and a `not-built.md` row) so F9's ownerless decision becomes schedulable — this is the prerequisite that unblocks 1–3.

---

## 4. Unverified — could not confirm by reading

- **No codebase-memory MCP graph in this session.** CLAUDE.md §7's graph-first discovery (`search_graph(label="Section", …)`) was not available; discovery used ripgrep over the whole tree plus targeted slab reads. Section coverage is therefore grep-exhaustive for the literal removed terms, but heading-level matches for the patterns' *vocabulary* (e.g. a doc describing push-and-re-read without saying "onboarding") could have been missed.
- **Whether running a repo's build/test commands counts as forbidden hosted code execution under ADR 0149** — undecided in the ADR; F12 records the tension, not a verdict.
- **The audit report's runtime claims** (hosted jobs running against `/app`, no `POST /api/packets`, etc.) are taken as read from `deployment-model-workflow-audit-report.md`, not re-executed or re-traced.
- **VS Code extension docs** were covered by the audit's grep only (`vscode_extension/src/types.ts:43`); not read end to end here.
- **`docs/archive/`** was excluded per the ground rules; nothing in this report reads an answer from it.
- **A live hosted onboarding** (does product understanding auto-trigger today?) rests on audit finding F4, not on a fresh run.
