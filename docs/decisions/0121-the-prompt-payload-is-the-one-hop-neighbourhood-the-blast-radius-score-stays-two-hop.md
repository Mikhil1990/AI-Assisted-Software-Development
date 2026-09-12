# 0121. The prompt payload is the one-hop neighbourhood; the blast-radius score stays two-hop

**Status:** Accepted
**Date:** 2026-09-12

Builds the unit [ADR 0120](0120-the-cacheable-prefix-is-model-specific-and-no-shared-leading-block-is-added.md)
§Consequences named and did not build. Also corrects one row of
[ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)'s
class table and closes three paths on which that table was never in force (§4).

## Context

ADRs 0116–0120 repinned the model routing, made Fireworks prompt caching fire, and measured the
cacheable prefix. All three recorded the same unaddressed lever: **Change Impact's Product
Understanding block**. ADR 0117 measured a real prompt at 545,386 chars, 0.33% of it static; ADR 0120
closed the ordering and caching questions for this agent twice over (diff-derived prefix, and a
313-token static prompt against `glm-5p3-flash`'s 2,048-token floor) and named the size itself as the
only remaining lever.

Measured again here on `HEAD~1..HEAD` (13 files), with live token counts rather than estimates:

| field | chars | tokens | share of prompt |
|---|---|---|---|
| **`edges`** (2,834 of the map's 2,956) | 400,890 | **109,862** | **71%** |
| `endpoints` (228 of 228) | 43,373 | 11,776 | 8% |
| `entities` (215 of 254) | 34,819 | 9,361 | 6% |
| `related_files` (220 names) | 11,086 | 2,680 | 2% |
| `blast_radius_score` | 2,656 | 669 | — |
| `modified_files` | 630 | 155 | — |
| `rules`, `synced_docs`, `session_digests` | ~70 | 25 | empty on this repo |
| *(the git diff itself)* | 66,582 | 18,928 | 12% |
| *(static system prompt)* | 1,496 | 313 | 0.2% |
| **whole prompt** | **561,894** | **153,805** | |

**The cause is the depth of one walk.** `product_understanding.py` traced dependencies at
`max_depth=2` and used the result for two unrelated purposes: the deterministic blast-radius score,
and the set of files whose graph detail is attached to the prompt. At depth 2 the second purpose
stops working — "diff-scoped projection" scopes almost nothing:

| depth | related files | edges attached |
|---|---|---|
| 1 | 13 | 470 (16% of the map) |
| **2** | **220** | **2,834 (96% of the map)** |
| 3 | 345 | 2,956 (100%) |

Two smaller findings came out of the same measurement, and both are recorded because they change what
a fix can achieve:

- **`endpoints` is not scoped at all, at any depth.** `get_relevant_endpoints` matches with
  `any(handler in f or f in handler for f in files)`, and **227 of this repo's 228 endpoints have an
  empty `handler_file`** — `"" in f` is true for every file, so every endpoint attaches to every
  prompt regardless of the diff. The projector is faithful: the graph's `Route` nodes genuinely carry
  no `file_path` for 291 of 292 (they are discovered at call sites, not declarations). No projection
  rule can narrow this field. It is only addressable as rendering.
- **Serialization is a second multiplier.** An edge is `{from, to, type}`; `indent=2` JSON spends six
  lines of punctuation and three repeated key names on each one.

## Decision

**1. The payload projection is the one-hop neighbourhood, nearest-first, capped at 400 edges.**

`edges`, `endpoints` and `entities` are filtered onto `modified ∪ 1-hop` rather than
`modified ∪ 2-hop`. Edges incident to a modified file are kept ahead of edges that only touch a
neighbour, map order is preserved within each tier (so the projection is deterministic for the same
map and diff — the property ADR 0120's prefix-breaker sweep depends on), and the list is cut to
`PAYLOAD_EDGE_LIMIT = 400`.

The cap is not decoration: depth 1 alone is unbounded, because how much it attaches depends entirely
on how hub-like the diff is. Measured:

| diff | edges now | eligible at 1 hop | attached after |
|---|---|---|---|
| `HEAD~1..HEAD` | 2,834 | 470 | 400 |
| `context_bus.py` (degree 51) | 2,876 | 1,510 | 400 |
| three hub files | 2,894 | 1,798 | 400 |
| `db.py` (degree 3) | 2,397 | 174 | 174 |

`rules`, `synced_docs` and `session_digests` deliberately keep the **two-hop** scan set. They are
small, and narrowing them would drop a genuinely relevant document rather than a redundant edge.

**2. `blast_radius` does not move. The score's depth and the payload's depth are now two different
things, on purpose.**

`trace_dependencies(..., max_depth=2)` still produces `related_files`, and
`blast_radius = len(related_files)` is unchanged. This is the whole point of the shape: the number
feeds `--require-patch-approval-if-blast-radius-exceeds` (`cli/correct.py`), the RICE input
`derive_impact_from_blast_radius` (`feature_score.py`), the dossier payloads (`cli/dossier.py`) and
the human-facing *"N related file(s) reachable from the diff"* line. Cutting tokens is not worth
silently changing a HITL gate's firing threshold or making every stored score incomparable with new
ones. Verified byte-identical against the depth-2 walk on five diff shapes (220, 267, 262, 105, 274).

The breadth also stays *visible* to the model: `related_files` still lists all 220 names. Only the
edge-level detail narrows.

**3. `edges` and `endpoints` render as tab-separated tables; everything else stays JSON.**

`ProductUnderstandingContext.render_for_prompt()` replaces `model_dump_json(indent=2)` at all four
prompt sites (`change_impact`, `feature_planning`, `feature_build`, `code_correction`). Edges: 64% of
the JSON size. Endpoints: 8,282 chars against 40,160 — a 79% cut on the one field no projection rule
can touch. `entities` nest `fields` and `metadata` and stay JSON; the remaining fields are small.

A new field `edges_omitted: int = 0` carries how many edges the cap dropped, and the rendering says so
in the section header. A truncated edge list that does not announce itself would invite a report to
read "Affected Files" as exhaustive.

**4. `pr_review` is not a workload and loses its class row; three paths that bypassed the class table
are fixed at the caller.**

`PRReviewAgent` is 67 lines and **makes no model call of its own** — it runs Product Understanding,
then Change Impact, then formats a report with f-strings and substring matching. ADR 0116 lists it in
class A, which documents a call that does not exist. **That row is removed**; `pr_review` remains a
live `load_config(agent=...)` key naming the wrapper's own client, and its cost is entirely its two
sub-agents' classes.

Because each wrapper handed its sub-agents **its own** client, ADR 0116's table was not in force on
three paths. Verified by construction before the fix:

| entry point | sub-agent | class table | actually ran on |
|---|---|---|---|
| `agent-cli review` | `change_impact` | `glm-5p3-flash` (A′) | `deepseek-v4p1-flash` |
| hosted `impact-pr` job (`pipeline.py`, `load_config` with no agent) | `product_understanding` | `deepseek-v4p1-flash` (A) | `glm-5p3-flash` |
| `feature_build` self-check | `change_impact` | `glm-5p3-flash` (A′) | **`claude-agent-sdk`** |

The first is the A′ split being bypassed in the dearer direction — ADR 0116 pinned `change_impact` to
glm *because* DeepSeek can never pay for it at 0.33% static. The third ran a bounded narration task on
the code-generation model.

**The fix is at the caller, never in the agent.** Each wrapper takes optional per-sub-agent clients
(`PRReviewAgent(pu_client=, cia_client=)`, `run_change_impact_pipeline(pu_client=, cia_client=)`,
`FeatureBuildAgent(self_check_client=)`) and the `cli/` and `pipeline` layers — which already own
`load_config` + `build_llm_client` — resolve one client per agent key.
[ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) is untouched: no agent reaches for
config, every agent still receives an `LLMClient` by constructor, and the parameters default to the
old inheriting behaviour for callers that pass nothing.

Rejected: **passing a `client_for(agent_key)` resolver down into the agents** (one mechanism for every
wrapper, but it introduces a factory seam in the agent layer that ADR 0005 does not contemplate — a
bigger decision than the bug); **fixing only `feature_build`'s self-check** and recording the other two
as known deviations (leaves the table not in force on the two paths a customer actually runs);
**leaving the wiring and correcting only the ADR** (documents the bypass instead of closing it);
**capping at 200 edges** (~4% of today on every shape, but it truncates the first ring on a real
13-file diff); **the induced subgraph, both ends inside the neighbourhood** (31 edges, but it drops
every outbound edge — exactly the "who else depends on my neighbour" signal blast radius is about).

## Consequences

- **Measured, end to end, on the same diff.** Change Impact's whole prompt: **153,805 → 33,999
  tokens, −78%**. The PU block alone: 493,545 chars / ~133k tokens → 60,688 chars / **14,695 tokens,
  −89%**. On a backend-heavy diff (`cad1a3b`, 38 files) the PU block went 525,459 → 96,301 chars and
  the prompt 249,411 → 131,622 tokens (−47%) — less, because there the 371k-char diff itself is the
  dominant term, which is correct.
- **The diff is now the largest part of a Change Impact prompt**, not the context attached to it.
  Whether `truncate_diff`'s ceiling is the right one is the next question in this sequence, and is not
  answered here.
- **The cut reaches four agents and two CLI surfaces, not one.** `feature_planning`, `code_correction`
  and `feature_build` carry the same block, and `agent-cli context` / `plan-context` emit it as JSON to
  the plugin skills. `feature_build` and `code_correction` run on the Claude Agent SDK, where these
  tokens are dearest. Both CLI surfaces keep emitting JSON — they are machine-readable, and they get
  the narrowed data automatically.
- **`effective_prompt_hash` moves for all four agents** ([ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §3).
  Runs before and after this date are not comparable by prompt hash. No `prompt_version` marker was
  touched, so no baseline section is re-derived and no human re-ratifies anything.
- **Report quality was compared, not assumed — but only roughly.** The agent was run before and after
  on two real diffs (one frontend-heavy, one backend-heavy, 12,000-token ceiling so neither truncated).
  Both pairs reached the same severity verdict and the same core findings; the narrowed runs each
  surfaced one or two things the full runs did not, and the full runs each phrased one finding the
  narrowed ones did not. **Two diffs, one sample each, against a model that varies run to run is not a
  controlled evaluation**, and no claim stronger than "no finding of substance was visibly lost" is
  supported by it.
- **`get_relevant_endpoints`'s substring match is left as it is**, and that is a deliberate
  non-decision. Making it exact would drop this repo's endpoint list to one row, because the data
  behind it has no file binding. The real fix is upstream — `Route` nodes carrying `file_path` — and
  is not this unit's.
- **Nothing enforces the cap's value.** 400 is a judgement calibrated on this repo's 2,956-edge map;
  a customer repo an order of magnitude larger will hit it on every diff and lose proportionally more
  of the second ring. `edges_omitted` makes that visible per run but nothing trends it, so the first
  signal that 400 is wrong for a repo will be a human reading a report.
- **Per-agent spend remains unobservable** (`cost_usd` is `None`, ADR 0046 §1), so the savings above
  are measured token counts against published prices, not billed spend.
