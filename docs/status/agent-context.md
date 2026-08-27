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
