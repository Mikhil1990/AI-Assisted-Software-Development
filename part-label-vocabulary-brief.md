# Brief — widen the parts-tree label vocabulary beyond backend/frontend/database/other

**Run this as a Mode A decision session** (`/product-change` or the spec Mode A process — this
touches a closed ADR decision, not a bug). **Ends at questions answered and an ADR, not code.**
Read [CLAUDE.md](CLAUDE.md) §2.1/§2.2 or §4 before starting; N17 applies (no code in this session).

---

## 0. Why this exists

During a 2026-09-18 session (`doc-selection-fixed-order-brief.md`, ADR 0161) the owner asked whether
a folder not covered by a ticked "part" could still get its documents prioritized, and then whether
the four existing part labels (`backend`/`frontend`/`database`/`other`) could simply be extended with
more options — starting with something like "deployment" or "infrastructure."

Checked against the live code:

- The parts tree (Product tab) lets an owner tick a folder and assign it a **label**, stored as the
  v3 `parts` fact. `agent_monitoring/frontend/src/pages/Product.tsx:730`:
  `PART_ROLES = ["backend", "frontend", "database", "other"]`, with the comment "there is no fifth
  role, and an unlabelled node is not one."
- This is a **closed decision**: [ADR 0141](docs/decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md)
  §1 fixes exactly these four labels.
- Each label maps to an architecture-diagram **`kind`** via `agent_core/agents/product_import.py:37`
  `_ROLE_TO_KIND = {"backend": "service", "database": "datastore", "frontend": "app", "other": "service"}`.
  `kind` is a free-text column on `product_blocks` (no DB enum), read by whatever renders the product's
  component list / §05 description.
- Ticking a folder does **two** things at once, not one: it prioritizes that folder's documents in the
  01/03/12 input corpus (`agent_core/doc_corpus.py::selection_order`, ADR 0161), **and** it writes a
  real `product_block` + `block_realization` row into the product's roster
  (`product_import.sync_roster_from_parts`, ADR 0159) — an architecture-diagram entry, not just a
  document-priority hint.

So "add more labels" is really two separable questions: **(a)** should the closed four-label set grow,
and what should the new labels be, and **(b)** should labeling stay tied to writing a roster
component, or should there be a way to mark a folder's documents important *without* claiming it's an
architecture component. Both need answering before any code changes.

---

## 1. What to research before this session (web + repo)

**Web — what vocabulary already exists for this kind of labeling**, so the new set is recognizable
rather than invented from nothing:

- **C4 model deployment view** ([c4model.com/diagrams/deployment](https://c4model.com/diagrams/deployment)) —
  a deployment node is physical infrastructure, virtualized infrastructure (IaaS/PaaS/VM),
  containerized infrastructure (Docker), or an execution environment (DB server, app server). This is
  the closest existing standard to "deployment architecture" the owner asked about, and this repo
  already writes arc42-style baseline sections (`docs/architecture/`), so aligning with C4/arc42
  vocabulary rather than inventing a parallel one is worth weighing.
- **Common system-design component categories** (load balancer, API gateway, cache, message queue,
  CDN, background worker, service mesh) — the standard vocabulary for "what kind of thing is this
  piece of a system," e.g. summarized in
  [GeeksforGeeks — Components of System Design](https://www.geeksforgeeks.org/what-are-the-components-of-system-design/)
  and [Towards Dev — Load Balancers, API Gateways, Proxies & CDNs](https://medium.com/towardsdev/load-balancers-api-gateways-proxies-cdns-explained-the-network-components-that-scale-your-app-13c33949e8f1).
  Most of these are *infrastructure* kinds, not *code folder* kinds — a repo's `web/` folder is a
  "frontend," but "load balancer" and "CDN" usually aren't folders in a repository at all, they're
  cloud resources. That mismatch is worth raising explicitly in the session (see §2).
- Whether arc42's own building-block taxonomy (this repo's §05 already derives from arc42 building
  blocks) suggests a smaller, more apt set than a generic system-design list.

**Repo — what already reads `kind`**, so a new value doesn't silently mean nothing: grep
`product_blocks.*kind` and `_ROLE_TO_KIND` for every consumer (§05 prompt, any SPA rendering, any
`kind=` filter) before proposing new values, so the session isn't picking labels nothing downstream
understands.

---

## 2. The core question, and the one this session must not dodge

*What does a "part label" mean — a folder's role in the **code** (what this directory contains), or a
folder's role in **deployment** (what infrastructure it becomes)?* Today's four labels
(`backend`/`frontend`/`database`/`other`) are code-shaped: they describe what's *in* the folder. A
label like "deployment," "load balancer," or "CDN" is infrastructure-shaped: it describes what the
folder's code *becomes* when run, which a folder ticked in a code tree cannot really claim to *be* —
a `deploy/` folder holding Terraform for a load balancer is not itself a load balancer.

Two shapes to choose between, worth putting to the owner directly rather than guessing:

- **(a) Add code-shaped labels only** (e.g. `deploy`/`infra`/`docs`/`config` alongside the existing
  four) — folders whose *content* is deployment tooling, not folders that *are* infrastructure. Small,
  consistent with what the label already means.
- **(b) Add a genuinely different second axis** — infrastructure/deployment kind, separate from the
  code-role label, describing what a *block* becomes once deployed (closer to C4's deployment view).
  Bigger: a new field, not a new option in an existing one, and probably not filled from a folder tick
  at all since deployment topology isn't a folder in the repo.

## 3. The second question this session must settle (from the 2026-09-18 discussion)

Should ticking a folder for a **new** label always also write a `product_block`/`block_realization`
row (today's behavior for all four existing labels — `sync_roster_from_parts`), or should some new
labels (e.g. one meaning "just prioritize this folder's docs") skip the roster write entirely? If the
latter, name which labels skip it and why, so `sync_roster_from_parts`'s `if` branch has a real rule
to implement, not a guess.

## 4. What this session should produce

- A short, named list of new label(s) — not "add labels," a specific list, each with: what it means,
  what `kind` (or new field) it maps to, and whether it triggers a roster write.
- Whether this is decided as an **amendment to ADR 0141** (extending its closed four-label list) or a
  new ADR that supersedes §1's vocabulary — check this repo's amendment convention
  (`## Amendment (date) — ...` appended to the ADR being narrowed, never editing its original text)
  before choosing.
- Whether `_ROLE_TO_KIND`/`PART_ROLES` is the only touch point, or whether a new field is needed on
  `product_blocks` (a schema change, which needs a migration and is itself a seam — flag it if so).
- Task file(s) for the Mode B implementation session that follows, once decisions are closed — this
  session ends at questions answered and an ADR, never code (N17).

---

## 5. Open the session by telling the user

Which of §2's two shapes (code-role vs. deployment-kind) the request actually wants — that answer
changes almost everything else in this brief. Then walk through §3's roster-write question and the
candidate label list from §1's research.

Sources for §1: [c4model.com — Deployment diagram](https://c4model.com/diagrams/deployment),
[Wikipedia — C4 model](https://en.wikipedia.org/wiki/C4_model),
[GeeksforGeeks — Components of System Design](https://www.geeksforgeeks.org/what-are-the-components-of-system-design/),
[Towards Dev — Load Balancers, API Gateways, Proxies & CDNs Explained](https://medium.com/towardsdev/load-balancers-api-gateways-proxies-cdns-explained-the-network-components-that-scale-your-app-13c33949e8f1).
