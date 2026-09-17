Split out of [objective.md](objective.md) on 2026-08-22 to keep that document to the
platform's actual shape — these are unresolved judgment calls and debate, not the objective
itself. Not tracked gaps (those live in
[status/current-implementation.md](../status/current-implementation.md) and
[roadmap/implementation-plan.md](../archive/roadmap/implementation-plan.md)) — these are the
open questions that bear on the platform's framing, kept here because they would change
direction if answered differently, not a general risk list.

---

### Monetization × enterprise SDLC adoption, with a focus on MCP

> **2026-09-17:** "Model B" below is the retired deployment split — [ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) removed it; the hosted SaaS is simply the product. The questions stand as asked.

1. **No pricing/monetization model is written down anywhere in this document**, despite
   this section's own header naming monetization as the goal. Is the paid product the
   hosted Model B / Phase B backend (multi-tenant SaaS), a licensed/enterprise tier of an
   MCP server, support-and-integration services on top of an open core, or something else?
   This determines which layer (SDK core vs. hosted backend vs. MCP packaging) is worth
   building next — right now nothing in the plan is sequenced *because* it earns money,
   only because it unblocks the next feature.
   **Working precedent found 2026-08-12:** [GrapeRoot](https://github.com/kunal12203/GrapeRoot)
   (1,016 stars, ~6 months old) runs exactly one version of this split today — an Apache-2.0
   CLI launcher (open) wrapping a proprietary graph-engine package sold via PyPI, installed
   across 12 different AI coding tools with one command. Not a hypothetical shape to weigh;
   a real, currently-operating comparable for "open launcher, closed/paid engine."
   **Two more concrete pricing comparables, also found 2026-08-12:** Macroscope's usage-based
   pricing is fully itemized, not just "usage-based" in the abstract — $0.01/Agent-credit
   (1,000 free/month/workspace), $0.05/KB for code review (min $0.50/review), $0.05/commit
   for status updates, with default spend caps ($10/review, $50/PR) and $100 free credit to
   start; no per-seat fee at all. Spiderbrain instead gates a free core tool behind a paid
   "Pro" tier for team-shared "Blueprints" (shared graph/context config) and hosted memory
   encryption — monetizing *team collaboration and security posture* on top of an otherwise-
   free single-user tool, a third distinct shape from GrapeRoot's proprietary-engine split.
   **Parked 2026-08-22:** still no decision — deliberately left open, not a prerequisite for the
   wedge. Revisit once there are real users to price for.
   **Narrowed 2026-08-27 by [ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md):**
   the paid thing, if there is one, is the **hosted platform** — which makes GrapeRoot's "open launcher,
   closed engine" split a poorer fit than it looked, because the engine that matters here (personas, the
   decision graph, shared state) is inherently hosted rather than a local library. **What is sold is now decided, 2026-08-27, see
   [ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md):** the
   unit of sale is an **organization connection to the hosted platform**, with local execution surfaces
   provisioned to that org (an "org team plugin"). A bundled Claude licence is **additional and optional,
   never the mechanism** — attaching the commercial model to one vendor's coding tool was rejected,
   because coding tools are interchangeable executors under this platform, not the product.
   **Second revenue line added 2026-08-27, see [ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md):**
   a **paid consultant service** — when a customer org has a persona slot nobody fills, a human from our
   organisation decides, billed to the customer. That is a services line alongside the platform
   subscription, and it is an operational commitment (staffing, qualification, and how much context a
   consultant must see) as much as a commercial one. **Still open: price, tiers, seat model, and the
   consultant engagement model.**
2. **The wedge distributes as a Claude Code plugin only.** `codebase-memory-mcp` — the
   tool this platform already depends on for code-graph queries — proves that a single
   MCP server reaches 43 different agent client surfaces (Cursor, Windsurf, Copilot, etc.)
   with one build, not just one editor's plugin ecosystem. Enterprises standardizing SDLC
   agents don't standardize on one client. Should Change Impact Analysis / Incident
   Learning / Code Correction (read-only query and propose-only actions, not the
   apply/test/push step) also ship as MCP tools, not just Claude Code skills — and does
   that supersede the plugin distribution or sit alongside it?
3. **If MCP becomes the distribution surface, does the differentiation still read as
   differentiated at the point of discovery?** [objective.md](objective.md)'s own "Strategic
   differentiators" section names the incident-learning/governance loop as the
   moat, not generic code intelligence — but an MCP marketplace listing competes on tool
   names and one-line descriptions, the same shelf `codebase-memory-mcp` already occupies
   for code graphs. Losing on discoverability against a well-funded, single-purpose,
   already-trusted competitor is a real risk this document doesn't currently address.
   **Resolved 2026-08-22, see [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md):**
   questions #2 and #3 no longer apply to the primary distribution path. Distribution is plugins for
   popular coding tools (Claude Code, Cursor, Codex, and similarly popular tools), not a single MCP
   server reaching every client — MCP is scoped to individual agents shipping as MCP tools, not the
   ecosystem-wide surface. The discoverability risk in #3 still applies, narrower, to whichever
   individual agents get an MCP wrapper — that set is not yet decided.
4. **Enterprises installing an MCP server broadly expect the trust/security packaging
   `codebase-memory-mcp` itself demonstrates** — signed and checksummed releases, SLSA 3,
   OpenSSF Scorecard, every release artifact scanned and published with a 0/N-malicious
   VirusTotal result. Nothing in this platform's delivery layer addresses supply-chain
   trust signals today. Is that a blocker to monetizing an MCP-distributed path directly,
   or something a hosted SaaS wrapper (Model B) can absorb instead — i.e. sell the hosted
   version to enterprises and let the local/MCP path stay lower-trust-bar, open-source-only?
   **Resolved 2026-08-22:** the hosted SaaS (Model B) absorbs trust/security packaging. The
   local/plugin-distributed path stays lower-trust-bar, open-source-only — not a blocker to plugin
   distribution. Consistent with question #1's monetization split remaining otherwise undecided.

### Comparable-tool patterns worth weighing (found 2026-08-12, via GrapeRoot)

5. **Push vs. pull context delivery.** `codebase-memory-mcp` and this platform's own
   agents are both "pull": an agent calls a tool on demand and explores. GrapeRoot is
   "push": it ranks and pre-loads the relevant files into the prompt *before* the model
   sees the question, using a graph plus a per-session memory of what's been read/edited/
   queried — no exploration turns spent. `ProductUnderstandingAgent` already does a
   one-shot version of this (scopes context to modified files before the Change Impact
   LLM call), but doesn't persist or compound across turns/runs the way GrapeRoot's does.
   Worth asking directly: does our per-PR/per-diff analysis shape even benefit from a
   compounding session cache the way an interactive IDE assistant does, or is push-style
   pre-loading solving a problem (many-turn interactive sessions) we don't have?
   **Parked 2026-08-22:** deliberately not resolved now. Current behavior is confirmed as the
   intended near-term shape — per-PR/per-diff analysis based on that PR's diff, not a compounding
   cross-session cache. Kept here as a problem to revisit later, not abandoned.
6. **No mechanism updates the Product Constitution from agent activity.** [objective.md](objective.md)'s
   own Product Understanding Agent responsibilities already name "update knowledge
   from PRs, incidents, and feature releases" as a goal, but nothing implements it —
   `constitution/product/product-rules.md` today is a static file a human edits by hand.
   GrapeRoot's `context-store.json` (persistent decisions/tasks/facts that evolve per
   project across sessions, separate from its code graph) is a concrete, working pattern
   for closing this gap, not just aspirational prose. Cost/implementation sizing of this
   is deliberately not assessed here yet — noted as a pattern to weigh, not a build decision.
   **Vision update 2026-08-29:** the *target* for that evolving constitution is no longer "a git file
   per repo." [knowledge-placement.md](knowledge-placement.md) places Product Understanding as **one
   hosted object per product** (many repos subscribe; none own a copy). The "nothing updates it from
   agent activity" gap is unchanged; only where the living copy is *supposed* to sit has moved.
   Not an ADR — `decisions/` left drifting until the current implementation set completes.
   **Narrowed 2026-09-04:** do **not** update the product *brain* from every activity — keep a feature
   SDLC digest and fold into the brain only at feature close. The *constitution* is a separate
   document (not a graph), derived from all repos of that product; WikiSkill is meant to be that
   constitution, not a third pile and not the brain. Gap (no mechanism yet) is unchanged. See
   [future-activities.md](future-activities.md).
   **Tightened 2026-09-04 (same day):** the product constitution is **not** merged from each repo’s
   rules file. It is one **shared set of files** every repo of that product operates. The **repo
   constitution** is only this tree (build, test, what this service owns). WikiSkill = that product
   file set. Still no update mechanism. [future-activities.md](future-activities.md) B2.
   **Onboarding 2026-09-04:** the gap is also *what we leave when a repo connects*. Today we still
   inject a mixed `product-rules.md` into a throwaway clone. Wanted: a short repo file plus one hosted
   how-to and one hosted brain. [future-activities.md](future-activities.md) D. Not Mode A.
   **Corrected 2026-09-05:** the repo file is **not** written into their git — it is hosted per repo
   connection and materialized into the working tree per run, which makes the *injection* mechanism
   right and only its contents wrong. Git is source of truth for **code only**
   ([knowledge-placement.md](knowledge-placement.md) § *Hosted desk*, reversed the same day).

### From the 2026-08-12 session (docs graph, connectors, native rewrite)

7. **Is the Docs↔Code Bridge Index (Phase C) worth building now**, or should it wait for a
   concrete failure case — an agent giving a wrong or incomplete answer specifically
   because it couldn't see a doc-to-code link — before spending the (now understood to be
   small) effort to build it?
   **Moot — built 2026-08-16:** this question was overtaken by events; see
   [roadmap/phase-c-docs-code-bridge.md](../archive/roadmap/phase-c-docs-code-bridge.md). Left here, marked
   resolved, rather than deleted, so the original judgment call stays visible.
8. **The wedge still has no defined "proven itself" threshold.** Every long-term-phase
   item in [objective.md](objective.md) and the implementation plan is gated on "once the wedge has real
   users," but nothing specifies what that means concretely — N real runs, one external
   adopter, a specific measured outcome. Left deliberately undefined as of 2026-08-12 at
   the user's choice, but it will eventually block a real go/no-go on the long-term phases
   without one.
   **Reaffirmed 2026-08-22:** stays deliberately undefined, by choice — not an oversight.
   **Closed 2026-08-27, see [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md):**
   the wedge has proven itself when **one organization other than the author is connected to the hosted
   platform and running** — an org with a repo connected through normal onboarding, whose agent runs are
   actually reaching the hosted backend. Deliberately the same unit as the sale
   ([ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)).
   Usage counts were rejected (the author can generate them), revenue was rejected (pricing is still
   open), and "decide case by case" was rejected — it is what produced the phase-d/06 crossing that no
   document noticed for three days. **Not met today**; the 2026-08-16 external tester predates the
   hosted org model. Overriding the gate is allowed and requires its own ADR.
9. **Native-path monitoring parity is an accepted gap, not a decision.** The 2026-08-12
   native SDK skill rewrite means change-impact/code-correction runs invoked as Claude
   Code skills don't appear in the Phase B run history/approval inbox — only the
   subprocess-based `agent-cli impact`/`agent-cli correct` paths do. Fine while usage is
   low; worth revisiting once native invocation is the common path, not the exception.
   **Decided 2026-08-27, see [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md):**
   native runs sign in through the hosted web app like every other surface and **report to the hosted
   backend** — one run history, no invisible path. This moves from *open judgment call* to **unbuilt
   work**: the ADR decides it, no code implements it yet.
   **Specced 2026-08-29 as unit P2** ([phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md),
   [ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)):
   a new bearer-PAT `POST /api/runs` ingest endpoint + an `agent-cli report-run` command with a
   fail-open local spool.
   **Delivered 2026-08-29 (unit P2 / phase-b/13 built):** `POST /api/runs` (server-stamps
   `initiated_by` + `tenant_id` from the token), `agent-cli report-run` with the fail-open
   `~/.agent-platform/spool/runs.jsonl`, and a "report the run" step in all four native SKILL.md
   files. Verified end to end against a live local `agent-cli serve` with a real bearer PAT — a
   native run now appears in `GET /api/runs` with `deployment_model="native"` and `initiated_by`
   populated (run records stop carrying a mode label under [ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) — unit R19). This half of the question is closed.

### From the 2026-08-22 session (standalone dashboard app)

10. **Does the standalone, tool-agnostic dashboard (see [objective.md](objective.md) §0) compete
    with or subsume Phase B's single-tenant backend/UI (`agent_monitoring/`)?** Phase B was built
    to remove operator friction for *this platform's own* six agents. If the standalone app's
    connector model treats those six agents as just one more source alongside Claude Code, Cursor,
    and Copilot sessions, Phase B's UI may become the first connector's reference implementation
    rather than a separate product. Not resolved — flagged because it changes what "Phase B v2"
    means once written down.

### From the 2026-08-22 session (spec graph / persona ontology)

11. **Does Architect become a ninth persona in [product/personas.md](../product/personas.md)?**
    [spec-ontology.md](spec-ontology.md) splits "architecture decision owner" (Architect) out from
    "escalation approver on a flagged change" (Tech Lead, already built as row 7 of
    [hitl-decision-model.md](../product/hitl-decision-model.md)) — today no persona or agent owns an
    architecture-decision spec at all. Adding a ninth persona to the built system's routing table is a
    `product/` decision, not a `vision/` one — not made here, flagged so it isn't lost.
12. **Is QA/UX authoring a spec upstream of build (not just reviewing a diff downstream of it) worth
    building before an external tester asks for it?** `product/personas.md` already has QA/Test Owner
    and UX Designer as review gates (rows 5–6 of `hitl-decision-model.md`); `spec-ontology.md` proposes
    they also author a spec earlier in the cycle. Deliberately left as vision-only for now, same
    reasoning as question #8 (no defined threshold for pulling long-term items forward).
13. **Does Customer Success/Marketing become a tenth persona, and do "Business validation"
    (post-QA, pre-release) and "Go-to-market" (post-release) get dedicated agents?**
    [spec-ontology.md](spec-ontology.md) adds these from the 2026-08-22 discussion of the full product
    development lifecycle — today nothing in `objective.md`'s agent list or `product/personas.md`'s
    persona list represents post-release adoption/support feedback closing the loop back to Ideation,
    the way Incident Learning closes the loop back from a failure. Not decided — flagged as the same
    kind of gap as Architect (question #11), further from the near-term wedge.

### From the 2026-08-22 session (arc42 dossier rework of the spec ontology)

14. **Is a feature's document set a delta against one product-level arc42 baseline, or a fuller
    per-feature arc42 set?** [spec-ontology.md](spec-ontology.md) assumes the former — a **Feature
    Dossier** amending named baseline sections — because arc42 is a system-level template and because
    only the delta shape makes "two features touching the same section" a detectable collision rather
    than two unrelated documents. Written as a flagged assumption, not a decision; if the intent was
    closer to a standalone set per feature, the correspondence-and-collision half of that document
    needs rework.
15. **Do Security / Compliance and SRE / Ops become built personas in
    [product/personas.md](../product/personas.md)?** Added to the vision on 2026-08-22 as accountable
    owners of arc42 sections (Security/Compliance consulted on 02, 07, 08, 11; SRE/Ops accountable for
    07 and consulted on 06, 10). For an enterprise buyer these are typically harder release gates than
    anything currently in the eight built personas — Security/Compliance is often regulatory and
    blocking. Same class of question as #11 and #13, and probably ahead of #13 in priority; not
    decided here.
16. **What is the blocking-edge budget, and what breaks a review deadlock?** *(Escalated 2026-08-27 by
    [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) — a
    queue that only fills is worse than no queue. The **budget** half is now the highest-priority open
    question here; the **deadlock** half is answered — see below.)*
    **Deadlock half answered 2026-08-27, see [ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md):**
    an uncovered or stalled slot falls back to a **paid consultant** from our organisation, and failing
    that to **admin-enabled auto** where a SOTA model's recommendation stands under a delegation the admin
    signed in advance. Timeout-consent ("silence becomes approval after N days") was rejected — it turns
    inattention into approval, the exact failure the platform claims to prevent. **Still open: the budget**
    — how many blocking edges one section may carry. With twelve personas and
    a "requires review from" relationship, the default failure mode is that everything needs everyone's
    signature — historically what killed heavyweight SDLC process. `spec-ontology.md` types review
    edges blocking / advisory / informed to contain this, but sets no budget (how many blocking edges
    may one section carry?) and no deadlock rule (does silence become consent after N days, does an
    edge expire, does Tech Lead have override authority?).
    [product/approval-model.md](../product/approval-model.md) already asks the near-term half of this
    as its open questions 4 (delegation) and 5 (expiry — escalate or fail closed). Unresolved in both
    layers, and the answer should be the same one.
    **Budget half closed 2026-08-28 — question CLOSED, see [ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md):**
    **there is no budget, and no mechanism resolves a pending or stale decision on the org's behalf.** A
    section may carry as many blocking edges as its structure implies; a stale section is a legitimate
    steady state, not an error; the platform surfaces state and the organization acts on it. Not
    everything is the platform's responsibility to resolve — the claim is *"we can tell you what your
    sign-off was signed against and whether that still holds"*, not a claim to make anyone act on it.
    Caps (hard and soft), edge expiry, and escalation ladders were all rejected — the last as an
    accountability leak, since it moves a decision off the person the sign-off will name. The deadlock
    risk in [product-vision.md §7](product-vision.md) is instead controlled by
    [ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md): an admin
    assigns slots per feature, so the number of blocking signatures is a named human's choice rather than
    a default. **This unblocks staleness propagation** (unit **D3** in
    [unit-catalog.md](../roadmap/unit-catalog.md)), which had been unspecifiable while an enforcement
    branch might have been required.
    **2026-08-30 — unchanged by unit S6.** S6 ([ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md))
    implements tier 3 of the escape hatch ADR 0038 already decided (admin-enabled auto as a standing
    per-feature delegation). It adds no new deadlock or budget mechanism — this question stays CLOSED.

### From the 2026-08-23 session (Phase D — product surfaces)

[ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) and the nine specs
under [constitution/specs/phase-d/](../constitution/specs/phase-d/) raise ~50 blocking decisions,
collected in [phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md).
Most are spec-level and belong there. **Four are vision-level** — they change what the product *is*,
not how a screen behaves, and no spec can settle them alone:

17. **Does the platform ever hold customer source code?** The single highest-consequence question in
    Phase D, and it is asked three separate times as a spec decision —
    [01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D2
    (hosted execution vs. hosted UI over local runs),
    [06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) D1 (server-side
    clone vs. client-side index and upload), and
    [07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D2. It decides the
    security surface, the per-org cost model, whether the trust-model taxonomy in
    [objective.md](objective.md) § Deployment models still holds, and what an enterprise buyer's
    security review is actually reviewing. Answer it once, at this layer, and three specs collapse.
    **Resolved 2026-08-23, see [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md):**
    no — the hosted app never executes on its own compute against a durable clone and never holds a
    long-lived at-rest copy of customer code. A read-only, per-run/evicted cache stands in, deployable
    either in the customer's own cloud (our control plane orchestrating it) or in our hosted pods if the
    customer opts in, scoped to Azure/AWS/GCP only.
18. **Does the local-first plugin remain the product, or become the free tier of a hosted one?**
    [ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md) says local-first
    distribution; ADR 0014 says the web app is "a product you sign into." Both can be true, but
    nothing says how they relate, whether the plugin is a *fourth* surface
    ([07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D5), or what happens to
    a user who never signs in ([01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D5).
    **Resolved 2026-08-23, see [ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md):**
    the local-first plugin remains the product, fully independent — never becomes a free tier gated by
    the hosted account model. The hosted web app is an optional layer on top.
    **Re-answered the other way 2026-08-27, see [ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md):**
    the **hosted web app is the product**; the plugin/CLI is its execution runtime (forced by
    [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) — the hosted app
    may never execute) and its in-editor reach, offered to an organization as team tooling. The reason
    the 2026-08-23 answer did not hold: the thesis is a multi-persona decision graph, and Phase D built
    the first slice of it (personas, orgs, shared approval state, the Feature Dossier) in the hosted app,
    where a single-operator CLI cannot express any of it. ADR 0016's *engineering* consequences survive
    unchanged; only its positioning is superseded. **Closed 2026-08-27, see [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md):**
    the no-login local path is **retired** — every surface, plugin and native skills included,
    authenticates through the hosted web app, which is also how org scoping and attribution are
    managed. ADR 0016 is now fully superseded. **ADR 0032's item 1 is now shipped (2026-08-29):** unit **P1**'s spec
    ([phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md), built)
    deleted the `local` mode from the code and cut `app.vyomgrid.com` over to Auth0
    ([ADR 0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)); the
    degraded-mode behaviour ADR 0032 left open is closed by
    [ADR 0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md). The
    native-skill-runs-report half is unit **P2**. **The naming question is
    now resolved too, 2026-08-24, see [ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)'s
    amendment:** the plugin does not become a fourth surface — it stays a separate distribution
    ([07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D5).
19. **Is the eight-persona model still the product's spine, or was it an artifact of the
    dashboard-first framing?** [ADR 0003](../decisions/0003-persona-based-approval-routing.md) is
    Accepted and [product/dashboard-spec.md](../archive/product/dashboard-spec.md) specs per-persona "must
    show / must not show" rendering — but Phase D's nine specs mention personas essentially nowhere,
    and its four-location model is persona-neutral. Either Phase D is under-specified or ADR 0003 is
    quietly being retired; both are defensible and neither is written down. Related to #15.
    **Resolved 2026-08-23, see [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md):**
    Phase D's four-location model wins. [dashboard-spec.md](../archive/product/dashboard-spec.md) and
    ADR 0003's per-persona *rendering* consequence are superseded — every user in an org sees the same
    shell in v1. ADR 0003's underlying *decision* (approval routing addresses eight named personas, not
    one generic human) is unaffected and stays Accepted; only the UI-rendering layer built on top of it
    was retired, and can be revisited once roles exist.
20. **Is Phase D one phase or a program?** Nine specs covering auth, multi-tenancy, a shell, a live
    fleet view, onboarding, an IDE client, a notification service, and a context-memory layer is
    larger than Phases 0, B and C combined. Sequencing it ahead of Phases 2–4 is correct if it is
    D1-only; if all nine ship first, SKU capability stops for a long time. The
    [roadmap](../archive/roadmap/phase-d-product-surfaces.md) groups D1/D2/D3 but sets no cut line, and
    open question #8 above (no defined "wedge has proven itself" threshold) is the same question one layer up.
    **Still open as of 2026-08-23** — the nine root decisions (R1–R9) resolved this session were about
    *what* Phase D decides, not whether it ships as one phase or a program with a cut line. Left open
    deliberately; revisit once D1 ([01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)–[03](../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md))
    is built and there's a real basis for judging whether D2/D3 are still worth building next.
    **Closed 2026-08-28, see [ADR 0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md):**
    it was a program, and **the answer is not a cut line but the dissolution of the container.** Drawing a
    line through Phase D would have fixed one lump and left the mechanism that produced it — eight phases
    sitting on two orthogonal axes (0–4 SKU-shaped, B/C/D layer-shaped), where every SKU drags a slab of
    platform behind it and every slab was sized to serve all the SKUs. All eight phases are retired as a
    plan in favour of a flat, unordered catalog of independently startable units
    ([unit-catalog.md](../roadmap/unit-catalog.md)); Phase D's three unbuilt specs become units **P3**,
    **P4** and **P5** with no residual claim to be built together or first. Ordering is deliberately
    absent so that [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
    as amended can drive it — sign an org, then build what that org needs.

### From the 2026-08-27 session (vision review, product shape, baseline semantics)

21. **When, and by whom, is a derived Product Architecture Baseline ratified?**
    [ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) settles
    that the baseline is **current state derived by agents**, never an authored ideal — which removes the
    adoption blocker but opens this. [spec-ontology.md](spec-ontology.md) defines **stale** as *"still
    ratified, but against a version that no longer holds."* Staleness is therefore relative to a human
    signature. If the baseline is continuously re-derived and never signed, nothing downstream can go
    stale and [product-vision.md §6.1](product-vision.md)'s core capability has no anchor. Candidate
    shapes, none chosen: ratify sections individually on first derivation and again on material change ·
    ratify only when a dossier merges into the baseline · give agent-derived sections a distinct
    *observed* status that is explicitly **not** a ratification. **Must be answered before any staleness
    work is specified.**
    **Closed 2026-08-27, see [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md):**
    **only a human decision ratifies.** Agent-derived content is `observed` and can never be stale — it is
    simply re-derived. A human signature records *what version it was signed against*, and that is what
    goes stale. Each stakeholder holds a queue with two halves (to be decided / decided) and stays
    engaged with a feature until its lifecycle closes, rather than exiting after one gate. Consequences:
    `assigned_to` becomes required work, sections need a `ratified_against_version` field, and
    **#16 below becomes the most load-bearing open question in the model** — keeping stakeholders
    engaged for a whole lifecycle multiplies open items per person.
22. **Is the Feature Dossier the product's primary work object, or an onboarding fixture?**
    [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
    scopes it to phase-d/06's guided first run only, and nothing says what it becomes. It is the only
    built object that matches the vision's unit — a decision with a named owner rather than a task with a
    status. Raised in the 2026-08-27 review with a recommendation to promote it in intent while keeping
    ADR 0022's build scope; not decided. Left open because the answer changes whether phase-d/05,
    phase-2/04 and phase-3/05 are dossier-scoped or run-scoped.
    **Closed 2026-08-28, see [ADR 0040](../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md):**
    **the dossier is the primary work object for changing an existing product**, promoted from onboarding
    fixture — ADR 0022's *build* scope is unchanged, and generalising it beyond phase-d/06's flow is
    scheduled as its own units rather than assumed done. **And a greenfield product gets a vision section
    instead**: where there is nothing to derive a baseline from, the org writes the intent for the thing
    that does not exist yet, and the feature dossiers are written from it. That is not the authored ideal
    [ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) rejects
    — a vision section is never scored against, and once sections become derivable they appear as
    `observed` in the normal way. It also fills a gap ADR 0034 left open: it named no object holding
    intent before any product exists. Consequence: units **S2**, **S3** and **P3** in
    [unit-catalog.md](../roadmap/unit-catalog.md) are dossier-scoped, and the vision section is a new
    unit (**D5**) that no existing spec covers.

### From the 2026-08-29 session (knowledge placement — vision only)

Framing in [knowledge-placement.md](knowledge-placement.md). **Not an ADR.** Other folders left
drifting on purpose.

23. **When a customer leaves, do they get a dump of their product docs?** The hosted product brain
    (pile B) is their story; our process (pile A) is not. Repo constitution files they already have
    in git.
    Export vs retain is commercial and trust, and it was not closed in the session that wrote the
    placement file.
24. **What is the stakeholder phone?** Same hosted SPA on a small screen; a first-party native app;
    or an existing coding-tool mobile client (Claude/Cursor) talking to our API. ADR 0029 is
    operator sessions on *this* repo, not a customer product surface. Unanswered; a phone is named
    only as a later viewport onto the decision queue, not as a second product.
