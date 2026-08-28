# Stream ledger: agents — context sharing & management

One of the four session streams ([CLAUDE.md §10](../../CLAUDE.md)). Dated ledger —
append, never rewrite.

**Scope:** how the six agents acquire, share, and bound context — `agent_core/context/`,
the `LLMClient` protocol seam, per-agent model/config, prompt assembly, the codebase
graph as a context source, what each agent is and isn't allowed to see. Docs-lane
only: design questions, ADRs, and spec notes here; agent code goes through the spec
lane or `/tech-change` locally.

**Related authoritative docs:**
- Seam: `LLMClient` protocol — [CLAUDE.md §8](../../CLAUDE.md), `agent_core/models/client.py`
- What each agent does → [docs/architecture/blocks/](../architecture/blocks/README.md)
- Wiring → [docs/constitution/product/map/](../constitution/product/map/README.md)

## Entries

### Stream opened (2026-08-27)
Created alongside the §10 session model. No open items yet — see
[backlog.md](backlog.md).

### Phase re-cut for separability — the unit catalog (2026-08-28)

Docs lane, stream `agent-context`. Took the top queued item in
[backlog.md](backlog.md); it is now checked off.

**Delivered.** [roadmap/unit-catalog.md](../roadmap/unit-catalog.md) — 28 units across six navigational
tracks, no order, every unit answering the four-part separability test in writing with a done-condition
stated as a named command and its expected output. Plus three ADRs:
[0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md) (the re-cut),
[0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (closes
[#16](../vision/open-questions.md)) and
[0040](../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md) (closes
[#22](../vision/open-questions.md)). [#20](../vision/open-questions.md) is closed by 0041. Full reasoning
in [direction-wedge.md](direction-wedge.md)'s entry of the same date; this ledger records what it means
for the agent/context stream.

**What this stream now owns.** Track D in its entirety — **D1** (baseline object + `Section` entity with
`ratified_against_version`), **D2** (persisted section→artifact correspondence edges, Phase C re-aimed
from this repo's docs at a customer's), **D3** (staleness propagation, unblocked today by ADR 0039),
**D4** (the after-the-code half — release sign-off over sections 07/11), **D5** (the greenfield vision
section, new work no spec covers). Also **P2** (native skill runs reaching run history — the ADR 0032
defect, and the "most-used path is the least observed" gap), **P5** (session/org context memory),
**P6** (cost and prompt-version telemetry), and Track A.

**Two findings worth carrying forward.**

1. **D4 is much smaller than it reads.** Its drafting agents already exist: `agent-cli infra-audit`
   (phase-4/02, including `--live` Azure query) derives the deployment view = arc42 section 07, and the
   compliance/architecture audit (phase-4/01) derives risks = section 11. What is missing is only the
   sign-off object on top. The after-the-code half has been described as unowned and unscheduled since
   the roadmap was written; the agent work for it was quietly built in August.
2. **D1 was proposed to the user as two units and merged into one, deliberately.** A baseline object with
   no `Section` entity is a blob nobody can ratify *against*, so splitting them yields two units where
   neither alone passes separability test 3. The user agreed. If a later session wants them split, that
   argument is what it has to beat.

**Not done, and not assumed.** `phase-d/06`'s dossier is now the generalisation target (ADR 0040) but
nothing has been generalised — D1 and D5 are the units that do it. No code was written. No spec was
renumbered. No `tasks/` files were created; each unit still needs its own Mode A session before it is
buildable.

**Where the next session in this stream starts.** Nothing in the catalog is decision-complete-and-unbuilt
in Track D — every unit here needs Mode A first. **D2 is the cheapest genuine start** (it is startable
cold, independent of D1, and verifiable against this repo's own docs before any customer baseline
exists); **D1 is the highest-leverage** (first link of three chains). Neither is scheduled — per ADR 0033
as amended, a signed org's requirement outranks both.
