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
| **Product docs** | What *this product* is — even if it spans five repos. Product Understanding is this pile. | **One hosted object per product.** Repos subscribe; they do not each get a copy. | Optional **export of their story**, never of our process. Not duplicated per repo. |
| **Repo docs** | Facts about *this tree* — how to build, test, what this service owns | A **thin file** in that repo, plus a hosted pointer | **Yes.** GitHub is source of truth for **code + this thin file**. |

An **organization** is the container (people, products, connected repos). **Org-wide knowledge**
(company rules that are not about one product) is **deferred** — test with teams first; do not
design it now.

A **team** may hold one product or several. A **product** may have many repos. Product Understanding
is therefore **not** a file copied into each of those repos. It is a single hosted truth the repos
point at.

---

## Hosted desk, git filing cabinet ⟨thesis⟩

Customer **product** docs are **edited and kept on the hosted app**. That is the working copy agents
and rules can run against (consistency between stakeholder decisions, the product brain, and what
each repo's code is doing).

GitHub is not the editor for that brain. GitHub is:

- source of truth for **code**
- source of truth for the **thin per-repo file**
- the **published snapshot** people are pushed to commit, so the desk and the cabinet do not silently
  fork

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
- **Not** "GitHub is the editor for product understanding." Onboarding today writing
  `constitution/product/product-rules.md` into a customer repo is the *old* placement; this file is
  the intended replacement in vision. Code and the thin repo file stay git-native.
- **Not** org-level wiki work. Deferred on purpose.

Comparable pattern in the market (2026): Devin keeps **Knowledge** on the host (org/repo-pinned) and
generates a wiki *from* code; Cursor keeps **Team Rules** on Cursor's servers and **project rules /
`AGENTS.md`** in git. Coding tools: code is git; "how we work" is hosted; "how this folder works" is
a small file in git.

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
- Lock grain (whole product vs one repo vs one dossier) and commit vs PR for the thin file
- An ADR, when implementation is scheduled — this vision file does not close alternatives in
  `decisions/`
