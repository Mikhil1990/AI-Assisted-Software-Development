# Knowledge placement — where process, product, and repo docs live

Vision-layer framing, written 2026-08-29. **Nothing here is claimed as built**, and nothing here is
an ADR. [product-vision.md](product-vision.md) is still the why; this file answers **where the
documents that vision talks about actually sit**, once a team has one or more products and a product
has more than one repository.

`decisions/`, `status/`, `constitution/`, `roadmap/`, and the map are **intentionally not updated**.
The current implementation set finishes first; this file is what that later session picks up.

---

## Three piles, three homes ⟨thesis⟩

Do not copy one brain into every repo, and do not put our method in a customer's git.

| Pile | What it is | Where it lives | GitHub? |
|---|---|---|---|
| **Our process** | How we ask, who signs, locks, agents, the constitution as a *method* | Hosted only — our product | **Never.** That is proprietary. |
| **Product docs** | What *this product* is (the **brain**), plus how agents should work on it (the **product constitution** — a **set of files** every repo of this product uses). | **One hosted set per product.** Repos subscribe; they do not each get a copy. | Optional **export of their story**, never of our process. |
| **Repo docs** | The **repo constitution** — facts about *this tree* only (how to build, test, what is dead or generated here). Not product-wide rules. | **Hosted, one per repo connection** — materialized into the working tree at run time. **Reversed 2026-09-05**; see below | **No.** GitHub is source of truth for **code only**. |

An **organization** is the container. **One org = one product.** A company with several products
registers several orgs (same name, product suffix). There is no product-inside-org and no knowledge
layer above the product. A **product** may still have many repos; those repos share that one org’s
brain and **product constitution**, they do not each own a copy.

**2026-09-04.** Product docs are two things, not one: the **brain** (what the product is) and the
**product constitution** (a shared file set every repo operates). The **repo constitution** is
redefined as this-tree only — not a second copy of the product rules, and not something we merge
upward to invent a product constitution. Brain updates wait until a feature closes. **How they are
stored**, **what connecting a repo should leave behind** (**updated 2026-09-05:** a short hosted repo
file materialized into the working tree, *not* a file in their git, plus the hosted how-to and brain),
and **diagrams on the product map** (Mermaid, parked), live in
[future-activities.md](future-activities.md) — not here. Not an ADR.

---

## Hosted desk, git filing cabinet ⟨thesis⟩

Customer **product** docs are **edited and kept on the hosted app**. That is the working copy agents
and rules can run against (consistency between stakeholder decisions, the product brain, and what
each repo's code is doing).

GitHub is not the editor for that brain. GitHub is:

- source of truth for **code**
- ~~source of truth for the **repo constitution** (this tree only)~~ — **reversed 2026-09-05**, see the
  note below
- the **published snapshot** people are pushed to commit, so the desk and the cabinet do not silently
  fork

**2026-09-05 — the repo constitution moves to the hosted desk too.** Decided in the repo-document
brainstorm (docs lane, stream `agent-context`; a decision, **not an ADR**, recorded in
[status/agent-context.md](../status/agent-context.md)). **We write nothing into a customer's git.** The
repo file is a hosted object per repo connection, **materialized into the working tree at run time**
and never committed — which is what `repo_connections.product_rules_override` already physically does.
A repo's own `AGENTS.md`, `README`, `CONTRIBUTING` are **read and mirrored, never written**; where our
materialized folder would collide with one of theirs, ours takes a suffix. The customer edits the
hosted file freely in the web app, with no approval gate, because a wrong test command must be a
thirty-second fix.

So the split is now clean: **git holds code; the hosted desk holds every document we author** — our
process, the product how-to, the brain, and now the repo file. **Accepted cost, stated once:** a
developer working in their own checkout without our runtime sees nothing we wrote. Tool-neutrality
([ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)) is
unaffected — our runtime serves whichever coding tool — but reach outside a platform session is given
up deliberately.

A session that is changing a product's or a repo-run's docs **locks** that set so others (and other
agents) cannot edit it at the same time, and **encourages a commit** before the lock opens.

A **cheap rule** first, then an **LLM only if needed**, checks deviation between: local code, GitHub,
and what the hosted record / last agent run says.

This does not reopen [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md):
the hosted app still does not hold a durable clone of customer *source*. Holding **product
documents we author** is a different object from holding their codebase.

---

## Stakeholders decide; they do not ship code ⟨analysis⟩

The bet in [product-vision.md §2](product-vision.md) is people managing specs. A stakeholder surface
(web now, phone later) is **decision-only**: pick among options, ratify, reject. Those acts always
amend **product or repo docs**, never source.

That is the same split this repo already uses for its own operators
([ADR 0029](../decisions/0029-app-sessions-restricted-to-docs-lane.md)), pointed at a *customer*
product. ADR 0029 is not itself a first-party mobile app; a dedicated phone client is a later surface
question ([open-questions.md](open-questions.md) #24). The hosted web app remains the product
([ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md)); a phone
is a viewport onto the same decision queue, not a second product.

The six-agent code loop stays the developer/runtime half. A stakeholder session does not need Code
Correction or Feature Build. It needs a drafting path that produces options against the hosted
product brain, and a place to record the choice.

---

## What this is not

- **Not** "put a full `docs/` constitution into every customer repo." That is our tree, and it would
  both leak process and tax adoption ([ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
  already forbids a fat authored baseline as a precondition).
- **Not** "GitHub is the editor for product understanding." Onboarding today may inject a mixed
  `product-rules.md` into a **throwaway clone** (or keep it on the connection). The **mix** is the
  problem, not the mechanism: **updated 2026-09-05** — injecting a short, focused repo file into the
  working tree at run time is exactly the shape we want, and the fix is to split that file's contents
  by destination, not to move it into their git. Product how-to and brain stay **hosted**, one set per
  product. See [future-activities.md](future-activities.md) D.
- **Not** org-level wiki work. Deferred on purpose.
- **Not** a product constitution assembled by merging each repo’s old rules file.

Comparable pattern in the market (2026): Devin keeps **Knowledge** on the host (org/repo-pinned) and
generates a wiki *from* code; Cursor keeps **Team Rules** on Cursor's servers and **project rules /
`AGENTS.md`** in git. Coding tools: code is git; "how we work on this product" is hosted (one set);
"how this folder works" is a small file in git.

**We diverge from the market on that last clause, deliberately (2026-09-05).** Cursor and the
`AGENTS.md` convention put the per-folder file in git; we keep ours hosted and materialize it per run.
The reason is that our file is *drafted from* a product brain the customer's git has no access to, and
a committed copy would fork from it silently. We pay for that with reach: outside a platform session,
nothing of ours is visible.

---

## IP, in one line ⟨analysis⟩

The factory (how we route, lock, stale-check, run agents) stays ours. The customer's **product
story** is theirs to live in the hosted brain. Whether they receive a dump of that story if they
leave is [open-questions.md](open-questions.md) #23 — not closed here.

---

## What a later session must still settle (not here)

Recorded so this file does not pretend they are decided:

- **#23** — export of product docs when a customer leaves
- **#24** — phone as the same SPA, a native app, or an existing coding-tool client
- ~~Lock grain (whole product vs one repo vs one dossier) and commit vs PR for the repo constitution~~
  — **both closed 2026-09-05.** Grain: the arc42 section at product scope
  ([the-product-brain.md](the-product-brain.md) § *The structure*). Commit vs PR: **neither** — the
  repo file is hosted and never committed, see above
- Constitution headings as a **locked** decision (Mode A) — a vision *draft* derived from this
  repo’s workshop files is [future-activities.md](future-activities.md) F
- An ADR, when implementation is scheduled — this vision file does not close alternatives in
  `decisions/`
